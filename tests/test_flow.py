"""Integration tests. Only temporary Git histories, never an existing checkout."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
CLI = BASE / "plugins/siamese/skills/siamese/scripts/verify_target.py"
CMD = [sys.executable, "-B", "prueba.py"]


class Demo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.repo = self.home / "demo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.pop("SIAMESE_CONTEXT", None)
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self.case = self.home / "case.json"
        self.card = self.home / "card.json"
        case = json.loads((BASE / "fixtures/caso.json").read_bytes())
        case["required"]["saldo"] = CMD
        self.case.write_text(json.dumps(case))
        self.git("init", "-q", "--template=")
        self.file = self.repo / "prueba.py"
        self.file.write_text("assert 70 - 20 == 50\n")
        self.sha = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Demo", "-c",
            "user.email=demo@example.invalid", *args], cwd=self.repo, env=self.env).decode().strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Demo")
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, code=0, error="", cwd=None):
        p = subprocess.run([sys.executable, "-B", CLI, self.case, self.card, *args],
                           cwd=cwd or self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, code, (p.stdout, p.stderr))
        self.assertIn(error, p.stderr)
        return p.stdout.strip()

    def pin(self, mode="siamese"):
        return self.cli("pin", self.sha, "--mode", mode)

    def note(self, key, **kw):
        self.cli("note", key, "Saldo correcto", "--author", "Eva", "--next", "Prueba", **kw)

    def run_test(self, key, **kw):
        self.cli("run", "--name", "saldo", "--next", "Decidir", key, "--", *CMD, **kw)

    def close(self, key, **kw):
        self.cli("close", key, "verified", "Saldo verificado", "--next", "Archivar", **kw)

    def route(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", CLI, "context", *args],
                           cwd=self.home, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, code, (p.stdout, p.stderr))
        return json.loads(p.stdout)

    def set_context(self, caller, task, **extra):
        self.env["SIAMESE_CONTEXT"] = json.dumps(dict(caller=caller, task=task, **extra))

    def limit_reviews(self, limit):
        case = json.loads(self.case.read_bytes())
        case["review_limit"] = limit
        self.case.write_text(json.dumps(case))

    def book(self, key, author, role="perspective", *extra, **kw):
        data = self.cli("reserve", key, "--role", role, "--author", author, "--model", "demo",
                        "--question", "¿Se conserva el saldo?", "--next", "Leer", *extra, **kw)
        return json.loads(data) if data else None

    def answer(self, key, slot, author, session, exposure="blind", category="info", finding=None, **kw):
        self.cli("note", key, finding or ("Lectura de ejemplo " + author), "--author", author, "--source", "agent",
                 "--slot", slot, "--model", "demo", "--session", session, "--inputs", "guía y saldo",
                 "--exposure", exposure, "--evidence", "prueba.py:1", "--category", category,
                 "--impact", "Arreglo confirmado", "--next", "Evaluar", **kw)

    def test_budget_before_call_and_pending_proof(self):
        for n in (0, 1, 2):
            self.card = self.home / f"budget-{n}.json"
            if n:
                self.limit_reviews(n)
            key = self.pin()
            before = json.loads(self.cli("check", key))["route"]["budget"]
            self.assertEqual((before["first_round"], before["limit"]), (3, n))
            state = json.loads(self.cli("advance", key, "--next", "Decidir"))
            self.assertEqual(state["action"], "budget_stop")
            self.book(key, "CM", code=2, error="PRESUPUESTO")
            self.note(key)
            self.close(key, code=2, error="INCOMPLETA")
            self.assertEqual(json.loads(self.cli("check", key))["report"]["budget"]["reserved"], 0)

    def test_no_restart_or_disguised_agent(self):
        self.limit_reviews(1)
        key = self.pin("focused")
        self.run_test(key)
        self.cli("note", key, "ok", "--source", "agent", "--author", "X",
                 "--next", "fin", code=2, error="FALTA_RESERVA")
        slot = self.book(key, "A")["slot"]
        self.book(key, "B", code=2, error="PRESUPUESTO")
        self.answer(key, slot, "A", "unknown", "unanswered")
        self.answer(key, slot, "A", "1", code=2, error="RESERVA_NO_DISPONIBLE")
        self.close(key, code=2, error="INCOMPLETA")
        self.limit_reviews(3)
        self.cli("check", key, code=2, error="OBJETIVO_NO_COINCIDE")

    def test_same_model_distinct_sessions_and_exposure(self):
        self.limit_reviews(3)
        for exposure, session, expected in [("blind", "J", "declared_separate"),
                                             ("blind", "P1", "shared_context"),
                                             ("informed", "J", "shared_context"),
                                             ("unknown", "J", "unknown")]:
            self.card = self.home / (exposure + session + ".json")
            key = self.pin()
            self.run_test(key)
            for name in ("P1", "P2", "J"):
                judge = name == "J"
                entry = self.book(key, name, "judge" if judge else "perspective")
                self.assertFalse(Path(entry["workspace"]).is_relative_to(self.repo))
                self.answer(key, entry["slot"], name, session if judge else name,
                            exposure if judge else "blind")
            if expected == "declared_separate":
                self.close(key)
            else:
                self.close(key, code=2, error="INCOMPLETA")
                self.cli("close", key, "insufficient", "Sin independencia", "--next", "Informar")
            report = json.loads(self.cli("handoff", key))["report"]
            self.assertTrue(report["repeated_model"])
            self.assertEqual(report["independence"], expected)
            self.assertEqual(len(report["participants"]), 3)
            self.assertEqual(report["budget"]["remaining"], 0)

    def test_findings_and_missing_observations(self):
        key = self.pin("check")
        self.run_test(key)
        for kind in ("reproduced", "risk", "pending"):
            self.cli("note", key, kind, "--author", "Eva", "--category", kind,
                     "--evidence", "demo local", "--next", "Informar")
        self.close(key, code=2, error="HALLAZGO_ABIERTO")
        self.cli("close", key, "insufficient", "Falta evidencia", "--next", "Reunir")
        out = json.loads(self.cli("handoff", key))["report"]
        for kind in ("reproduced", "risk", "pending"):
            self.assertEqual(out["findings"][kind][0]["finding"], kind)
        self.assertEqual(out["pending_checks"], [])

    def test_temporary_files_and_local_changes(self):
        (self.repo/"local.txt").write_text("untracked")
        self.file.write_text("from pathlib import Path\nimport tempfile\n"
                             "assert Path('local.txt').read_text() == 'untracked'\n"
                             "assert not Path('.git').exists()\n"
                             "Path(tempfile.gettempdir(), 'temp.log').write_text('demo')\n")
        key = self.pin("check")
        self.run_test(key)
        self.close(key)
        self.assertFalse((self.repo/"temp.log").exists())
        self.assertFalse(list(self.home.glob("siamese-*")))

    def test_failed_launcher_preserves_original(self):
        self.file.write_text("from pathlib import Path\n"
                             "for i in range(3): Path(str(i)).write_text('tmp')\n"
                             "Path('prueba.py').write_text('changed')\nraise SystemExit(1)")
        before = self.file.read_bytes()
        key = self.pin("check")
        self.run_test(key, code=2, error="CAMBIO_DURANTE")
        self.assertEqual(before, self.file.read_bytes())
        self.assertFalse(any((self.repo/str(i)).exists() for i in range(3)))
        self.assertEqual(json.loads(self.cli("check", key))["pending"], ["saldo"])

    def test_observation_blocks_links_and_absolute_worktree(self):
        case = json.loads(self.case.read_bytes())
        case["required"]["saldo"] = [sys.executable, str(self.file)]
        self.case.write_text(json.dumps(case))
        key = self.pin("check")
        self.cli("advance", key, "--next", "Decidir", code=2, error="rutas relativas")
        case["required"]["saldo"] = CMD
        self.case.write_text(json.dumps(case))
        try:
            (self.repo / "link").symlink_to(self.file)
        except OSError:
            self.skipTest("Este entorno no admite enlaces")
        self.card = self.home/"link.json"
        key = self.pin("check")
        self.run_test(key, code=2, error="Enlace sin aislar")

    def test_rounds_and_slots(self):
        self.limit_reviews(6)
        key = self.pin("profundo")
        self.run_test(key)
        slots = [self.book(key, name, "judge" if name == "J" else "perspective")["slot"]
                 for name in ("A", "B", "J")]
        self.assertEqual(json.loads(self.cli("check", key))["route"]["action"], "await_reviews")
        self.set_context("standalone", "judge", key=key, slot=slots[0])
        self.cli("check", key, code=2, error="RESERVA_NO_DISPONIBLE")
        self.env.pop("SIAMESE_CONTEXT")
        for name, slot in zip(("A", "B", "J"), slots):
            self.answer(key, slot, name, name)
        self.assertEqual(json.loads(self.cli("check", key))["route"]["action"], "assess")
        self.book(key, "A", code=2, error="evidencia nueva")
        out = self.book(key, "A", "perspective", "--new-evidence", "Nueva medición")
        self.assertEqual(out["budget"]["remaining"], 2)
        self.close(key, code=2, error="INCOMPLETA")

    def test_forged_mode_and_missing_reference(self):
        key = self.pin()
        self.run_test(key)
        self.cli("note", key, "riesgo", "--category", "risk", "--author", "CM",
                 "--next", "Evaluar", code=2, error="FALTA_EVIDENCIA")
        doc = json.loads(self.card.read_bytes())
        doc["mode"] = "check"
        self.card.write_text(json.dumps(doc))
        self.close(key, code=2, error="OBJETIVO_NO_COINCIDE")

    def test_ambiguous_client_never_selects_owner(self):
        self.env.update(CODEX_HOME="codex", CLAUDECODE="1")
        (self.home / "AGENTS.md").write_text("coordinator=untrusted")
        self.assertEqual(self.route(code=2)["action"], "ask_context")
        case = json.loads(self.case.read_bytes())
        del case["invocation"]
        self.case.write_text(json.dumps(case))
        self.cli("pin", self.sha, code=2, error="harness")
        self.assertFalse(self.card.exists())
        self.assertEqual(self.route("--caller", "standalone")["action"], "local_review")

    def test_legacy_unnamed_coordinator_needs_clarification(self):
        self.configure_invocation("meta-harness")
        case = json.loads(self.case.read_bytes())
        del case["invocation"]["coordinator"]
        self.case.write_text(json.dumps(case))
        self.assertEqual(self.route("--case", self.case, code=2)["action"], "ask_context")
        self.cli("pin", self.sha, code=2, error="Falta coordinator")

    def test_plan_does_not_create_evidence(self):
        for caller, params in [("standalone", {}), ("harness", dict(coordinator="alpha"))]:
            self.set_context(caller, "plan", **params)
            result = self.route()
            self.assertEqual(result["action"], "return_plan")
            self.assertFalse(result["delegate"])
            self.assertEqual(result["output"], "conversation" if not params else "json")
        self.set_context("standalone", "plan")
        self.cli("pin", self.sha, code=2, error="SOLO_PLAN")
        self.assertFalse(self.card.exists())

    def test_ambiguous_or_conflicting_declarations(self):
        self.set_context("meta-harness", "review", coordinator="A")
        self.assertEqual(self.route("--case", self.case, code=2)["action"], "ask_context")
        self.cli("pin", self.sha, code=2, error="Conflicto")
        self.assertIn("Conflicto", self.route("--coordinator", "B", code=2)["question"])
        self.assertIn("Conflicto", self.route("--task", "plan", code=2)["question"])
        for bad in ("{", "null", "{}", '{"caller":"standalone","task":"review","task":"plan"}',
                    '{"caller":"meta-harness","task":"review"}',
                    '{"caller":"standalone","task":"review","exec":"x"}'):
            self.env["SIAMESE_CONTEXT"] = bad
            self.assertEqual(self.route(code=2)["action"], "ask_context")

    def test_environment_to_handoff(self):
        case = json.loads(self.case.read_bytes())
        del case["invocation"]
        self.case.write_text(json.dumps(case))
        for caller, name in [("harness", "ci-local"), ("meta-harness", "Coordinator"),
                             ("meta-harness", "another")]:
            self.card = self.home / (name + ".json")
            self.set_context(caller, "review", coordinator=name)
            route = self.route("--case", self.case)
            self.assertEqual(route["reviewer_policy"], "ask_coordinator")
            self.assertEqual(route["model_owner"], "coordinator")
            key = self.pin("check")
            self.run_test(key)
            self.close(key)
            result = json.loads(self.cli("handoff", key))
            self.assertEqual(result["recipient"], "coordinator")
            self.assertEqual(result["invocation"]["coordinator"], name)
            self.assertEqual(result["invocation"]["caller"], caller)
            self.set_context(caller, "review", coordinator="different")
            self.cli("handoff", key, code=2, error="OBJETIVO_NO_COINCIDE")

    def test_delegated_role_checks_original_key_only(self):
        self.configure_invocation("meta-harness")
        self.limit_reviews(3)
        key = self.pin()
        self.set_context("meta-harness", "perspective", coordinator="demo", key=key, slot="a"*32)
        self.cli("check", key, code=2, error="REVISION_NO_DISPONIBLE")
        self.env.pop("SIAMESE_CONTEXT")
        self.run_test(key)
        slots = {role: self.book(key, role, role)["slot"] for role in ("perspective", "judge")}
        before = self.card.read_bytes()
        for role in ("perspective", "judge"):
            self.set_context("meta-harness", role, coordinator="demo", key=key, slot=slots[role])
            self.assertEqual(self.route("--case", self.case)["action"], "check_then_return")
            state = json.loads(self.cli("check", key))
            self.assertEqual(state["route"]["action"], "return_" + role)
            self.assertFalse(state["delegate"])
            self.cli("check", key + "0", code=2, error="SOLO_LECTURA")
            self.close(key, code=2, error="SOLO_LECTURA")
            self.note(key, code=2, error="SOLO_LECTURA")
            self.run_test(key, code=2, error="SOLO_LECTURA")
            self.cli("pin", self.sha, code=2, error="SOLO_LECTURA")
        self.assertEqual(before, self.card.read_bytes())
        self.file.write_text("pass")
        self.cli("check", key, code=2, error="OBJETIVO_NO_COINCIDE")

    def test_focused_worker_excludes_judge(self):
        self.limit_reviews(1)
        key = self.pin("focused")
        self.run_test(key)
        slot = self.book(key, "Eva")["slot"]
        self.set_context("standalone", "judge", key=key, slot=slot)
        self.cli("check", key, code=2, error="FOCO_SIN_JUEZ")
        self.set_context("standalone", "perspective", key=key, slot=slot)
        self.assertEqual(json.loads(self.cli("check", key))["route"]["action"], "return_perspective")

    def test_case_only_harness_keeps_assignments(self):
        case = json.loads(self.case.read_bytes())
        inv = case["invocation"]
        inv.update(caller="harness", coordinator="Alpha",
                   assignments=[dict(perspective="regressions", model="requested")])
        self.case.write_text(json.dumps(case))
        route = self.route("--case", self.case)
        self.assertEqual(route["requested_assignments"], inv["assignments"])
        self.assertEqual(route["action"], "coordinated_review")
        key = self.pin()
        self.cli("close", key, "insufficient", "Pendiente", "--next", "Pregunta")
        self.assertEqual(json.loads(self.cli("handoff", key))["invocation"], inv)

    def test_flujo_manual(self):
        key = self.pin("check")
        self.assertEqual(json.loads(self.cli("check", key))["pending"], ["saldo"])
        self.note(key)
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        self.run_test(key)
        self.close(key)
        self.assertEqual(json.loads(self.cli("check", key))["status"], "verified")
        self.note(key, code=2, error="cerrada")
        doc = json.loads(self.card.read_bytes())
        self.assertEqual(doc["events"][0]["source"], "manual")
        self.assertEqual([e["kind"] for e in doc["events"]], ["note", "run", "close"])

    def test_no_checks_declared(self):
        case = json.loads(self.case.read_text())
        case["required"] = {}
        self.case.write_text(json.dumps(case))
        key = self.pin()
        expected = dict(status="none_declared", declared=0, passed=0, failed=0, unrun=0)
        for reply in (self.cli("check", key), self.cli("advance", key, "--next", "Recoger")):
            self.assertEqual(json.loads(reply)["required_checks"], expected)
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        reply = self.cli("close", key, "insufficient", "Falta prueba", "--next", "Recoger")
        self.assertEqual(json.loads(reply)["required_checks"], expected)
        self.assertEqual(json.loads(self.cli("handoff", key))["required_checks"], expected)

    def test_required_checks_latest_attempt(self):
        self.file.write_text("raise SystemExit(0 if __import__('os').getenv('DEMO_GREEN') else 1)")
        self.sha = self.commit()
        key = self.pin()
        def summary():
            return json.loads(self.cli("check", key))["required_checks"]
        self.assertEqual(summary()["status"], "incomplete")
        self.env.pop("DEMO_GREEN", None)
        self.run_test(key, code=1)
        self.assertEqual(summary()["failed"], 1)
        self.env["DEMO_GREEN"] = "1"
        self.run_test(key)
        self.assertEqual(summary(), dict(status="passed", declared=1, passed=1, failed=0, unrun=0))

    def test_model_assignments_are_bound_to_identity(self):
        case = json.loads(self.case.read_text())
        case["invocation"] = dict(version=1, caller="meta-harness", attempt=1, limit=1,
            coordinator="demo", criteria=[case["scope"]], assignments=[dict(perspective="estados", model="modelo-a")])
        self.case.write_text(json.dumps(case))
        key = self.pin()
        self.run_test(key)
        self.note(key)
        self.cli("close", key, "rejected", "Caso de prueba", "--next", "Archivar")
        handoff = json.loads(self.cli("handoff", key))
        self.assertEqual(handoff["invocation"]["assignments"],
                         [dict(perspective="estados", model="modelo-a")])
        case["invocation"]["assignments"][0]["model"] = "modelo-b"
        self.case.write_text(json.dumps(case))
        self.cli("check", key, code=2, error="OBJETIVO_NO_COINCIDE")
        case["invocation"]["assignments"] = [dict(perspective="estados", model="")]
        self.case.write_text(json.dumps(case))
        self.cli("check", key, code=2, error="Asignaciones inválidas")

    def test_commit_equivocado(self):
        key = self.pin()
        self.file.write_text("print(2)")
        self.commit()
        self.note(key, code=2, error="commit")
        self.card = self.home / "otra.json"
        self.cli("pin", self.sha, code=2, error="commit")
        self.assertFalse(self.card.exists())

    def test_mismo_estado_distinto_contenido(self):
        self.file.write_bytes(b"a\x00")
        key = self.pin()
        old = self.git("status", "--short")
        self.file.write_bytes(b"b\x00")
        self.assertEqual(old, self.git("status", "--short"))
        self.note(key, code=2, error="local")

    def test_entrada_nueva(self):
        path = self.repo / "a b.txt"
        path.write_bytes(b"aa")
        key = self.pin()
        path.write_bytes(b"ab")
        self.run_test(key, code=2, error="local")

    def test_index(self):
        self.file.write_text("print(1)")
        key = self.pin()
        self.git("add", ".")
        self.cli("check", key, code=2, error="local")

    def test_verde_ajeno_mismo_commit(self):
        old = self.pin()
        self.run_test(old)
        evidence = json.loads(self.card.read_bytes())["events"]
        self.card = self.home / "segunda.json"
        key = self.pin()
        self.assertNotEqual(key, old)
        self.run_test(old, code=2, error="REVISION_NO_COINCIDE")
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        doc = json.loads(self.card.read_bytes())
        doc["events"] = evidence
        self.card.write_text(json.dumps(doc))
        self.close(key, code=2, error="EVIDENCIA_AJENA")

    def test_otra_carpeta_y_otro_repo(self):
        key = self.pin()
        folder = self.repo / "sub"
        folder.mkdir()
        self.cli("check", key, cwd=folder, code=2, error="folder")
        clone = self.home / "otro"
        shutil.copytree(self.repo, clone)
        self.cli("check", key, cwd=clone, code=2, error="repo")
        self.git("remote", "add", "origin", "demo.invalid")
        self.cli("check", key, code=2, error="origin")

    def test_ticket_y_alcance(self):
        key = self.pin()
        original = json.loads(self.case.read_bytes())
        for k in ("ticket", "scope"):
            self.case.write_text(json.dumps(dict(original, **{k: "otro"})))
            self.note(key, code=2, error=k)

    def test_verde_con_mutacion(self):
        self.file.write_text("open('nuevo', 'w').close()")
        key = self.pin()
        before = self.card.read_bytes()
        self.run_test(key, code=2, error="CAMBIO_DURANTE")
        self.assertEqual(before, self.card.read_bytes())

    def test_rojo_y_comando_distinto(self):
        self.file.write_text("raise SystemExit(4)")
        key = self.pin("check")
        self.cli("run", "--name", "saldo", "--next", "x", key, "--", sys.executable,
                 "-V", code=2, error="COMANDO_NO_COINCIDE")
        self.run_test(key, code=1)
        self.assertEqual(json.loads(self.card.read_bytes())["events"][0]["code"], 4)
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        self.cli("close", key, "insufficient", "Falla saldo", "--next", "Diagnosticar")

    def test_limite(self):
        key = self.pin("profundo")
        for n in [1, 2, 3]:
            self.cli("note", key, "Alternativa", "--author", "CM", "--next", "Juez",
                     "--round", str(n), code=2 if n == 3 else 0)

    def test_sin_sobrescribir(self):
        self.pin()
        before = self.card.read_bytes()
        self.cli("pin", self.sha, code=2, error="existente")
        self.assertEqual(before, self.card.read_bytes())
        self.card = self.repo / "ficha.json"
        self.cli("pin", self.sha, code=2, error="fuera")

    def test_saldo_rechaza_redondeo(self):
        shutil.copyfile(BASE / "fixtures/prueba.py", self.file)
        (self.repo / "saldo.py").write_text(
            "def saldo(a,b): return int(float(a)-float(b))\n")
        key = self.pin("check")
        self.run_test(key, code=1)
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        shutil.copyfile(BASE / "fixtures/saldo.py", self.repo / "saldo.py")
        self.cli("check", key, code=2, error="local")
        self.card = self.home / "corregida.json"
        new = self.pin("check")
        self.run_test(new)
        self.close(new)

    def test_cambio_tras_prueba_y_nota_manual(self):
        key = self.pin()
        self.run_test(key)
        self.note(key)
        self.file.unlink()
        self.close(key, code=2, error="local")

    def test_sin_prueba_declarada(self):
        case = json.loads(self.case.read_bytes())
        case["required"] = {}
        self.case.write_text(json.dumps(case))
        key = self.pin()
        self.note(key)
        self.close(key, code=2, error="FALTAN_PRUEBAS")
        self.cli("close", key, "insufficient", "Sin prueba", "--next", "Definir prueba")

    def test_objetivo_desde_subcarpeta(self):
        sub = self.repo / "src"
        sub.mkdir()
        key = self.cli("pin", self.sha, cwd=sub)
        self.cli("check", key, cwd=sub)
        self.file.write_text("print(2)")
        self.cli("check", key, cwd=sub, code=2, error="local")

    def test_hallazgo_adicional_no_rechaza_objetivo(self):
        case = json.loads(self.case.read_bytes())
        case["additional"] = {"pie": [sys.executable, "-B", "-c", "raise SystemExit(1)"]}
        self.case.write_text(json.dumps(case))
        key = self.pin("check")
        self.note(key)
        self.run_test(key)
        self.cli("run", "--name", "pie", "--next", "Evaluar pie", key, "--",
                 *case["additional"]["pie"], code=1)
        self.close(key)
        state = json.loads(self.cli("check", key))
        self.assertEqual(state["status"], "verified")
        self.assertEqual(state["pending"], [])
        self.assertEqual(state["additional"], {"pie": 1})

    def test_fallo_obligatorio_sigue_bloqueando(self):
        case = json.loads(self.case.read_bytes())
        case["additional"] = {"pie": [sys.executable, "-B", "-c", "pass"]}
        self.case.write_text(json.dumps(case))
        self.file.write_text("raise SystemExit(1)")
        key = self.pin()
        self.note(key)
        self.run_test(key, code=1)
        self.close(key, code=2, error="FALTAN_PRUEBAS")


    def configure_invocation(self, caller, attempt=1, limit=2):
        case = json.loads(self.case.read_bytes())
        case["invocation"] = dict(version=1, caller=caller, attempt=attempt, limit=limit,
                                  criteria=["El saldo conserva los centavos"])
        if caller == "meta-harness":
            case["invocation"]["coordinator"] = "demo"
        self.case.write_text(json.dumps(case))

    def test_handoff_directo_y_coordinado(self):
        for caller, recipient in [("standalone", "user"), ("meta-harness", "coordinator")]:
            with self.subTest(caller=caller):
                self.configure_invocation(caller)
                self.card = self.home / (caller + ".json")
                key = self.pin("check")
                self.cli("handoff", key, code=2, error="REVISION_ABIERTA")
                self.note(key)
                self.run_test(key)
                self.close(key)
                result = json.loads(self.cli("handoff", key))
                self.assertEqual(result["contract_version"], 1)
                self.assertEqual(result["key"], key)
                self.assertEqual(result["recipient"], recipient)
                self.assertEqual(result["verdict"], "verified")
                self.assertEqual(result["recommendation"], "complete")
                self.assertEqual(result["required"], {"saldo": 0})
                self.assertEqual(result["target"]["commit"], self.sha)
                self.assertEqual(result["invocation"]["criteria"], ["El saldo conserva los centavos"])
                self.assertEqual(result["evidence"][-1]["decision"], "verified")
                self.assertEqual(result, json.loads(self.cli("handoff", key)))

    def test_named_coordinators_and_identity(self):
        for name in ("coordinator", "otro-harness"):
            with self.subTest(coordinator=name):
                self.configure_invocation("meta-harness")
                case = json.loads(self.case.read_text())
                case["invocation"]["coordinator"] = name
                self.case.write_text(json.dumps(case))
                self.card = self.home / (name + ".json")
                key = self.pin()
                self.cli("close", key, "insufficient", "Falta evidencia", "--next", "Recoger")
                result = json.loads(self.cli("handoff", key))
                self.assertEqual(result["recipient"], "coordinator")
                self.assertEqual(result["invocation"]["coordinator"], name)
                import runpy
                receive = runpy.run_path(str(BASE / "examples/meta_harness.py"))["receive"]
                target = json.loads(self.card.read_bytes())["target"]
                delivered = receive(CLI, self.case, self.card, self.repo, key, target, allowed=set())
                self.assertEqual(delivered["verdict"], "insufficient")
                wrong_target = dict(target, invocation=dict(target["invocation"], coordinator="otro"))
                with self.assertRaisesRegex(ValueError, "incompatible"):
                    receive(CLI, self.case, self.card, self.repo, key, wrong_target, allowed=set())
                case["invocation"]["coordinator"] = "cambiado"
                self.case.write_text(json.dumps(case))
                self.cli("handoff", key, code=2, error="OBJETIVO_NO_COINCIDE")

    def test_coordinator_invalid_for_direct_use(self):
        self.configure_invocation("standalone")
        case = json.loads(self.case.read_text())
        case["invocation"]["coordinator"] = "coordinator"
        self.case.write_text(json.dumps(case))
        self.cli("pin", self.sha, code=2, error="Coordinador inválido")

    def test_handoff_decision_y_limite(self):
        for i, (decision, followup, attempt, expected) in enumerate([
            ("insufficient", "collect_evidence", 1, "collect_evidence"),
            ("rejected", "revise", 1, "revise"),
            ("insufficient", "collect_evidence", 2, "ask_user"),
            ("rejected", "revise", 2, "ask_user"),
            ("insufficient", None, 1, "ask_user"),
        ]):
            with self.subTest(i=i):
                self.configure_invocation("meta-harness", attempt)
                self.card = self.home / f"review{i}.json"
                key = self.pin()
                args = ["--followup", followup] if followup else []
                self.cli("close", key, decision, "Fundamento de ejemplo", "--next", "Paso", *args)
                message = json.loads(self.cli("handoff", key))
                self.assertEqual(message["verdict"], decision)
                self.assertEqual(message["recommendation"], expected)
                self.assertIsNone(message["required"]["saldo"])

    def test_handoff_identidad_y_compatibilidad(self):
        key = self.pin("check")
        self.run_test(key)
        self.close(key)
        self.assertEqual(json.loads(self.cli("handoff", key))["recipient"], "user")
        self.configure_invocation("meta-harness")
        self.cli("handoff", key, code=2, error="OBJETIVO_NO_COINCIDE")
        self.configure_invocation("desconocido")
        self.cli("pin", self.sha, code=2, error="inválido")
        self.configure_invocation("meta-harness", 3, 2)
        self.cli("pin", self.sha, code=2, error="presupuesto")

    def test_consumidor_del_meta_harness(self):
        import runpy
        receive = runpy.run_path(str(BASE / "examples/meta_harness.py"))["receive"]
        self.configure_invocation("meta-harness")
        key = self.pin()
        target = json.loads(self.card.read_bytes())["target"]
        self.cli("close", key, "insufficient", "Falta una observación del resultado",
                 "--followup", "collect_evidence", "--next", "Observar la transición")
        args = (CLI, self.case, self.card, self.repo, key)
        result = receive(*args, target, allowed={"collect_evidence"})
        self.assertEqual(result, dict(key=key, verdict="insufficient", next_action="collect_evidence"))
        self.assertEqual(receive(*args, target, allowed=set())["next_action"], "ask_user")
        with self.assertRaisesRegex(ValueError, "incompatible"):
            receive(*args, dict(target, ticket="otro"), allowed={"collect_evidence"})


    def test_muestra_externa_y_contraejemplo(self):
        self.limit_reviews(3)
        case = json.loads(self.case.read_bytes())
        criterion = case["scope"]
        case["proof"] = {criterion: ["saldo", "@observation"]}
        self.case.write_text(json.dumps(case))
        key = self.pin()
        def advance(code=0):
            return json.loads(self.cli("advance", key, "--next", "Evaluar", code=code))
        def observation(result):
            self.cli("note", key, "Captura sintética identificada: A", "--criterion", criterion,
                     "--result", result, "--author", "Eva", "--next", "Evaluar")
        self.assertEqual(advance()["action"], "collect_evidence")
        self.assertEqual(advance()["executed"], [])
        self.run_test(key)
        self.close(key, code=2, error="CRITERIO_ABIERTO")
        observation("failed")
        self.assertEqual(advance(1)["action"], "resolve_failure")
        self.close(key, code=2, error="CRITERIO_ABIERTO")
        observation("passed")
        self.assertEqual(advance()["action"], "review")
        self.close(key, code=2, error="INCOMPLETA")
        for name in ("Uno", "Dos", "Tres"):
            slot = self.book(key, name, "judge" if name == "Tres" else "perspective")["slot"]
            self.answer(key, slot, name, name)
        self.close(key)
        self.assertEqual(json.loads(self.cli("handoff", key))["criteria_results"], {criterion: "passed"})

    def test_lote_se_detiene_y_reanuda(self):
        case = json.loads(self.case.read_bytes())
        self.file.write_text("raise SystemExit(3)")
        case["required"]["posterior"] = [sys.executable, "-B", "-c", "pass"]
        self.case.write_text(json.dumps(case))
        key = self.pin("check")
        result = json.loads(self.cli("advance", key, "--next", "Evaluar", code=1))
        self.assertEqual(result["executed"], ["saldo"])
        again = json.loads(self.cli("advance", key, "--next", "Evaluar", code=1))
        self.assertEqual(again["executed"], [])
        self.file.write_text("pass")
        self.cli("advance", key, "--next", "Evaluar", code=2, error="OBJETIVO_NO_COINCIDE")
        self.card = self.home / "nueva.json"
        new = self.pin("check")
        result = json.loads(self.cli("advance", new, "--next", "Evaluar"))
        self.assertEqual(result["executed"], ["saldo", "posterior"])
        self.assertEqual(result["action"], "decide")
        self.assertEqual(json.loads(self.cli("advance", new, "--next", "Evaluar"))["executed"], [])

    def test_lote_no_acredita_mutacion(self):
        self.file.write_text("open('otro', 'w').close()")
        key = self.pin()
        self.cli("advance", key, "--next", "Evaluar", code=2, error="CAMBIO_DURANTE")
        self.assertFalse(json.loads(self.card.read_bytes())["events"])


    def test_focused_y_tabla(self):
        self.limit_reviews(1)
        import io
        import runpy
        key = self.pin("focused")
        self.assertEqual(json.loads(self.cli("advance", key, "--next", "Revisar"))["action"],
                         "focused_review")
        slot = self.book(key, "CM")["slot"]
        self.answer(key, slot, "CM", "demo")
        self.close(key)
        out = io.StringIO()
        export = runpy.run_path(str(BASE / "examples/review_table.py"))["export"]
        export([self.card,self.card], out)
        self.assertEqual(len(out.getvalue().splitlines()), 2)
        self.assertIn("Arreglo confirmado",out.getvalue())

    def test_docs_only(self):
        tool = CLI.with_name("docs_only.py")
        def classified(base, head):
            return subprocess.run([sys.executable,"-B",tool,base,head,"--allow","README.md"],
                                  cwd=self.repo, env=self.env,capture_output=True).returncode
        (self.repo / "README.md").write_text("Guía")
        docs = self.commit()
        self.assertEqual(classified(self.sha, docs), 0)
        self.file.write_text("pass")
        self.assertNotEqual(classified(self.sha, docs), 0)
        code = self.commit()
        self.assertEqual(classified(docs, code), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
