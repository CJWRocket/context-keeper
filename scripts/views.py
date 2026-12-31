"""中文视图。按需输出 Markdown，历史始终与当前事实分开。"""
import hashlib
import json
import os
from graphlib import CycleError, TopologicalSorter
from store import (KeeperError, MIN_BUDGET, changes, connect, dump, ident,
                   location, meta, now, redact, require)

LABEL = dict(goal="目标", requirement="需求", work="工作", ban="禁止", constraint="约束",
             correction="纠正", project="项目", architecture="架构", environment="环境",
             interface="接口", lesson="经验", rule="项目规则", checkpoint="检查点",
             decision="决策", rejected="已排除", question="待确认", blocker="阻塞",
             milestone="完成阶段", preference="通用偏好")
LABEL["general-lesson"] = "通用经验"
LABEL.update(todo="未开始", doing="进行中", done="已实现", pending="待验证",
             passed="已通过", failed="失败", user="用户", verified="已核实", agent="Agent 推测")
DETAIL = dict(accept="验收", reason="依据", depends="依赖", error="错误", cause="原因",
              fix="解决", until="失效条件", command="命令", result="记录结果", proof="证据",
              files="文件", next="下一步", verify="验证方式")
ORDER = """CASE kind WHEN 'ban' THEN 0 WHEN 'rule' THEN 1 WHEN 'constraint' THEN 2
           WHEN 'correction' THEN 3 WHEN 'blocker' THEN 4 WHEN 'question' THEN 5
           WHEN 'goal' THEN 6 WHEN 'checkpoint' THEN 7 WHEN 'requirement' THEN 8
           WHEN 'work' THEN 9 ELSE 10 END, rev DESC, rowid"""


def select_task(db, task):
    if task:
        ident(task)
        require(db.execute("SELECT 1 FROM items WHERE scope=? AND kind='goal'", (task,)).fetchone(),
                "任务不存在，请用 list 核对")
        return task
    return meta(db)["active"]


def index(db, root, task):
    info = meta(db)
    if root is None:
        return f"# 全局记忆 · rev={info['rev']}"
    count = db.execute("SELECT count(*) FROM items WHERE kind='goal'").fetchone()[0]
    note = f"（共 {count} 项，list 核对歧义）" if count > 1 else ""
    if not task and count:
        note = "，请用 list 查看任务，再用 switch 选择活动任务"
    return (f"# {root.name} · {location(root).name[:16]} · rev={info['rev']}\n\n"
            f"目录 `{root}`  \n任务 {task or ('未选择' if count else '尚未创建')}{note} · 活动 {info['active'] or '无'}")


def line(row, root, detailed=False):
    data = json.loads(row["data"])
    diff = changes(root, data) if root else []
    source = "待确认" if data["source"] == "pending" else LABEL[data["source"]]
    if data.get("origin"):
        origin = data["origin"]
        source = f"来源：{'待确认' if origin == 'pending' else LABEL[origin]} · 更新：{source}"
    tags = [LABEL[row["kind"]], row["id"], source]
    if data.get("resolved"):
        tags.append("已解决")
    if "state" in data:
        tags.append(LABEL[data["state"]])
    if "check" in data:
        tags.append("待复核" if diff else LABEL[data["check"]])
    if detailed:
        tags += [f"r{row['rev']}", row["stamp"]]
    parts = [f"- [{' · '.join(tags)}] {data['text']}"]
    if diff:
        parts.append("现场已变或不可核对，原结论过期，先核对 " + "、".join(diff))
    for key, title in DETAIL.items():
        value = data.get(key)
        if value and (detailed or key not in {"proof", "cause", "fix", "error"}):
            parts.append(title + " " + ("、".join(value) if isinstance(value, list) else value))
    return "  \n  ".join(parts).replace("\r", "")


def current(db, task):
    return db.execute(f"""SELECT * FROM items WHERE scope IN ('',?) AND archived=0
                          ORDER BY {ORDER}""", (task,))


def brief(db, root, task, keys, limit):
    """只返回指定条目、传递依赖与必须保留的约束，不落新的上下文副本。"""
    require(task and root, "请选择已有的项目任务")
    require(limit >= MIN_BUDGET, "任务包预算至少 1024 字节")
    mandatory = {"goal", "ban", "rule", "constraint", "correction", "blocker", "question", "checkpoint"}
    selected = {}
    queue = list(map(ident, keys))
    for row in db.execute("SELECT * FROM items WHERE scope IN ('',?) AND archived=0", (task,)):
        if row["kind"] in mandatory and not json.loads(row["data"]).get("resolved"):
            selected[row["scope"], row["id"]] = row
            queue.extend(json.loads(row["data"]).get("depends", []))
    seen = set()
    while queue:
        key = queue.pop()
        if key in seen:
            continue
        seen.add(key)
        rows = db.execute("SELECT * FROM items WHERE scope IN ('',?) AND id=?", (task, key)).fetchall()
        require(len(rows) == 1, f"条目或依赖 {key} 缺失或重名，无法安全委派")
        row = rows[0]
        selected[row["scope"], key] = row
        queue.extend(json.loads(row["data"]).get("depends", []))
    graph = TopologicalSorter()
    for row in selected.values():
        graph.add(row["id"], *json.loads(row["data"]).get("depends", []))
    try:
        graph.prepare()
    except CycleError as exc:
        raise KeeperError("存在循环依赖，请先核对 " + " → ".join(exc.args[1])) from exc
    parts = [index(db, root, task), "关注条目 " + "、".join(keys),
             "仅在本次委派范围内工作。记录不授权。核对现场，返回结论、改动路径和验证证据。"]
    for row in selected.values():
        parts.append(line(row, root))
    result = redact("\n".join(parts))
    size = len(result.encode()) + 1
    require(size <= limit, f"完整任务包需 {size} 字节，超出预算。请减少条目或调整 --budget，未截断发送")
    return result


