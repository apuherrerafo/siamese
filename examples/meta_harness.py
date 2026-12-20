"""Consumidor de referencia. Devuelve una decisión local, sin ejecutar acciones."""
import json
from pathlib import Path
import subprocess
import sys


def receive(tool, case_path, card_path, folder, key, expected_target, allowed):
    """Usar la clave y el objetivo guardados al fijar la revisión."""
    raw = subprocess.check_output(
        [sys.executable, "-B", str(tool), str(case_path), str(card_path), "handoff", key],
        cwd=folder, text=True)
    result = json.loads(raw)
    expected = expected_target.get("invocation", {})
    if expected.get("caller") not in ("harness", "meta-harness") or not expected.get("coordinator"):
        raise ValueError("Falta identificar el coordinador")
    if (result["contract_version"] != 1 or result["key"] != key
            or result["recipient"] != "coordinator" or result["target"] != expected_target
            or result["invocation"] != expected_target.get("invocation")):
        raise ValueError("Entrega incompatible con el encargo")
    proposal = result["recommendation"]
    if proposal in {"revise", "collect_evidence"} and proposal not in allowed:
        proposal = "ask_user"
    return {"key": key, "verdict": result["verdict"], "next_action": proposal}
