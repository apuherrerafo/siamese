"""Install from a trusted local archive using the client's native plugin commands."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", choices=("codex", "claude"), nargs="?")
    args = parser.parse_args()
    # Codex is the documented default when both clients are installed.
    client = args.client or next((c for c in ("codex", "claude") if shutil.which(c)), None)
    if client is None:
        parser.error("Install the Codex or Claude Code CLI first.")
    binary = shutil.which(client)
    if not binary or not shutil.which("git") or sys.version_info < (3, 11):
        parser.error(f"Install Git, Python 3.11+ and the {client} CLI first.")
    root = Path(__file__).resolve().parent
    dest = Path.home() / ".siamese" / client / "1.0.2"
    if dest.exists():
        parser.error(f"Source already exists. See README for retry steps: {dest}")
    dest.mkdir(mode=0o700, parents=True)
    for name in (".agents", ".claude-plugin", "plugins"):
        shutil.copytree(root / name, dest / name)
    shutil.copyfile(root / "LICENSE", dest / "LICENSE")
    print(f"Keep the installed marketplace at {dest}", flush=True)
    for command in (["marketplace", "add", str(dest)],
                    ["add" if client == "codex" else "install", "siamese@siamese-local"]):
        subprocess.run([binary, "plugin", *command], check=True)
    if client == "codex":
        result = subprocess.run([binary, "plugin", "list", "--marketplace", "siamese-local", "--json"],
                                check=True, capture_output=True, text=True)
        installed = json.loads(result.stdout).get("installed", [])
        if not any(p.get("pluginId") == "siamese@siamese-local" and p.get("enabled")
                   and p.get("installed") for p in installed):
            parser.exit(1, "Codex did not confirm activation. See docs/install.md.\n")
        print("Siamese is enabled in Codex.")
    print(f"Open a fresh {client} session and ask to use Siamese.")


if __name__ == "__main__":
    main()

