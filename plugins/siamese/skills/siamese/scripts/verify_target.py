#!/usr/bin/env python3
"""Siamese 1.0.2. Local, standard library only. Run from the reviewed folder."""
import argparse
import review
import decision
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone


def require(ok, message="OBJETIVO_NO_COINCIDE"):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args])


def root():
    require(not any(os.getenv(k) for k in (
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")),
        "Quita las variables que redirigen Git")
    return Path(os.fsdecode(git("rev-parse", "--show-toplevel").removesuffix(b"\n"))).resolve()


def visible_files():
    files = git("ls-files", "-z", "--cached", "--others", "--exclude-standard",
                "--full-name", "--", ":/")
    return sorted(set(files.split(b"\0")) - {b""})


def tree_digest(repo, files):
    tree = hashlib.sha256()
    for raw in files:
        path = repo / os.fsdecode(raw)
        require(path.parent.resolve() == path.parent, "Ruta con enlace intermedio")
        try:
            mode = path.lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            mode, content = 0, "missing"
        else:
            if stat.S_ISLNK(mode):
                content = digest(os.fsencode(os.readlink(path)))
            else:
                require(stat.S_ISREG(mode), "Archivo especial sin soporte")
                with path.open("rb") as stream:
                    content = hashlib.file_digest(stream, "sha256").hexdigest()
        tree.update(encode([os.fsdecode(raw), mode, content]))
    return tree.hexdigest()


def snapshot(repo):
    """Bind index, modes, raw paths and bytes, even when status text stays identical."""
    index = git("ls-files", "--stage", "-z", "--full-name", "--", ":/")
    require(not any(row.startswith(b"160000 ") for row in index.split(b"\0")),
            "Submódulos fuera de alcance")
    tree = tree_digest(repo, visible_files())
    state = git("status", "--porcelain=v2", "-z", "--untracked-files=all",
                "--ignore-submodules=none")
    remote = subprocess.run(["git", "config", "--get-all", "remote.origin.url"],
                            stdout=subprocess.PIPE)
    require(remote.returncode in (0, 1), "Error leyendo origin")
    return dict(repo=str(repo), origin=digest(remote.stdout), folder=str(Path.cwd()),
                commit=git("rev-parse", "--verify", "HEAD^{commit}").decode().strip(),
                local=dict(index=digest(index), tree=tree,
                           status=digest(state), dirty=bool(state)))


def capture(args, repo):
    case = json.loads(args.case.read_bytes(), object_pairs_hook=unique_object)
    require(isinstance(case, dict) and {"ticket", "scope", "required"} <= set(case)
            and set(case) <= {"ticket", "scope", "required", "additional", "invocation", "proof", "review_limit", "selection", "pr"}
            and all(isinstance(case[k], str) and case[k].strip() for k in ("ticket", "scope"))
            and isinstance(case["required"], dict)
            and all(name.strip() and isinstance(cmd, list) and cmd
                    and all(isinstance(arg, str) and arg for arg in cmd)
                    for name, cmd in case["required"].items()), "Caso inválido")
    require(type(case.get("review_limit", 0)) is int and case.get("review_limit", 0) >= 0,
            "Límite de revisiones inválido")
    extra = case.get("additional", {})
    require(isinstance(extra, dict) and not set(extra) & set(case["required"])
            and all(isinstance(name, str) and name.strip() and isinstance(cmd, list)
                    and cmd and all(isinstance(arg, str) and arg for arg in cmd)
                    for name, cmd in extra.items()), "Caso inválido")
    apply_context(case, args)
    if "proof" in case:
        rules = case["proof"]
        criteria = case.get("invocation", {}).get("criteria", [case["scope"]])
        require(isinstance(rules, dict) and set(rules) == set(criteria),
                "Vincula cada criterio a su evidencia")
        for sources in rules.values():
            require(isinstance(sources, list) and sources and
                    all(isinstance(n, str) and (n in case["required"] or n == "@observation")
                        for n in sources) and "@observation" not in case["required"],
                    "Fuente de evidencia inválida")
    if "selection" in case:
        binding = case["selection"]
        require(isinstance(binding, dict) and set(binding) == {"record", "id"}, "Invalid selection")
        decision.link(case, binding["record"], binding["id"], encode, digest)
    first = snapshot(repo)
    if "pr" in case:
        case["comparison"] = decision.local_pr(case["pr"], first, git, digest)
    require(first == snapshot(repo), "El árbol cambió durante la lectura")
    return dict(**case, **first)


def pending(doc):
    last = {e["name"]: e["code"] for e in doc["events"] if e["kind"] == "run"}
    return sorted(n for n in doc["target"]["required"] if last.get(n) != 0)


def required_checks(doc):
    required = doc["target"]["required"]
    last = {e["name"]: e["code"] for e in doc["events"] if e["kind"] == "run"}
    passed = sum(last.get(name) == 0 for name in required)
    failed = sum(last.get(name) not in (None, 0) for name in required)
    unrun = len(required) - passed - failed
    if not required:
        status = "none_declared"
    elif failed:
        status = "failed"
    elif unrun:
        status = "incomplete"
    else:
        status = "passed"
    return dict(status=status, declared=len(required), passed=passed, failed=failed, unrun=unrun)


def additional_results(doc):
    last = {e["name"]: e["code"] for e in doc["events"] if e["kind"] == "run"}
    return {name: last.get(name) for name in doc["target"].get("additional", {})}


def review_state(doc, worker=False):
    target = doc["target"]
    runs = {e["name"]: e["code"] for e in doc["events"] if e["kind"] == "run"}
    observations = {e["criterion"]: e["result"] for e in doc["events"] if "criterion" in e}
    criteria = {}
    for criterion, sources in target.get("proof", {}).items():
        states = []
        for source in sources:
            if source == "@observation":
                states.append(observations.get(criterion, "missing"))
            elif source not in runs:
                states.append("untested")
            else:
                states.append("passed" if runs[source] == 0 else "failed")
        criteria[criterion] = next(s for s in ("failed", "missing", "untested", "passed") if s in states)
    required = list(target["required"])
    failed = any(runs.get(n) not in (None, 0) for n in required)
    blockers = {e.get("category") for e in doc["events"] if e["kind"] == "note"}
    if "decision" in doc:
        action = "handoff"
    elif failed or "failed" in criteria.values() or "reproduced" in blockers:
        action = "resolve_failure"
    elif "missing" in criteria.values() or not required or "pending" in blockers:
        action = "collect_evidence"
    elif any(e.get("exposure") == "unanswered" for e in doc["events"]):
        action = "assess"
    elif any(n not in runs for n in required):
        action = "run_checks"
    else:
        action = {"check": "decide", "focused": "focused_review"}.get(doc["mode"], "review")
    plan = review.budget(doc)
    if action in ("review", "focused_review") and not plan["fits"]:
        action = "budget_stop"
    elif not worker and action in ("review", "focused_review") and plan["reserved"]:
        if plan["reserved"] in (plan["first_round"], plan["maximum"]):
            action = "assess" if len(review.answers(doc)) == plan["reserved"] else "await_reviews"
    return dict(action=action, criteria=criteria, required_checks=required_checks(doc), budget=plan)


def validate_invocation(value):
    require(isinstance(value, dict) and {
        "version", "caller", "attempt", "limit", "criteria"} <= set(value)
        and set(value) <= {"version", "caller", "attempt", "limit", "criteria", "assignments", "coordinator"},
        "Invocación inválida")
    require(type(value["version"]) is int and value["version"] in (1, 2)
            and (value["caller"] in ("standalone", "meta-harness")
                 or (value["version"] == 2 and value["caller"] == "harness"))
            and type(value["attempt"]) is int and type(value["limit"]) is int
            and 1 <= value["attempt"] <= value["limit"], "Contexto o presupuesto inválido")
    if "coordinator" in value:
        require(value["caller"] in ("harness", "meta-harness")
                and isinstance(value["coordinator"], str)
                and bool(value["coordinator"].strip()), "Coordinador inválido")
    if "assignments" in value:
        require(isinstance(value["assignments"], list) and value["assignments"]
                and all(isinstance(item, dict) and set(item) == {"perspective", "model"}
                        and all(isinstance(item[key], str) and item[key].strip()
                                for key in ("perspective", "model"))
                        for item in value["assignments"]), "Asignaciones inválidas")
    require(isinstance(value["criteria"], list) and value["criteria"]
            and all(isinstance(s, str) and s.strip() for s in value["criteria"]),
            "Faltan criterios")


QUESTION = ("¿Te entrego el resultado directamente o lo recibe un harness o "
            "meta-harness? Si lo coordina otro sistema, indica su nombre y mi tarea.")
TASKS = ("review", "plan", "decide", "perspective", "judge")
CALLERS = ("standalone", "harness", "meta-harness")


def unique_object(items):
    require(len(dict(items)) == len(items), "Campos duplicados")
    return dict(items)


def resolve(case, hints):
    """Only the supplied case, process contract and explicit answers are inputs."""
    context = {}
    inv = case.get("invocation", {})
    if "invocation" in case:
        validate_invocation(inv)
        context = {k: inv[k] for k in ("caller", "coordinator") if k in inv}
        if inv["caller"] != "standalone" and "coordinator" not in inv:
            raise ValueError("Falta coordinator en la invocación. " + QUESTION)
    sources = []
    if "SIAMESE_CONTEXT" in os.environ:
        raw = json.loads(os.environ["SIAMESE_CONTEXT"], object_pairs_hook=unique_object)
        require(isinstance(raw, dict) and "caller" in raw and "task" in raw
                and set(raw) <= {"caller", "coordinator", "task", "key", "slot"},
                "SIAMESE_CONTEXT inválido. Indica caller y task")
        require((raw["caller"] == "standalone") == ("coordinator" not in raw),
                "Falta o sobra coordinator en SIAMESE_CONTEXT")
        sources.append(raw)
    for source in [*sources, hints]:
        for k, v in source.items():
            require(k not in context or context[k] == v, "Conflicto de contexto en " + k)
            context[k] = v
    caller = context.get("caller")
    task = context.get("task", "review")
    name = context.get("coordinator")
    require(caller in CALLERS and task in TASKS, QUESTION)
    direct = caller == "standalone"
    require(("coordinator" not in context if direct else
             isinstance(name, str) and name.strip() == name and name and name.isprintable()),
            "Coordinador inválido. " + QUESTION)
    worker = task in ("perspective", "judge")
    if worker:
        require(isinstance(context.get("key"), str)
                and re.fullmatch(r"[0-9a-f]{32}\.[0-9a-f]{64}", context["key"]),
                "Se necesita la clave original para una lectura delegada")
    else:
        require("key" not in context and "slot" not in context, "Una clave de delegado requiere perspective o judge")
    owner = "user" if direct else "coordinator"
    route = dict(caller=caller, task=task, coordinator=name, model_owner=owner,
                 recipient="caller" if worker else owner,
                 action="deliberate" if task == "decide" else
                        "return_plan" if task == "plan" else
                        "check_then_return" if worker else
                        "local_review" if direct else "coordinated_review",
                 output="conversation" if direct and not worker else "json",
                 delegate=False, reviewer_policy="none" if worker or task == "plan" else
                 "ask_coordinator" if not direct else "within_user_scope")
    if worker:
        route["key"] = context["key"]
        route["slot"] = context.get("slot")
        require(isinstance(route["slot"], str) and re.fullmatch(r"[0-9a-f]{32}", route["slot"]),
                "Falta el identificador de reserva del responsable")
    if "assignments" in inv:
        route["requested_assignments"] = inv["assignments"]
    return route


def apply_context(case, args):
    # Old cases without invocation remain readable. Do not invent a new destination.
    if ("invocation" not in case and "SIAMESE_CONTEXT" not in os.environ
            and args.action in ("check", "handoff")):
        return
    route = resolve(case, {})
    require(route["task"] != "plan", "SOLO_PLAN")
    require(route["task"] != "decide", "Use decide before review")
    if route["task"] in ("perspective", "judge"):
        require(args.action == "check" and args.key == route["key"], "SOLO_LECTURA_DELEGADA")
    if "invocation" not in case:
        inv = dict(version=2, caller=route["caller"], attempt=1, limit=1,
                   criteria=[case["scope"]])
        if route["coordinator"]:
            inv["coordinator"] = route["coordinator"]
        case["invocation"] = inv
    args.task = route["task"]
    args.worker_slot = route.get("slot")


def context_cli():
    p = argparse.ArgumentParser(description="Identifica el encargo sin ejecutar pruebas ni abrir Git")
    p.add_argument("--case", type=Path)
    for field in ("caller", "coordinator", "task", "key", "slot"):
        p.add_argument("--" + field)
    a = p.parse_args(sys.argv[2:])
    try:
        case = json.loads(a.case.read_bytes(), object_pairs_hook=unique_object) if a.case else {}
        require(isinstance(case, dict), "Caso inválido")
        hints = {k: v for k, v in vars(a).items() if k != "case" and v is not None}
        route = resolve(case, hints)
    except (ValueError, TypeError, OSError, RecursionError) as error:
        print(json.dumps(dict(action="ask_context", question=str(error), delegate=False)))
        return 2
    print(json.dumps(route))
    return 0


def handoff(doc):
    require("decision" in doc, "REVISION_ABIERTA")
    target = doc["target"]
    context = target.get("invocation", dict(version=1, caller="standalone",
        attempt=1, limit=1, criteria=[target["scope"]]))
    closing = doc["events"][-1]
    require(closing["kind"] == "close" and closing["decision"] == doc["decision"],
            "CIERRE_INVALIDO")
    action = closing.get("followup", "ask_user")
    if doc["decision"] == "verified":
        action = "complete"
    elif context["attempt"] == context["limit"]:
        action = "ask_user"
    last = {e["name"]: e["code"] for e in doc["events"] if e["kind"] == "run"}
    return dict(contract_version=1, invocation=context, key=doc["key"], target=target,
                report=review.report(doc), mode=doc["mode"], verdict=doc["decision"], reason=closing["reason"],
                evidence=doc["events"], criteria_results=review_state(doc)["criteria"],
                required_checks=required_checks(doc),
                required={n: last.get(n) for n in target["required"]},
                additional=additional_results(doc),
                recipient="user" if context["caller"] == "standalone" else "coordinator",
                recommendation=action, detail=closing["next"])


def save(path, doc):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(json.dumps(doc, indent=2).encode() + b"\n")
    os.replace(tmp.name, path)


def main():
    if sys.argv[1:2] == ["decide"]:
        parser = argparse.ArgumentParser(description="Validate a decision without a repository")
        parser.add_argument("record", type=Path)
        parser.add_argument("--caller")
        parser.add_argument("--coordinator")
        opts = parser.parse_args(sys.argv[2:])
        route = resolve({}, {k: v for k, v in dict(task="decide", caller=opts.caller,
                            coordinator=opts.coordinator).items() if v is not None})
        record = json.loads(opts.record.read_bytes(), object_pairs_hook=unique_object)
        count = decision.validate(record)
        result = dict(recipient=route["recipient"], caller=route["caller"], coordinator=route["coordinator"],
                      outcome=record["outcome"], next=record["next"], calls=count,
                      action="collect_evidence" if record["outcome"] == "insufficient" else "review_when_ready",
                      selection=dict(id=digest(encode(record)), record=record))
        print(json.dumps(result))
        return 0
    if sys.argv[1:2] == ["context"]:
        return context_cli()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version="Siamese 1.0.2")
    p.add_argument("case", type=Path)
    p.add_argument("file", type=Path)
    sub = p.add_subparsers(dest="action", required=True)
    pin = sub.add_parser("pin")
    pin.add_argument("commit", help="SHA completo del objetivo acordado")
    pin.add_argument("--mode", choices=["check", "focused", "siamese", "profundo"], default="siamese")
    for action in ("check", "note", "run", "advance", "close", "handoff", "reserve"):
        parser = sub.add_parser(action)
        parser.add_argument("key", help="Clave de origen emitida por pin")
        if action not in ("check", "handoff"):
            parser.add_argument("--next", required=True)
        if action == "reserve":
            parser.add_argument("--role", choices=["perspective", "judge"], required=True)
            parser.add_argument("--author", required=True)
            parser.add_argument("--question", required=True)
            parser.add_argument("--model", required=True)
            parser.add_argument("--new-evidence")
        if action == "note":
            parser.add_argument("--category", choices=["reproduced", "risk", "pending", "info"], default="info")
            parser.add_argument("--evidence")
            parser.add_argument("--slot")
            parser.add_argument("--inputs")
            parser.add_argument("--session")
            parser.add_argument("--model")
            parser.add_argument("--exposure", choices=["blind", "informed", "unknown", "unanswered"])
            parser.add_argument("--question")
            parser.add_argument("--impact")
            parser.add_argument("--criterion")
            parser.add_argument("--result", choices=["passed", "failed", "missing"])
            parser.add_argument("--author", required=True)
            parser.add_argument("--round", type=int, default=1)
            parser.add_argument("--source", choices=["manual", "agent"], default="manual")
            parser.add_argument("finding")
        if action == "run":
            parser.add_argument("--name", required=True)
            parser.add_argument("cmd", nargs="+")
        if action == "close":
            parser.add_argument("--followup", choices=["collect_evidence", "revise", "ask_user"])
            parser.add_argument("decision", choices=["verified", "insufficient", "rejected"])
            parser.add_argument("reason")
    a = p.parse_args()
    repo = root()
    path = a.file.resolve()
    require(not path.is_relative_to(repo) and not a.file.is_symlink(),
            "Guarda la ficha fuera del repositorio")
    require(not a.case.resolve().is_relative_to(repo), "Guarda el caso fuera del repositorio")
    require(path != a.case.resolve(), "Usa archivos distintos")
    if a.action in ("check", "handoff"):
        return update(a, path, repo)
    lock = path.with_name(path.name + ".lock")
    lock.mkdir()
    try:
        return update(a, path, repo)
    finally:
        lock.rmdir()


def update(a, path, repo):
    target = capture(a, repo)
    fingerprint = digest(encode(target))
    if a.action == "pin":
        require(a.commit == target["commit"], "OBJETIVO_NO_COINCIDE commit")
        require(not path.exists(), "Ficha existente. Usa otra ruta")
        fingerprint = digest(encode([a.mode, target]))
        key = uuid.uuid4().hex + "." + fingerprint
        doc = dict(version=2, key=key, target=target, mode=a.mode, events=[],
                   opened=datetime.now(timezone.utc).isoformat(), next="Verificar el objetivo")
        save(path, doc)
        print(key)
        return 0
    doc = json.loads(path.read_bytes())
    if doc["version"] == 2:
        fingerprint = digest(encode([doc["mode"], target]))
    else:
        require(doc["version"] == 1 and a.action in ("check", "handoff"), "Ficha histórica de solo lectura")
    require(re.fullmatch(r"[0-9a-f]{32}\.[0-9a-f]{64}", a.key)
            and doc["key"] == a.key, "REVISION_NO_COINCIDE")
    changed = sorted(k for k in target if doc["target"].get(k) != target[k])
    require(target == doc["target"] and a.key.endswith("." + fingerprint),
            "OBJETIVO_NO_COINCIDE " + ", ".join(changed))
    commands = {**target["required"], **target.get("additional", {})}
    require(all(e["key"] == a.key and (e["kind"] != "run" or
                (type(e["code"]) is int and e["name"] in commands and
                 commands[e["name"]] == e["cmd"])) for e in doc["events"]),
            "EVIDENCIA_AJENA")
    if a.action == "handoff":
        require(not (doc.get("decision") == "verified" and review.report(doc)["duplicate_readings"]),
                "DUPLICATE_READINGS")
        print(json.dumps(handoff(doc), ensure_ascii=False))
        return 0
    if a.action == "check":
        if getattr(a, "task", None) in ("perspective", "judge"):
            require("decision" not in doc, "Ficha cerrada")
            state = review_state(doc, worker=True)
            require(state["action"] in ("review", "focused_review"), "REVISION_NO_DISPONIBLE")
            require(a.task != "judge" or state["action"] == "review", "FOCO_SIN_JUEZ")
            entry = review.validate_worker(doc, a.task, a.worker_slot)
            state["workspace"] = entry["workspace"]
            state["action"] = "return_" + a.task
            print(json.dumps(dict(key=a.key, route=state, recipient="caller", delegate=False)))
            return 0
        print(json.dumps(dict(key=a.key, required_checks=required_checks(doc), pending=pending(doc),
                              additional=additional_results(doc), next=doc["next"],
                              route=review_state(doc), report=review.report(doc),
                              status=doc.get("decision", "open")), ensure_ascii=False))
        return 0
    require("decision" not in doc, "Ficha cerrada")
    require(a.next.strip(), "Falta el siguiente paso")
    event = dict(kind=a.action, key=a.key, next=a.next)
    if a.action == "advance":
        executed = []
        for name, command in target["required"].items():
            if review_state(doc)["action"] != "run_checks":
                break
            if any(e["kind"] == "run" and e["name"] == name for e in doc["events"]):
                continue
            # The initial capture already checked the first command's input.
            if executed:
                require(root() == repo and capture(a, repo) == target, "OBJETIVO_CAMBIO_DURANTE_REVISION")
            result = review.isolated_run(command, repo, path.parent, target, visible_files(),
                                         tree_digest, stdout=sys.stderr)
            require(root() == repo and capture(a, repo) == target, "OBJETIVO_CAMBIO_DURANTE_REVISION")
            doc["events"].append(dict(kind="run", key=a.key, name=name, cmd=command,
                code=result.returncode, at=datetime.now(timezone.utc).isoformat(), next=a.next))
            doc["next"] = a.next
            save(path, doc)
            executed.append(name)
        state = review_state(doc)
        print(json.dumps(dict(key=a.key, executed=executed, **state)))
        return 1 if state["action"] == "resolve_failure" else 0
    if a.action == "reserve":
        review.reserve(doc, a, event, review_state(doc, worker=True)["action"], path.parent)
    elif a.action == "note":
        require(a.finding.strip() and a.author.strip(), "Falta hallazgo o autor")
        require(1 <= a.round <= (2 if doc["mode"] == "profundo" else 1),
                "Límite de rondas")
        event.update(author=a.author, source=a.source, round=a.round, finding=a.finding)
        review.annotate(doc, a, event)
        if not a.slot and (a.question is not None or a.impact is not None):
            require(a.question and a.question.strip() and a.impact and a.impact.strip(),
                    "Falta pregunta o efecto sobre la decisión")
            event.update(question=a.question, impact=a.impact)
        if a.criterion is not None or a.result is not None:
            require(a.result and "@observation" in target.get("proof", {}).get(a.criterion, []),
                    "Observación fuera del criterio declarado")
            event.update(criterion=a.criterion, result=a.result)
    elif a.action == "run":
        require(commands.get(a.name) == a.cmd, "COMANDO_NO_COINCIDE")
        result = review.isolated_run(a.cmd, repo, path.parent, target, visible_files(), tree_digest)
        event.update(name=a.name, cmd=a.cmd, code=result.returncode)
    else:
        require(a.reason.strip(), "Falta fundamento")
        if a.followup:
            require(a.decision != "verified", "Una revisión verificada ya está completa")
            event["followup"] = a.followup
        if a.decision == "verified":
            require(all(s == "passed" for s in review_state(doc)["criteria"].values()),
                    "CRITERIO_ABIERTO")
            require(doc["target"]["required"] and not pending(doc), "FALTAN_PRUEBAS")
            summary = review.report(doc)
            require(summary["independence"] in ("not_applicable", "declared_separate"),
                    "REVISION_INCOMPLETA_O_COMPARTIDA")
            require(not summary["duplicate_readings"], "DUPLICATE_READINGS")
            require(not summary["findings"]["pending"] and not summary["findings"]["reproduced"],
                    "HALLAZGO_ABIERTO")
        doc["decision"] = a.decision
        event.update(decision=a.decision, reason=a.reason)
    require(root() == repo and capture(a, repo) == target, "OBJETIVO_CAMBIO_DURANTE_REVISION")
    event["at"] = datetime.now(timezone.utc).isoformat()
    doc["events"].append(event)
    doc["next"] = a.next
    save(path, doc)
    output = dict(registered=a.action, required_checks=required_checks(doc), pending=pending(doc))
    if a.action == "reserve":
        output.update(slot=event["slot"], workspace=event["workspace"], budget=review.budget(doc))
    print(json.dumps(output))
    return 1 if event.get("code") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError,
            subprocess.CalledProcessError) as error:
        print("Siamese: " + str(error), file=sys.stderr)
        sys.exit(2)
