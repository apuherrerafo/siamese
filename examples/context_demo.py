"""Diagnóstico local sin modelos ni llamadas de red."""
import json
import os
from pathlib import Path
import subprocess
import sys

tool = Path(__file__).resolve().parents[1] / "plugins/siamese/skills/siamese/scripts/verify_target.py"


def diagnose(context):
    env = os.environ.copy()
    env.pop("SIAMESE_CONTEXT", None)
    if context is not None:
        env["SIAMESE_CONTEXT"] = json.dumps(context)
    process = subprocess.run([sys.executable, "-B", tool, "context"],
                             env=env, capture_output=True, text=True)
    route = json.loads(process.stdout)
    if process.returncode != 0 and route.get("action") != "ask_context":
        raise RuntimeError(process.stderr)
    return route


if __name__ == "__main__":
    bot = dict(caller="meta-harness", coordinator="Coordinator")
    for name, request, expected in [
        ("Sin contexto", None, "ask_context"),
        ("Personal", dict(caller="standalone", task="review"), "local_review"),
        ("Plan", dict(caller="standalone", task="plan"), "return_plan"),
        ("Harness", dict(caller="harness", task="review", coordinator="MiFlujo"), "coordinated_review"),
        ("Meta-harness", dict(bot, task="review"), "coordinated_review"),
        ("Una lectura", dict(bot, task="perspective", key="a"*32+"."+"b"*64, slot="c"*32), "check_then_return")
    ]:
        result = diagnose(request)
        assert result["action"] == expected, result
        print(name, result["action"], result.get("recipient", "pendiente"))
