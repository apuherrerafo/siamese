"""Tres decisiones de Siamese sobre Git ficticio. No requiere llamadas a modelos."""
import json
from tests.test_flow import Demo


def main():
    demo = Demo()
    demo.setUp()
    try:
        for kind in ("fallo", "corregido", "falta_muestra"):
            demo.card = demo.home / (kind + ".json")
            if kind == "fallo":
                demo.file.write_text("assert 20 - 70 == 0")
            else:
                demo.file.write_text("assert 20 - 70 == -50")
            if kind == "falta_muestra":
                case = json.loads(demo.case.read_bytes())
                case["proof"] = {case["scope"]: ["saldo", "@observation"]}
                demo.case.write_text(json.dumps(case))
            key = demo.pin("check")
            route = json.loads(demo.cli("advance",key,"--next","Evaluar",code=int(kind=="fallo")))
            decision = {"fallo":"rejected","corregido":"verified","falta_muestra":"insufficient"}[kind]
            if kind == "falta_muestra":
                demo.close(key, code=2, error="CRITERIO_ABIERTO")
            demo.cli("close",key,decision,route["action"],"--next","Archivar demo")
            result = json.loads(demo.cli("handoff",key))
            print(kind, route["action"], result["verdict"], result["recipient"])
    finally:
        demo.doCleanups()


if __name__ == "__main__":
    main()
