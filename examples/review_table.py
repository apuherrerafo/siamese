"""Exportar una fila por informe registrado, incluso al recibir una ficha duplicada."""
import csv
import json
from pathlib import Path
import sys


def export(paths, stream):
    writer = csv.writer(stream)
    writer.writerow(["revision", "modo", "autor", "pregunta", "hallazgo", "impacto", "dictamen"])
    seen = set()
    for path in paths:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        key = doc["key"]
        if key in seen:
            continue
        seen.add(key)
        for event in doc["events"]:
            if event["kind"] == "note" and "question" in event:
                writer.writerow([key,doc["mode"],event["author"],event["question"],
                                 event["finding"],event["impact"],doc.get("decision","open")])


if __name__ == "__main__":
    export(sys.argv[1:], sys.stdout)
