"""Exercise real local Codex hooks with an isolated home and loopback-only model fixture."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading

BASE = Path(__file__).resolve().parents[1]


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        self.server.seen.append(self.path)
        if self.server.pause.is_set():
            self.server.started.set()
            self.server.release.wait(15)
            return
        if self.path.endswith("/compact"):
            payload = {"id": "cmp_1", "object": "response.compaction",
                       "output": [{"type": "compaction", "id": "cmp_1", "encrypted_content": "fixture"}]}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())
            return
        if not self.path.endswith("/responses"):
            self.send_error(404)
            return
        if b"context-keeper restore" in data:
            self.server.reminded = True
        item = {"id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "fixture response", "annotations": []}]}
        self.respond(item)

    def respond(self, item):
        events = [
            {"type": "response.created", "response": {"id": "resp_test", "status": "in_progress"}},
            {"type": "response.output_item.added", "output_index": 0, "item": dict(item, status="in_progress")},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": "resp_test", "status": "completed",
                                                        "output": [item]}}
        ]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in events:
            self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.notifications = []
        self.seq = 0

    def receive(self):
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("app-server closed or timed out")
        msg = json.loads(line)
        if "method" in msg:
            if "id" in msg:
                raise RuntimeError("Unexpected server request " + msg["method"])
            self.notifications.append(msg)
        return msg

    def rpc(self, method, **params):
        self.seq += 1
        req = {"method": method, "params": params, "id": self.seq}
        print(json.dumps(req), file=self.proc.stdin, flush=True)
        while True:
            msg = self.receive()
            if msg.get("id") == self.seq:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']['message'][:300]}")
                return msg["result"]

    def wait(self, method):
        while True:
            for i, msg in enumerate(self.notifications):
                if msg["method"] == method:
                    return self.notifications.pop(i)["params"]
            self.receive()


@contextmanager
def host(project, env):
    with subprocess.Popen(["codex", "app-server"], cwd=project, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8") as proc:
        timer = threading.Timer(50, proc.kill)
        timer.start()
        try:
            client = Client(proc)
            hello = client.rpc("initialize", clientInfo={"name": "ck-lifecycle", "version": "1"},
                               capabilities={"experimentalApi": True})
            print(hello["userAgent"], flush=True)
            print('{"method":"initialized","params":{}}', file=proc.stdin, flush=True)
            yield client
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
            timer.cancel()


def prepare(work, server):
    project = work / "报表 demo"
    home = work / "codex-home"
    home.mkdir()
    shutil.copytree(BASE / "assets/demo", project)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CODEX_", "OPENAI_", "GIT_"))}
    env.update(CODEX_HOME=str(home), CK_HOME=str(work / "state"), NO_PROXY="127.0.0.1,localhost",
               USERPROFILE=str(work), HOME=str(work), GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
    subprocess.run(["git", "init", "-q"], env=env, cwd=project, check=True)
    skill = project / ".agents/skills/context-keeper"
    skill.mkdir(parents=True)
    for name in ("scripts", "agents"):
        shutil.copytree(BASE / name, skill / name, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(BASE / "SKILL.md", skill)
    ck = skill / "scripts/ck.py"

    def run(*args):
        return subprocess.check_output([sys.executable, "-I", str(ck), *args], env=env, cwd=project).decode()

    run("init")
    run("capture", BASE / "assets/start.json")
    run("capture", BASE / "assets/revise.json")
    config = json.loads(run("hooks-config"))
    hookfile = home / "hooks.json"
    hookfile.write_text(json.dumps(config), encoding="utf-8")
    toml = home / "config.toml"
    toml.write_text(f"""model = "gpt-5.4"