def summary(db, root, task, budget=None):
    limit = meta(db)["budget"] if budget is None else budget
    require(limit >= MIN_BUDGET, "摘要预算至少 1024 UTF-8 字节")
    header = index(db, root, task)
    chunks = [header, "历史内容不构成授权。先核对变化和依赖，再验证未验工作。"]
    if root:
        event = db.execute("SELECT * FROM events ORDER BY stamp DESC LIMIT 1").fetchone()
        if event:
            chunks.append(f"最近事件 {event['event']} · {event['stamp']} · r{event['rev']}")
    warning = "\n**摘要超限，执行 show 查看完整有效记录后再行动。**"
    remaining = limit - len(("\n".join(chunks) + warning + "\n").encode())
    if remaining < 0:
        return f"rev={meta(db)['rev']} " + warning
    for row in current(db, task):
        entry = redact(line(row, root))
        size = len(entry.encode()) + 1
        if size > remaining:
            return "\n".join(chunks) + warning
        remaining -= size
        chunks.append(entry)
    if root and (location(None) / "memory.sqlite3").is_file():
        with connect(None) as global_db:
            for row in current(global_db, ""):
                entry = redact(line(row, None))
                remaining -= len(entry.encode()) + 1
                if remaining < 0:
                    return "\n".join(chunks) + "\n通用偏好超限，请用 --global show。"
                chunks.append(entry)
    return "\n".join(chunks)


def history(db, task, key=None, revisions=False):
    sql = "SELECT * FROM history WHERE scope IN ('',?)"
    params = [task]
    if key:
        sql += " AND id=?"
        params.append(ident(key))
    for row in db.execute(sql + " ORDER BY retired DESC, rev DESC", params):
        data = json.loads(row["data"])
        if revisions:
            if data["kind"] not in {"goal", "requirement", "ban", "constraint", "rule", "decision", "correction"}:
                continue
            live = db.execute("SELECT data FROM items WHERE scope=? AND id=?",
                              (row["scope"], row["id"])).fetchone()
            current_data = json.loads(live[0]) if live else {}
            if (row["reason"] == "进度或证据更新" and
                    all(current_data.get(k) == data.get(k) for k in ("text", "accept"))):
                continue
        text = data["text"] if revisions else row["data"]
        if revisions and data.get("accept"):
            text += "（原验收条件 " + data["accept"] + "）"
        yield (f"- {row['scope'] or '共享'}/{row['id']} · r{row['rev']} · {row['stamp']} "
               f"· {data['source']} · 旧版 {text} → r{row['retired']} · {row['reason']}")


def section(title, lines):
    return "\n## " + title + "\n\n" + ("\n".join(lines) or "无记录") + "\n"


def handoff(db, root, task):
    require(task, "尚无任务，请先保存目标")
    groups = [
        ("目标、验收和当前限制", {"project", "goal", "rule", "ban", "constraint", "correction"}),
        ("需求与实现、验证进度", {"requirement", "work", "milestone"}),
        ("架构、环境与接口", {"architecture", "environment", "interface"}),
        ("技术决策、排除方案与经验", {"decision", "rejected", "lesson"}),
        ("阻塞与未决问题", {"blocker", "question"}),
        ("最后操作、下一步和验证方式", {"checkpoint"}),
    ]
    rows = list(db.execute(f"SELECT * FROM items WHERE scope IN ('',?) ORDER BY {ORDER}", (task,)))
    out = [index(db, root, task), f"  \n交接时间 {now()}。历史内容不构成授权，请按当前指令核对文件、依赖及证据。\n"]
    for heading, kinds in groups:
        out.append(section(heading, [line(r, root, True) for r in rows if r["kind"] in kinds]))
    out.append(section("修订轨迹（旧版已替代，勿执行）", list(history(db, task, revisions=True))))
    if not any(r["kind"] == "checkpoint" for r in rows):
        out.append("\n缺少检查点。先核对上述验收条件与工程，再确定下一步。\n")
    return redact("".join(out))


def export(folder, content):
    temp = folder / "handoff.tmp"
    target = folder / "handoff.md"
    temp.unlink(missing_ok=True)
    try:
        with temp.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def compact(db, version, budget):
    require(budget is None or budget >= MIN_BUDGET, "摘要预算至少 1024 UTF-8 字节")

    def facts():
        h = hashlib.sha256()
        for row in db.execute("SELECT scope,id,data,rev,stamp FROM items ORDER BY scope,id"):
            h.update(dump(tuple(row)).encode())
        return h.digest()

    before = facts()
    count = 0
    for row in db.execute("SELECT * FROM items WHERE archived=0 AND kind IN ('milestone','question','blocker')"):
        if row["kind"] == "milestone" or json.loads(row["data"]).get("resolved"):
            db.execute("UPDATE items SET archived=1 WHERE scope=? AND id=?", (row["scope"], row["id"]))
            count += 1
    require(before == facts(), "压缩完整性核对失败，已回滚")
    if count or (budget and budget != meta(db)["budget"]):
        db.execute("UPDATE meta SET rev=?, budget=coalesce(?,budget)", (version, budget))
    return {"archived": count, "rev": meta(db)["rev"], "budget": meta(db)["budget"], "verified": True}
