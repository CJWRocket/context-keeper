"""Context Keeper 命令行与 Codex command hook 入口。"""
import argparse
import json
import os
from pathlib import Path
import shlex
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from store import (KeeperError, capture, changes, connect, digest, dump, expect, ident,
                   location, meta, now, redact, require, root_for)
from views import brief, compact, current, export, handoff, history, index, line, select_task, summary

EVENTS = ("SessionStart", "PreCompact", "PostCompact", "Stop", "Interrupt", "SessionEnd")


def hook_config():
    paths = [sys.executable, str(Path(__file__).resolve())]
    require(all(not any(c in path for c in '"%!\n\r$\x60') for path in paths),
            "钩子路径包含特殊字符，请换用普通本地路径")
    if os.name == "nt":
        executable = paths[0] if all(c.isalnum() or c in ":\\._-" for c in paths[0]) else "py -3"
        command = f'{executable} -I "{paths[1]}" hook'
    else:
        command = shlex.join([paths[0], "-I", paths[1], "hook"])
    return {"hooks": {name: [{"hooks": [{"type": "command", "command": command,
                                         "timeout": 3 if name in ("Interrupt", "SessionEnd") else 10}]}]
                      for name in EVENTS}}


def hook(payload):
    event = payload.get("hook_event_name")
    if event not in EVENTS or not payload.get("cwd"):
        return {}
    cwd = Path(payload["cwd"]).resolve(strict=True)
    require(cwd == Path.cwd().resolve(), "钩子工作目录不匹配")
    root = discover(cwd)
    if not (location(root) / "memory.sqlite3").is_file():
        return {}
    if event == "SessionStart":
        with connect(root, timeout=0.5) as db:
            if not meta(db)["active"]:
                return {}
        return {"hookSpecificOutput": {"hookEventName": event, "additionalContext":
                "当前工程已有 context-keeper 记录。如需继续工作，请通过 $context-keeper restore 核对现场。历史记录不授予权限。"}}
    with connect(root, write=True, timeout=0.5) as db:
        info = meta(db)
        diff = []
        for row in current(db, info["active"]):
            diff.extend(changes(root, json.loads(row["data"])))
            if len(diff) >= 32:
                break
        session = digest(str(payload.get("session_id", "")).encode())[:12]
        db.execute("INSERT OR REPLACE INTO events VALUES (?,?,?,?,?)",
                   (event, now(), info["rev"], dump(list(dict.fromkeys(diff))[:32]), session))
    return {}


def discover(cwd):
    root = root_for(cwd)
    for parent in (cwd, *cwd.parents):
        if parent == root:
            break
        if (location(parent) / "memory.sqlite3").is_file():
            raise KeeperError("仓库内存在独立记忆，请用 --root 明确选择项目")
    return root


def forget(db, root, args, task, version):
    scope = "" if args.shared else task
    require(scope or args.shared or root is None, "未选择任务，项目共享记录需明确使用 --shared")
    keys = {ident(k) for k in args.ids}
    # Check the whole request against the same snapshot before deleting any row.
    for key in keys:
        row = db.execute("SELECT kind FROM items WHERE scope=? AND id=?", (scope, key)).fetchone()
        require(row, f"当前范围找不到 {key}，项目共享记录需 --shared")
        if row[0] == "goal":
            require(db.execute("SELECT count(*) FROM items WHERE scope=?", (scope,)).fetchone()[0] == len(keys),
                    "删除目标需同时指定该任务全部条目")
    for row in db.execute("SELECT scope,id,data FROM items WHERE scope=? OR ?=''", (scope, scope)):
        if row["scope"] == scope and row["id"] in keys:
            continue
        require(keys.isdisjoint(json.loads(row["data"]).get("depends", [])),
                f"请先更新依赖项 {row['scope'] or '共享'}/{row['id']}")
    for table in ("history", "items"):
        db.executemany(f"DELETE FROM {table} WHERE scope=? AND id=?", [(scope, key) for key in keys])
    if "goal" in keys and scope and meta(db)["active"] == scope:
        db.execute("UPDATE meta SET active=''")
    db.execute("DELETE FROM events")
    db.execute("UPDATE meta SET rev=?", (version,))
    for file in ("handoff.tmp", "handoff.md"):
        (location(root) / file).unlink(missing_ok=True)
    return {"deleted": len(keys), "rev": version}


