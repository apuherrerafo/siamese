"""Benchmark local pareado de tres checks ya elegidos, sin agentes ni red."""
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.test_flow import Demo


def main():
    demo = Demo()
    demo.setUp()
    try:
        case = json.loads(demo.case.read_bytes())
        for name, expression in [("cero", "70-70 == 0"), ("negativo", "20-70 == -50")]:
            case["required"][name] = [sys.executable, "-B", "-c", "assert " + expression]
        demo.case.write_text(json.dumps(case))
        results = {"run": [], "advance": []}
        for pair in range(6):
            order = ("run", "advance") if pair % 2 == 0 else ("advance", "run")
            for mode in order:
                demo.card = demo.home / f"{pair}-{mode}.json"
                key = demo.pin("check")
                start = time.perf_counter()
                if mode == "advance":
                    demo.cli("advance", key, "--next", "Evaluar")
                else:
                    for name, command in case["required"].items():
                        demo.cli("run", "--name", name, "--next", "Evaluar", key, "--", *command)
                elapsed = time.perf_counter() - start
                events = json.loads(demo.card.read_bytes())["events"]
                assert [(e["name"], e["code"]) for e in events] == [(n, 0) for n in case["required"]]
                results[mode].append(round(elapsed * 1000, 2))
        print(json.dumps({"milliseconds": results,
            "median_ms": {m: statistics.median(v) for m, v in results.items()}}, indent=2))
    finally:
        demo.doCleanups()


if __name__ == "__main__":
    main()
