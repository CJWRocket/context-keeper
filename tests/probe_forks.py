"""Measure two real Codex subagent rollouts in fresh, disposable profiles."""
import json
from host_lifecycle import Fixture, exercise, host, prepare

MARKER = "CK_PARENT_ONLY_"
PARENT = MARKER + "x" * (65536 - len(MARKER))


class ForkFixture(Fixture):
    def do_POST(self):
        if not self.path.endswith("/responses"):
            return self.send_error(404)
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        inputs = request["input"]
        self.server.seen.append(len(inputs))
        number = len(self.server.seen)
        if number == 2:
            tools = [tool for group in request["tools"] if group.get("name") == "collaboration"
                     for tool in group.get("tools", []) if tool["name"] == "spawn_agent"]
            assert tools and "fork_turns" in tools[0]["parameters"]["properties"]
            args = dict(fork_turns=self.server.mode, message=self.server.brief, task_name="check")
            self.respond(dict(id="fc_probe", type="function_call", namespace="collaboration",
                              name="spawn_agent", arguments=json.dumps(args, ensure_ascii=False),
                              status="completed", call_id="call_probe"))
            return
        if inputs and inputs[-1].get("type") == "agent_message":
            text = json.dumps(inputs, ensure_ascii=False)
            self.server.child_input = (MARKER in text, "禁止上传报表" in text, "test_json.py" in text)
        self.respond(dict(id=f"msg_{number}", type="message", role="assistant", status="completed",
                          content=[dict(type="output_text", text="fixture response", annotations=[])]))


def measure(work, server, mode):
    project, env, run, _, hookfile, _ = prepare(work, server)
    # Both legs use identical context, with no hook configuration.
    hookfile.unlink()
    server.mode = mode
    server.brief = run("brief", "formatB", "--base", "2")
    with host(project, env) as client:
        parent = client.rpc("thread/start", cwd=str(project), modelProvider="fixture")["thread"]["id"]
        for text in (PARENT, "验证 JSON 任务"):
            client.rpc("turn/start", threadId=parent, input=[dict(type="text", text=text, text_elements=[])])
            turns = [client.wait("turn/completed") for _ in range(1 if text == PARENT else 2)]
            assert all(t["turn"]["status"] == "completed" for t in turns)
            assert parent in {t["threadId"] for t in turns}
        child, = {t["threadId"] for t in turns} - {parent}
        assert server.child_input == (mode == "all", True, True), server.child_input
    # Never walk the user's profile. Read only the exact fixture child created above.
    file, = (work / "codex-home" / "sessions").rglob(f"rollout-*-{child}.jsonl")
    raw = file.read_bytes()
    assert (MARKER.encode() in raw) == (mode == "all")
    print(f"fork_turns={mode}: {len(raw)} bytes, child input (parent marker, ban, test)={server.child_input}")
    return len(raw)


if __name__ == "__main__":
    sizes = {}
    for mode in ("all", "none"):
        def scenario(work, server):
            sizes[mode] = measure(work, server, mode)
        exercise(scenario, ForkFixture)
    print("Difference in logical JSONL bytes:", sizes["all"] - sizes["none"])