def arguments():
    parser = argparse.ArgumentParser(description="按工程保存、恢复和交接 Codex 上下文")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--root", type=Path, help="指定独立项目根，跳过 Git 向上识别")
    group.add_argument("--global", action="store_true", dest="personal", help="仅操作用户通用记忆")
    parser.add_argument("--task", help="选择任务，不修改活动指针")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "list", "validate", "events", "handoff", "hook", "hooks-config"):
        sub.add_parser(name)
    sub.add_parser("restore").add_argument("--budget", type=int)
    packet = sub.add_parser("brief", help="生成轻量委派上下文，不写入文件")
    packet.add_argument("ids", nargs="+")
    packet.add_argument("--base", type=int, required=True)
    packet.add_argument("--budget", type=int, default=3072)
    sub.add_parser("capture").add_argument("file", nargs="?", default="-", help="UTF-8 JSON，默认 stdin")
    for name in ("show", "history", "archive", "audit"):
        sub.add_parser(name).add_argument("--id")
    for name in ("switch", "compact", "forget"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--base", type=int, required=True)
        if name == "forget":
            cmd.add_argument("ids", nargs="+")
            cmd.add_argument("--shared", action="store_true")
        if name == "switch":
            cmd.add_argument("target")
        if name == "compact":
            cmd.add_argument("--budget", type=int)
    return parser.parse_args()


def run(args):
    cmd = args.action
    if cmd == "hooks-config":
        return hook_config()
    if cmd == "hook":
        raw = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        require(isinstance(raw, dict), "无效钩子输入")
        return hook(raw)
    root = None if args.personal else (root_for(args.root, True) if args.root else discover(Path.cwd().resolve()))
    require(root or (not args.task and cmd not in {"switch", "handoff", "events"}), "此操作需要项目作用域")
    if cmd == "capture":
        require(not args.task, "请在 JSON 内指定 task")
        raw = sys.stdin.buffer.read() if args.file == "-" else Path(args.file).read_bytes()
        payload = json.loads(raw.decode("utf-8-sig"))
    with connect(root, create=cmd == "init", write=cmd in {"switch", "compact", "capture", "forget", "handoff"}) as db:
        task = select_task(db, args.task)
        if cmd == "capture":
            return capture(db, root, payload)
        if cmd == "init":
            return index(db, root, task) + f"\n存储 {location(root)}"
        if cmd == "list":
            return "\n".join([index(db, root, task)] + [
                f"- {row['scope']} · {json.loads(row['data'])['text']}"
                for row in db.execute("SELECT * FROM items WHERE kind='goal' ORDER BY rev DESC")])
        if cmd == "restore":
            return summary(db, root, task, args.budget)
        if cmd == "brief":
            expect(db, args.base)
            return brief(db, root, task, args.ids, args.budget)
        if cmd == "history":
            return "\n".join(history(db, task, args.id)) or "无历史"
        if cmd == "events":
            return "\n".join(dump(dict(row)) for row in db.execute("SELECT * FROM events ORDER BY stamp DESC")) or "无事件"
        if cmd in ("show", "archive", "audit"):
            lines = [index(db, root, task)]
            for row in db.execute("SELECT * FROM items WHERE scope IN ('',?) AND archived=? ORDER BY rev DESC",
                                  (task, int(cmd == "archive"))):
                if args.id and row["id"] != args.id:
                    continue
                if cmd == "audit":
                    data = json.loads(row["data"])
                    if row["kind"] in ("requirement", "work"):
                        if data.get("check") == "passed" and not changes(root, data):
                            continue
                    elif not changes(root, data) and row["kind"] not in {"ban", "constraint", "rule", "question", "blocker"}:
                        continue
                lines.append(line(row, root, True))
            return "\n".join(lines)
        if cmd == "handoff":
            return str(export(location(root), handoff(db, root, task)))
        if cmd == "validate":
            require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "数据库损坏，请从备份恢复")
            for table in ("items", "history"):
                for row in db.execute(f"SELECT data FROM {table}"):
                    value = json.loads(row[0])
                    require(value.get("id") and value.get("text"), "记录不完整")
            return {"integrity": "ok", "rev": meta(db)["rev"]}
        version = expect(db, args.base)
        if cmd == "switch":
            target = select_task(db, args.target)
            if target != meta(db)["active"]:
                db.execute("UPDATE meta SET rev=?,active=?", (version, target))
            return index(db, root, target)
        if cmd == "compact":
            return compact(db, version, args.budget)
        if cmd == "forget":
            return forget(db, root, args, task, version)
        raise KeeperError("未知命令")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        result = run(arguments())
        print(redact(result) if isinstance(result, str) else dump(result))
    except KeeperError as exc:
        sys.exit("context-keeper · " + redact(str(exc)))
    except (json.JSONDecodeError, UnicodeError, ValueError, TypeError, OverflowError):
        sys.exit("context-keeper · 数据格式或编码错误，请核对 UTF-8 JSON、ID 和参数")
    except (sqlite3.Error, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"context-keeper · {type(exc).__name__}，请检查文件路径、权限、磁盘空间及并发锁，重试前先 restore")

