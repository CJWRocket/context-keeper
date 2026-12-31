"""Run a real CSV test, capture synthetic history, print a standalone handoff."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parents[1]
assets = base / "assets"
project = assets / "demo"


def main():
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, CK_HOME=folder)
        def run(*args):
            return subprocess.check_output([sys.executable, "-I", str(base / "scripts/ck.py"),
                                            "--root", str(project), *args],
                                           cwd=project, env=env).decode().strip()
        subprocess.run([sys.executable, "-B", "-m", "unittest", "test_export.TestExport.test_csv"],
                       cwd=project, env=env, check=True)
        run("init")
        run("capture", str(assets / "start.json"))
        run("capture", str(assets / "revise.json"))
        print(Path(run("handoff")).read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
