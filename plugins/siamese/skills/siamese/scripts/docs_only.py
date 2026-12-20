"""Clasificar dos commits completos de un árbol limpio. Ejecutar desde su raíz."""
import argparse
import os
from pathlib import Path
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", *args])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("candidate")
    parser.add_argument("--allow", action="append", default=[])
    args = parser.parse_args()
    for sha in (args.base, args.candidate):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
            parser.error("Se requieren dos SHA completos")
        if git("rev-parse", "--verify", sha+"^{commit}").decode().strip() != sha:
            parser.error("Commit inválido")
    if git("rev-parse", "--show-prefix").strip() or git("rev-parse", "HEAD").decode().strip() != args.candidate:
        parser.error("Usar la raíz y el HEAD acordados")
    if git("status","--porcelain=v2","--untracked-files=all","--ignore-submodules=none"):
        parser.error("El objetivo incluye cambios locales; revisar la ficha completa")
    allowed = set(args.allow)
    for path in allowed:
        if path != "README.md" and not (path.startswith("docs/") and path.endswith(".md")):
            parser.error("Autorizar solo rutas Markdown explícitas de documentación")
    paths = git("diff","--name-only","--no-renames","-z",args.base,args.candidate,"--")
    changed = {os.fsdecode(x) for x in paths.split(b"\0") if x}
    if changed - allowed:
        print("Revisar cambios:", sorted(changed - allowed))
        return 1
    for sha in (args.base, args.candidate):
        for path in changed:
            entry = git("ls-tree", sha, "--", ":(literal)" + path)
            if entry and not entry.startswith(b"100644 blob "):
                print("Modo no documental:", path)
                return 1
    print("Diferencia limitada a rutas acordadas:", sorted(changed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
