"""Ejecutar el caso ficticio y, opcionalmente, guardar su ficha."""
import json
from pathlib import Path
import sys
import shutil
from tests.test_flow import Demo, BASE


def start(destination):
    demo = Demo()
    demo.setUp()
    try:
        for name in ("prueba.py", "saldo.py"):
            (demo.repo / name).write_bytes((BASE / "fixtures" / name).read_bytes())
        demo.sha = demo.commit()
        case = json.loads(demo.case.read_bytes())
        case["proof"] = {case["scope"]: ["saldo"]}
        demo.case.write_text(json.dumps(case))
        if destination == "--open":
            lab = Path(sys.argv[2]).resolve()
            lab.mkdir()
            shutil.copytree(demo.repo, lab / "repo")
            shutil.copyfile(demo.case, lab / "case.json")
            demo.repo = lab / "repo"
            demo.case = lab / "case.json"
            demo.card = lab / "review.json"
            print(demo.sha, demo.pin())
            return
        key = demo.pin("check")
        print("Objetivo ficticio", demo.sha)
        print(demo.cli("check", key))
        print(demo.cli("advance", key, "--next", "Evaluar saldo"))
        demo.cli("note", key, "Se admiten saldos negativos. Ver saldo.py y prueba.py.",
                 "--author", "Ejemplo simulado", "--next", "Revisar los resultados")
        demo.close(key)
        print(demo.cli("check", key))
        delivery = json.loads(demo.cli("handoff", key))
        print(json.dumps(dict(verdict=delivery["verdict"],
                              criteria=delivery["criteria_results"],
                              recipient=delivery["recipient"]), ensure_ascii=False))
        if destination:
            with Path(destination).open("x", encoding="utf-8") as out:
                json.dump(json.loads(demo.card.read_bytes()), out, indent=2)
    finally:
        demo.doCleanups()


if __name__ == "__main__":
    start(sys.argv[1] if len(sys.argv) > 1 else None)
