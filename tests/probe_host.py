"""Optional offline discovery probe. No model turn and no persisted trust."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

BASE = Path(__file__).resolve().parents[1]


def probe():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        home = work / "codex-home"
        home.mkdir()
        env = dict(os.environ, CODEX_HOME=str(home), CK_HOME=str(work / "state"))
        project = work / "sample"
        project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=project, check=True)
        skill = project / ".agents/skills/context-keeper"
        shutil.copytree(BASE, skill, ignore=shutil.ignore_patterns("tests", "__pycache__", ".git", "*.zip"))
        config = subprocess.check_output([sys.executable, "-I", str(skill / "scripts/ck.py"), "hooks-config"], env=env)
        (home / "hooks.json").write_bytes(config)
        (home / "config.toml").write_text(f"[projects.'{project}']\ntrust_level = 'trusted'\n", encoding="utf-8")
        with subprocess.Popen(["codex", "app-server"], cwd=project, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8") as proc:
            guard = threading.Timer(25, proc.kill)
            guard.start()
            try:
                def rpc(method, params, number=None):
                    msg = {"method": method, "params": params}
                    if number is not None:
                        msg["id"] = number
                    print(json.dumps(msg), file=proc.stdin, flush=True)
                    if number is not None:
                        for raw in proc.stdout:
                            response = json.loads(raw)
                            if response.get("id") == number:
                                if "error" in response:
                                    raise RuntimeError(response["error"]["code"])
                                return response["result"]
                        raise RuntimeError("No app-server response")

                hello = rpc("initialize", {"clientInfo": {"name": "ck-test", "version": "1"},
                                            "capabilities": {"experimentalApi": True}}, 1)
                print(hello["userAgent"])
                rpc("initialized", {})
                info = rpc("hooks/list", {"cwds": [str(project)]}, 2)["data"][0]
                events = {h["eventName"]: h["trustStatus"] for h in info["hooks"] if h["source"] == "user"}
                print(events, "errors", len(info["errors"]))
                result = rpc("skills/list", {"cwds": [str(project)], "forceReload": True}, 3)["data"][0]
                found = [s["name"] for s in result["skills"] if s["name"] == "context-keeper" and s["enabled"]
                         and Path(s["path"]).resolve() == (skill / "SKILL.md").resolve()]
                print("skill", found)
                assert found and len(events) == 6 and not info["errors"]
            finally:

                proc.stdin.close()
                proc.stdout.read()
                proc.wait(timeout=8)
                guard.cancel()


if __name__ == "__main__":
    probe()

