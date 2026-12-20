"""Observation and review records. No model or network client."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid


def require(condition, message):
    if not condition:
        raise ValueError(message)


def isolated_run(command, repo, parent, target, files, tree_digest, **options):
    """Run a trusted check on a disposable snapshot, including local edits."""
    require(all(str(repo).casefold() not in arg.casefold() for arg in command),
            "Usa rutas relativas al proyecto en observación")
    with tempfile.TemporaryDirectory(dir=parent, prefix="siamese-") as tmp:
        base = Path(tmp)
        copy = base / "source"
        folder = copy / Path(target["folder"]).relative_to(repo)
        folder.mkdir(parents=True)
        for raw in files:
            src = repo / os.fsdecode(raw)
            dst = copy / os.fsdecode(raw)
            if src.is_symlink():
                raise ValueError("Enlace sin aislar. Se requiere un entorno externo de solo lectura")
            if src.exists():
                require(src.is_file(), "Archivo especial sin soporte")
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst, follow_symlinks=False)
        expected = target["local"]["tree"]
        require(tree_digest(copy, files) == expected, "COPIA_NO_COINCIDE")
        scratch = base / "tmp"
        scratch.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("SIAMESE_CONTEXT", "OLDPWD")}
        env.update(TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch),
                   PWD=str(folder), GIT_CEILING_DIRECTORIES=str(base),
                   PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, **options)
        observed = {os.fsencode(p.relative_to(copy).as_posix()) for p in copy.rglob("*")
                    if p.is_symlink() or not p.is_dir()}
        require(observed <= set(files) and tree_digest(copy, files) == expected,
                "OBJETIVO_CAMBIO_DURANTE_REVISION en la copia temporal")
        return result


def budget(doc):
    mode = doc["mode"]
    first = {"check": 0, "focused": 1, "siamese": 3, "profundo": 3}[mode]
    maximum = first * (2 if mode == "profundo" else 1)
    limit = min(maximum, doc["target"].get("review_limit", 0))
    if mode == "profundo" and 3 < limit < 6:
        limit = 3
    used = sum(e["kind"] == "reserve" for e in doc["events"])
    return dict(first_round=first, maximum=maximum, limit=limit, reserved=used,
                remaining=max(0, limit-used), fits=first <= limit)


def reservations(doc):
    return {e["slot"]: e for e in doc["events"] if e["kind"] == "reserve"}


def answers(doc):
    return {e["slot"]: e for e in doc["events"] if e["kind"] == "note" and "slot" in e}


def reserve(doc, args, event, action, parent):
    b = budget(doc)
    require(b["fits"] and b["remaining"], "PRESUPUESTO_INSUFICIENTE")
    require(action in ("review", "focused_review"), "REVISION_NO_DISPONIBLE")
    require(args.author.strip() and args.question.strip() and args.model.strip(),
            "Falta responsable, pregunta o modelo solicitado")
    slots = list(reservations(doc).values())
    second = len(slots) >= b["first_round"]
    if second:
        require(doc["mode"] == "profundo" and args.new_evidence and args.new_evidence.strip()
                and all(e["slot"] in answers(doc) for e in slots[:3]),
                "Se requiere evidencia nueva y la primera ronda cerrada")
        if len(slots) == b["first_round"]:
            require(report(doc)["independence"] == "declared_separate",
                    "Primera ronda sin lecturas independientes suficientes")
        require(b["limit"] >= 6, "PRESUPUESTO_INSUFICIENTE")
    row = slots[3:] if second else slots
    count = sum(e["role"] == args.role for e in row)
    allowed = (0 if doc["mode"] == "focused" else 1) if args.role == "judge" else (
        1 if doc["mode"] == "focused" else 2)
    require(count < allowed, "ROL_COMPLETO")
    require(not any(e["author"] == args.author.strip() for e in row), "AUTOR_REPETIDO")
    slot = uuid.uuid4().hex
    work = Path(tempfile.mkdtemp(prefix="siamese-", dir=parent))
    event.update(slot=slot, role=args.role, author=args.author.strip(),
                 requested_model=args.model.strip(), question=args.question.strip(),
                 round=2 if second else 1, workspace=str(work))
    if second:
        event["new_evidence"] = args.new_evidence


def validate_worker(doc, task, slot):
    entry = reservations(doc).get(slot)
    require(entry and entry["role"] == task and slot not in answers(doc),
            "RESERVA_NO_DISPONIBLE")
    return entry


def annotate(doc, args, event):
    event["category"] = args.category
    if args.category != "info" or args.slot:
        require(args.evidence and args.evidence.strip(), "FALTA_EVIDENCIA_O_REFERENCIA")
    if args.evidence:
        event["evidence"] = args.evidence
    if not args.slot:
        require(args.source == "manual" and not any(
            (args.model, args.session, args.exposure, args.inputs)), "FALTA_RESERVA")
        return
    entry = reservations(doc).get(args.slot)
    require(entry and args.slot not in answers(doc) and entry["author"] == args.author
            and entry["round"] == args.round, "RESERVA_NO_DISPONIBLE")
    require(all(v and v.strip() for v in (
        args.model, args.session, args.exposure, args.inputs, args.impact)),
        "Falta modelo, sesión, exposición, fuentes o impacto")
    require(not args.criterion and not args.question, "La reserva ya identifica la pregunta")
    event.update(slot=args.slot, session=args.session.strip(), exposure=args.exposure,
                 model=args.model.strip(), inputs=args.inputs, question=entry["question"],
                 impact=args.impact)


def report(doc):
    notes = answers(doc)
    groups = {k: [] for k in ("reproduced", "risk", "pending", "info")}
    for e in doc["events"]:
        if e["kind"] == "note":
            groups[e.get("category", "info")].append(
                {k: e[k] for k in ("author", "finding", "evidence", "slot") if k in e})
    calls = []
    for slot, entry in reservations(doc).items():
        item = {k: entry[k] for k in ("slot", "author", "role", "round", "question", "requested_model")}
        note = notes.get(slot)
        if note:
            item.update({k: note[k] for k in ("model", "session", "inputs", "exposure", "source")})
        calls.append(item)
    b = budget(doc)
    status = "not_applicable" if not b["first_round"] else "incomplete"
    if calls and len(calls) in {b["first_round"], b["maximum"]} and len(notes) == len(calls):
        if any(c["exposure"] == "unanswered" for c in calls):
            status = "incomplete"
        elif any(c["session"] == "unknown" for c in calls):
            status = "unknown"
        elif any(c["exposure"] == "informed" for c in calls) or any(
            len({c["session"] for c in calls if c["round"] == n}) !=
            sum(c["round"] == n for c in calls) for n in (1, 2)):
            status = "shared_context"
        elif any(c["exposure"] != "blind" for c in calls):
            status = "unknown"
        else:
            status = "declared_separate"
    models = [c["model"] for c in calls if c.get("model") not in (None, "unknown", "human")]
    readings = [(n["round"], " ".join(n["finding"].casefold().split())) for n in notes.values()
                if n["exposure"] != "unanswered"]
    return dict(duplicate_readings=len(set(readings)) != len(readings), budget=b, participants=calls, independence=status,
                repeated_model=len(set(models)) < len(models), findings=groups,
                pending_checks=sorted(set(doc["target"]["required"]) -
                                      {e["name"] for e in doc["events"] if e["kind"] == "run"}),
                missing_observations=sorted(
                    c for c, sources in doc["target"].get("proof", {}).items()
                    if "@observation" in sources and
                    next((e["result"] for e in reversed(doc["events"])
                          if e.get("criterion") == c), "missing") == "missing"))