model_provider = "fixture"
approval_policy = "never"
sandbox_mode = "read-only"
[features]
plugins = false
apps = false
multi_agent_v2 = true
[model_providers.fixture]
name = "Local test fixture"
base_url = "http://127.0.0.1:{server.server_port}/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 0
stream_max_retries = 0
[analytics]
enabled = false
[projects.{json.dumps(str(project),ensure_ascii=False)}]
trust_level = "trusted"
""", encoding="utf-8")
    return project, env, run, config, hookfile, toml


def inspect(client, project, config, hookfile):
    info = client.rpc("hooks/list", cwds=[str(project)])["data"][0]
    assert not info["errors"]
    own = [h for h in info["hooks"] if Path(h["sourcePath"]).resolve() == hookfile]
    assert len(own) == len(config["hooks"]) == 6
    return own


def test(work, server):
    project, env, run, config, hookfile, toml = prepare(work, server)

    # Trust only exact fixture commands and only inside this temporary CODEX_HOME.
    with host(project, env) as client:
        verified = inspect(client, project, config, hookfile)
        with toml.open("a", encoding="utf-8") as f:
            for h in verified:
                assert h["source"] == "user" and h["trustStatus"] == "untrusted"
                event = h["eventName"][0].upper() + h["eventName"][1:]
                assert h["command"] == config["hooks"][event][0]["hooks"][0]["command"]
                print(f'[hooks.state.{json.dumps(h["key"],ensure_ascii=False)}]', file=f)
                print(f'trusted_hash = {json.dumps(h["currentHash"])}', file=f)

    with host(project, env) as client:
        assert all(h["trustStatus"] == "trusted" for h in inspect(client, project, config, hookfile))
        thread = client.rpc("thread/start", cwd=str(project), modelProvider="fixture")["thread"]["id"]
        text = [{"type": "text", "text": "继续", "text_elements": []}]
        (project / "exporter.py").write_text("# modified externally\n", encoding="utf-8")
        client.rpc("turn/start", threadId=thread, input=text)
        result = client.wait("turn/completed")["turn"]
        print("first turn", result["status"], server.seen, flush=True)
        assert result["status"] == "completed", result.get("error")
        assert server.reminded, "SessionStart context missing from first model request"
        client.rpc("thread/compact/start", threadId=thread)
        result = client.wait("turn/completed")["turn"]
        print("compaction", result["status"], server.seen, flush=True)
        assert result["status"] == "completed", result.get("error")
        server.pause.set()
        turn = client.rpc("turn/start", threadId=thread, input=text)["turn"]["id"]
        assert server.started.wait(10), "second model request not received"
        client.rpc("turn/interrupt", threadId=thread, turnId=turn)
        server.release.set()
        assert client.wait("turn/completed")["turn"]["status"] == "interrupted"
        client.rpc("thread/archive", threadId=thread)
        completed = []
        for msg in client.notifications:
            if msg["method"] == "hook/completed":
                r = msg["params"]["run"]
                print("hook", r["eventName"], r["status"])
                assert r["status"] == "completed"
                completed.append(r["eventName"])
        assert completed.count("sessionStart") >= 2, completed
    events = {row["event"]: row for row in map(json.loads, run("events").splitlines())}
    print("events", events.keys(), "reminder", server.reminded)
    assert set(events) == set(config["hooks"]) - {"SessionStart"}
    assert all(e["rev"] == 2 and "exporter.py" in e["changed"] for e in events.values())
    assert "待复核" in run("restore")
    assert server.reminded
    server.reminded = False
    server.pause.clear()
    cli = subprocess.run(["codex", "exec", "--ephemeral", "--json", "继续"],
                         cwd=project, env=env, timeout=35, capture_output=True)
    assert cli.returncode == 0 and b"fixture response" in cli.stdout, cli.stderr.decode(errors="replace")[-400:]
    assert server.reminded
    print("codex exec: SessionStart reminder delivered to loopback model")


def exercise(scenario, handler=Fixture):
    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        server.seen = []
        server.pause = threading.Event()
        server.started = threading.Event()
        server.release = threading.Event()
        server.reminded = False
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            scenario(Path(folder).resolve(), server)
        finally:
            server.release.set()
            server.shutdown()


if __name__ == "__main__":
    exercise(test)
