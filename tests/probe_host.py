"""Real Codex skill discovery without a model turn or hook authorization."""
from host_lifecycle import exercise, host, inspect, prepare


def probe(work, server):
    project, env, _, config, hookfile, _ = prepare(work, server)
    skill = project / ".agents/skills/context-keeper/SKILL.md"
    with host(project, env) as client:
        entries = inspect(client, project, config, hookfile)
        assert all(h["trustStatus"] == "untrusted" for h in entries)
        print({h["eventName"]: h["trustStatus"] for h in entries})
        result = client.rpc("skills/list", cwds=[str(project)], forceReload=True)["data"][0]
        found = [s["name"] for s in result["skills"] if s["enabled"] and s["path"] == str(skill)]
        print("skill", found)
        assert found == ["context-keeper"] and not server.seen


if __name__ == "__main__":
    exercise(probe)
