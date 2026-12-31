"""本地存储、输入校验与版本控制。仅依赖 Python 标准库。"""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

PROJECT = {"project", "architecture", "environment", "interface", "lesson", "rule"}
GLOBAL = {"preference", "general-lesson"}
TASK = {"goal", "requirement", "ban", "constraint", "decision", "rejected",
        "work", "checkpoint", "blocker", "question", "milestone", "correction"}
SOURCES = {"user", "agent", "verified", "pending"}
STATES = {"todo", "doing", "done"}
CHECKS = {"pending", "passed", "failed"}
FIELDS = {"id", "kind", "text", "source", "reason", "accept", "depends", "state",
          "check", "command", "result", "proof", "files", "next", "verify", "until",
          "resolved", "error", "cause", "fix"}
MIN_BUDGET = 1024
DEFAULT_BUDGET = 6000


class KeeperError(Exception):
    pass


def require(ok, message):
    if not ok:
        raise KeeperError(message)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


# Deliberately drop the rest of a line containing a credential assignment.
KEY = re.compile(
    r"""(?ix)(?<![a-z0-9])(?:[a-z0-9]+[_-])*(?:pass(?:word|wd)?|pwd|secret|"""
    r"""(?:api|access|private|secret)[ _-]?key|(?:access|refresh|auth|id)?[ _-]?token|"""
    r"""authorization|(?:set-)?cookie|client[_-]?secret|sessionid|bearer|密码|密钥|令牌|口令)"""
    r"""['"]?(?:[ \t]*[:=：][ \t]*(?:\r?\n[ \t]*)?|[ \t]+|是|为)[^\r\n]*"""
)
VALUE = re.compile(
    r"(?i)(?<![a-z0-9])(?:sk-[\w-]{8,}|gh[pousr]_[\w-]{8,}|github_pat_[\w-]+|AKIA[A-Z0-9]{16}|"
    r"xox[baprs]-[\w-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)|(?<=://)[^/\s]+:[^/\s]+@"
)
PEM = re.compile(r"(?is)-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)")


def redact(value):
    return KEY.sub("[已脱敏]", VALUE.sub("[已脱敏]", PEM.sub("[已脱敏]", value)))


def ident(value):
    require(isinstance(value, str) and re.fullmatch(r"[\w][\w.-]{0,63}", value)
            and redact(value) == value, "标识符限 1–64 个字母、数字、汉字、点、横线或下划线，勿含凭据")
    return value


def root_for(start, explicit=False):
    path = Path(start).resolve(strict=True)
    require(path.is_dir() and redact(str(path)) == str(path), "项目路径无效或疑似包含敏感值")
    if not explicit:
        for parent in (path, *path.parents):
            marker = parent / ".git"
            if marker.is_file() or (marker / "HEAD").is_file():
                env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
                git = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                                     capture_output=True, env=env, timeout=5)
                require(git.returncode == 0 and Path(git.stdout.decode("utf-8").strip()).resolve() == parent,
                        "Git 根无法核实，请明确指定 --root")
                require(redact(str(parent)) == str(parent), "根目录包含敏感值")
                return parent
    return path


def home():
    path = Path(os.environ.get("CK_HOME", Path.home() / ".context-keeper"))
    require(path.is_absolute(), "CK_HOME 必须为绝对路径")
    return path.resolve()


def location(root):
    if root is None:
        return home() / "global"
    return home() / "projects" / digest(os.path.normcase(str(root)).encode("utf-8"))


def identity(root):
    if root is None:
        return "global"
    stat = root.stat()
    return dump([os.path.normcase(str(root)), stat.st_dev, stat.st_ino])


SCHEMA = [
    "CREATE TABLE meta (identity TEXT, rev INTEGER, active TEXT, budget INTEGER)",
    """CREATE TABLE items (scope TEXT, id TEXT, kind TEXT, data TEXT, rev INTEGER,
        stamp TEXT, archived INTEGER DEFAULT 0, PRIMARY KEY(scope,id))""",
    """CREATE TABLE history (scope TEXT,id TEXT,data TEXT,rev INTEGER,
        stamp TEXT,retired INTEGER,reason TEXT,PRIMARY KEY(scope,id,rev))""",
    """CREATE TABLE events (event TEXT PRIMARY KEY, stamp TEXT,rev INTEGER,
        changed TEXT, session TEXT)""",
]


def meta(db):
    return db.execute("SELECT * FROM meta").fetchone()


@contextmanager
def connect(root, create=False, write=False, timeout=5):
    folder = location(root)
    file = folder / "memory.sqlite3"
    if create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(create or file.is_file(), "此目录没有记忆。请核对工作目录或指定 --root，确认后运行 init")
    db = sqlite3.connect(file.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                         uri=True, timeout=timeout, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE" if write or create else "BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not version and create:
            for sql in SCHEMA:
                db.execute(sql)
            db.execute("INSERT INTO meta VALUES (?,0,'',?)", (identity(root), DEFAULT_BUDGET))
            db.execute("PRAGMA user_version=1")
        else:
            require(version == 1, "存储版本不兼容，请检查备份")
        require(meta(db)["identity"] == identity(root), "项目目录身份已改变，拒绝合并。请核对原目录与存储")
        yield db
        db.commit()
    finally:
        db.close()


def expect(db, base):
    current = meta(db)["rev"]
    if type(base) is not int or base != current:
        rows = db.execute("SELECT scope,id FROM items WHERE rev>? ORDER BY rev DESC LIMIT 6",
                          (base if type(base) is int and 0 <= base < current else 0,))
        changes = " ".join(f"{r[0]}/{r[1]}" for r in rows)
        raise KeeperError(f"版本冲突，当前 rev={current}，变更 {changes or '配置、切换、压缩或删除'}。请先恢复核对")
    return current + 1


def tracked(root, name):
    win = PureWindowsPath(name)
    require(name and name.isprintable() and not win.drive and not win.root and ".." not in win.parts
            and ":" not in name and redact(name) == name and "[已脱敏]" not in name,
            "文件须为项目内相对路径，不能含凭据")
    require(not any(p.lower() in {".git", ".ssh", ".context-keeper", ".aws", ".gnupg"}
                    or p.lower().startswith(".env") for p in win.parts)
            and not re.search(r"(?i)(\.pem|\.key|\.pfx|\.p12|id_rsa|credentials|auth\.json)$", name),
            "请勿跟踪凭据、密钥或内部文件")
    path = root.joinpath(*win.parts).resolve()
    require(path.is_relative_to(root) and not path.is_relative_to(home()), "文件超出项目范围或指向记忆目录")
    if not path.exists():
        return "missing"
    require(path.is_file(), "跟踪对象必须是普通文件")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def changes(root, item):
    diff = []
    for name, old in item.get("hashes", {}).items():
        try:
            cur = tracked(root, name)
        except (OSError, RuntimeError, KeeperError):
            cur = "unreadable"
        if cur != old or cur in ("unreadable", "missing"):
            diff.append(f"{name} ({old[:10]} → {cur[:10]})")
    return diff


def normalize(raw):
    require(isinstance(raw, dict) and raw and raw.keys() <= FIELDS, "条目字段无效，参考 capture 模板")
    out = {}
    for key, value in raw.items():
        if key in ("id", "kind", "source", "check", "state"):
            out[key] = ident(value)
        elif key == "resolved":
            require(type(value) is bool, "resolved 须为布尔值")
            out[key] = value
        elif key in ("files", "depends"):
            require(isinstance(value, list) and all(isinstance(v, str) and v for v in value),
                    "files 和 depends 须为字符串数组")
            out[key] = list(dict.fromkeys(value if key == "files" else map(ident, value)))
        else:
            require(isinstance(value, str), "文字字段须为字符串")
            out[key] = redact(value.strip())
    require({"id", "kind", "source"} <= out.keys() and out["source"] in SOURCES,
            "每项需要 id、kind 和 source (user/agent/verified/pending)")
    return out


def prepare(root, old, patch):
    kind = patch["kind"]
    item = old | patch
    require(item.get("text"), "缺少 text")
    require(not old or old["kind"] == kind, "不能改变记录种类，请使用独立 ID")
    revised = any(old.get(key) != item.get(key) for key in ("text", "accept"))
    if old and revised:
        require(patch.get("reason"), "修订正文或验收条件需要提供替代原因 reason")
        item.pop("origin", None)
    elif old and kind in {"requirement", "goal", "work"}:
        # A later test run changes the status source, not the origin of the requirement.
        origin = old.get("origin", old["source"])
        if origin != item["source"]:
            item["origin"] = origin
        else:
            item.pop("origin", None)
    if kind == "goal":
        require(item["id"] == "goal" and item.get("accept"), "目标需 id=goal 和验收条件 accept")
    if kind == "checkpoint":
        require(item["id"] == "now" and item.get("next") and item.get("verify"),
                "检查点需 id=now、next 和 verify")
    if kind in ("decision", "rejected"):
        require(item.get("reason"), "决策与排除方案须说明原因")
    if kind in GLOBAL:
        require(item["source"] == "user" and "files" not in item, "全局仅允许用户明确的通用记录，不跟踪文件")
    if "files" in patch:
        item["hashes"] = {name: tracked(root, name) for name in patch["files"]}
    if kind in ("requirement", "work"):
        item.setdefault("state", "todo")
        item.setdefault("check", "pending")
    require(item.get("state", "todo") in STATES and item.get("check", "pending") in CHECKS,
            "state 取 todo/doing/done，check 取 pending/passed/failed")
    if "resolved" in item:
        require(kind in ("question", "blocker"), "仅问题或阻塞可标记 resolved")
    changed = any(item.get(k) != old.get(k) for k in ("hashes", "text", "accept", "state", "depends"))
    if changed or patch.keys() & {"check", "command", "result"} or patch.get("error"):
        for key in ("command", "result", "proof", "error"):
            if key not in patch:
                item.pop(key, None)
        if "check" in item:
            item["check"] = patch.get("check", "pending")
    if item.get("check") == "passed":
        usable = all(item.get(key, "").replace("[已脱敏]", "").strip() for key in ("command", "result"))
        if not usable or item.get("error") or changes(root, item):
            item["check"] = "pending"
        else:
            require(item.get("state", "done") == "done", "未完成实现不能标为通过")
    if kind == "milestone":
        require(item.get("state") == "done" and item.get("check") == "passed", "里程碑须已完成且有通过证据")
    return item


def capture(db, root, payload):
    require(isinstance(payload, dict) and payload.keys() <= {"task", "items", "base"}
            and isinstance(payload.get("items"), list) and payload["items"], "需要 base、task 和非空 items 数组")
    version = expect(db, payload.get("base"))
    task = ident(payload.get("task")) if root else ""
    require(root or "task" not in payload, "全局条目不接受 task")
    seen, pending = set(), []
    count = 0
    for raw in payload["items"]:
        patch = normalize(raw)
        key, kind = patch["id"], patch["kind"]
        require(kind in (TASK | PROJECT if root else GLOBAL), "此作用域不支持该 kind")
        scope = task if kind in TASK else ""
        require((scope, key) not in seen, "批次内重复 ID")
        seen.add((scope, key))
        row = db.execute("SELECT * FROM items WHERE scope=? AND id=?", (scope, key)).fetchone()
        old = json.loads(row["data"]) if row else {}
        item = prepare(root, old, patch)
        if item.get("check") == "pending":
            pending.append(key)
        if old == item:
            continue
        if row:
            db.execute("INSERT INTO history VALUES (?,?,?,?,?,?,?)",
                       (scope, key, row["data"], row["rev"], row["stamp"], version,
                        patch.get("reason") or "进度或证据更新"))
        db.execute("INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?,0)",
                   (scope, key, kind, dump(item), version, now()))
        count += 1
    if root:
        require(db.execute("SELECT 1 FROM items WHERE scope=? AND kind='goal'", (task,)).fetchone(),
                "新任务须先提供 goal")
    if count:
        db.execute("UPDATE meta SET rev=?,active=CASE WHEN active='' THEN ? ELSE active END",
                   (version, task))
    return {"updated": count, "pending": pending, "rev": meta(db)["rev"]}
