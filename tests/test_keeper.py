import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
SCRIPT = BASE / "scripts/ck.py"
ASSETS = BASE / "assets"


def entry(key, kind, text, **fields):
    return dict(id=key, kind=kind, text=text, source="user", **fields)


def batch(rev, *items, task="export"):
    return dict(base=rev, items=list(items), task=task)


def stage(key):
    return entry(key, "milestone", f"阶段{key}：完成分页渲染及中文编码检查。保留参数 size=128，缓冲区 4096。",
                 state="done", check="passed", command="py -3 -m unittest test_pages",
                 result="8 tests OK", proof="tests/test_pages.py")


class Keeper(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.temp = Path(tmp.name).resolve()
        self.home = self.temp / "home"
        self.env = dict(os.environ, CK_HOME=str(self.home))
        self.work = self.temp / "模拟工程"
        shutil.copytree(ASSETS / "demo", self.work)
        self.cmd("init")

    def invoke(self, *args, data=None, cwd=None):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
                              cwd=cwd or self.work, env=self.env, capture_output=True,
                              input=json.dumps(data, ensure_ascii=False).encode() if data is not None else b"",
                              timeout=15)

    def cmd(self, *args, fail=False, **kwargs):
        p = self.invoke(*args, **kwargs)
        err = p.stderr.decode("utf-8")
        if fail:
            self.assertNotEqual(p.returncode, 0)
            self.assertNotIn("Traceback", err)
            return err
        self.assertEqual(p.returncode, 0, err)
        return p.stdout.decode("utf-8").strip()

    def start(self):
        self.cmd("capture", ASSETS / "start.json")
        self.cmd("capture", ASSETS / "revise.json")

    def test_resume_revise_handoff(self):
        self.start()
        self.assertIn("rev=2", self.cmd("init"))
        result = self.cmd("restore")
        for key in ["A · 导出 CSV", "D · 导出 JSON", "C · 空选择", "已通过", "待验证", "未开始",
                    "禁止上传", "先运行 JSON", "ensure_ascii=False"]:
            self.assertIn(key, result)
        self.assertNotIn("XML", result)
        self.assertIn("XML", self.cmd("history", "--id", "formatB"))
        handoff = Path(self.cmd("handoff")).read_text(encoding="utf-8")
        for key in ["旧版 B", "test_csv", "py -3 -m unittest test_json", "json_writer.py",
                    "远端转换服务", "禁止上传", "r2", "D ·", "C ·"]:
            self.assertIn(key, handoff)
        self.assertNotIn("formatA", self.cmd("audit"))
        self.assertIn("formatB", self.cmd("audit"))

    def test_evidence_and_staleness(self):
        self.start()
        path = self.work / "exporter.py"
        path.write_text("external", encoding="utf-8")
        result = self.cmd("restore")
        self.assertIn("exporter.py (", result)
        self.assertIn("待复核", result)
        self.assertNotIn("已通过", result)
        self.assertIn("过期", Path(self.cmd("handoff")).read_text(encoding="utf-8"))
        path.unlink()
        self.assertIn("missing", self.cmd("restore"))
        self.cmd("capture", data=batch(2, entry("formatB", "requirement", "D · 导出 JSON，保留中文", check="passed")))
        self.assertIn("待验证", self.cmd("show", "--id", "formatB"))
        self.cmd("capture", data=batch(2, entry("formatA", "requirement", "新版 CSV", reason="用户澄清")))
        self.assertNotIn("test_csv", self.cmd("show", "--id", "formatA"))

    def test_verify_then_revise_acceptance(self):
        self.start()
        test = subprocess.run([sys.executable, "-B", "-m", "unittest", "test_json"],
                              cwd=self.work, env=self.env, capture_output=True, check=True)
        verified = dict(id="formatB", kind="requirement", source="verified", check="passed",
                        command="py -3 -m unittest test_json", result=test.stderr.decode().strip(),
                        proof="test_json.py", files=["json_writer.py", "test_json.py"])
        self.cmd("capture", data=batch(2, verified))
        current = self.cmd("show", "--id", "formatB")
        self.assertIn("来源：用户", current)
        self.assertIn("更新：已核实", current)
        self.assertIn("已通过", current)
        self.cmd("capture", data=batch(3, dict(id="goal", kind="goal", source="user",
                                                accept="中文文件名必须保留", reason="用户补充验收条件")))
        document = Path(self.cmd("handoff")).read_text(encoding="utf-8")
        self.assertIn("中文文件名必须保留", document)
        self.assertIn("每个选中的报表", document)
        self.assertIn("用户补充验收条件", document)

    def test_blocked_brief(self):
        self.start()
        self.cmd("capture", data=batch(2, entry("unsure", "question", "编码范围待确认"),
                                       entry("prior", "question", "已解决问题", resolved=True),
                                       entry("part1", "work", "导出明细", depends=["part2"]),
                                       entry("part2", "work", "读取明细", depends=["part1"])))
        packet = self.cmd("brief", "formatB", "--base", 3)
        self.assertIn("编码范围待确认", packet)
        self.assertNotIn("已解决问题", packet)
        self.assertIn("循环", self.cmd("brief", "part1", "--base", 3, fail=True))

    def test_redacted_evidence_and_error(self):
        self.start()
        item = dict(id="formatB", kind="requirement", source="verified", check="passed",
                    command="py -3 -m unittest test_json", result="token=TEST_VALUE")
        result = json.loads(self.cmd("capture", data=batch(2, item)))
        self.assertIn("formatB", result["pending"])
        item["result"] = "OK"
        self.cmd("capture", data=batch(result["rev"], item))
        self.cmd("capture", data=batch(result["rev"] + 1, dict(id="formatB", kind="requirement",
                                                               source="verified", error="运行异常")))
        current = self.cmd("show", "--id", "formatB")
        self.assertIn("运行异常", current)
        self.assertNotIn("已通过", current)

    def test_handoff_write_failure(self):
        self.start()
        file = Path(self.cmd("handoff"))
        previous = file.read_bytes()
        self.cmd("capture", data=batch(2, entry("open", "question", "等待复查")))
        file.with_suffix(".tmp").mkdir()
        self.cmd("handoff", fail=True)
        self.assertEqual(file.read_bytes(), previous)
        self.assertIn("等待复查", self.cmd("restore"))
        self.assertIn("ok", self.cmd("validate"))

    def test_parallel_cas_and_duplicate(self):
        self.start()
        def write(i):
            return self.invoke("capture", data=batch(2, entry("r", "ban", str(i))))
        with concurrent.futures.ThreadPoolExecutor(2) as workers:
            results = list(workers.map(write, [1, 2]))
        self.assertEqual(sorted(r.returncode for r in results), [0, 1])
        self.assertIn("export/r", b"".join(r.stderr for r in results).decode())
        winner = next(i for i, r in enumerate(results, 1) if r.returncode == 0)
        replay = self.cmd("capture", data=batch(3, entry("r", "ban", str(winner))))
        self.assertEqual(json.loads(replay)["updated"], 0)
        self.assertIn("rev=3", self.cmd("restore"))

    def test_crash_and_transaction_rollback(self):
        self.start()
        before = self.cmd("restore")
        self.cmd("capture", data=batch(2, entry("good", "ban", "不可出现"),
                                      entry("formatB", "requirement", "冲突无理由")), fail=True)
        code = """import os,sys
sys.path.insert(0,sys.argv[1])
from store import *
with connect(Path.cwd(),write=True) as db:
    db.execute("PRAGMA cache_size=2")
    db.execute("UPDATE meta SET rev=1234")
    db.execute("UPDATE items SET data=zeroblob(200000)")
    os._exit(47)
"""
        p = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPT.parent)], cwd=self.work, env=self.env)
        self.assertEqual(p.returncode, 47)
        self.assertIn("ok", self.cmd("validate"))
        self.assertEqual(before, self.cmd("restore"))

    def test_isolation_git_tasks_and_global(self):
        self.start()
        other = self.temp / "other" / self.work.name
        other.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=other, check=True)
        sub = other / "sub"
        sub.mkdir()
        self.cmd("init", cwd=other)
        self.assertNotIn("报表", self.cmd("restore", cwd=sub))
        self.cmd("capture", data=batch(0, entry("goal", "goal", "独立项目", accept="成功")), cwd=sub)
        self.assertIn("独立项目", self.cmd("restore", cwd=other))
        self.cmd("--root", sub, "init")
        self.assertIn("--root", self.cmd("restore", cwd=sub, fail=True))
        self.assertNotIn("独立项目", self.cmd("--root", sub, "restore"))
        self.cmd("--global", "init")
        self.cmd("--global", "capture", data={"base": 0, "items": [entry("lang", "preference", "通用中文")]})
        self.assertIn("通用中文", self.cmd("restore", cwd=other))
        self.cmd("capture", data=batch(2, entry("goal", "goal", "第二任务", accept="可用"), task="web"))
        self.assertNotIn("第二任务", self.cmd("restore"))
        self.cmd("switch", "web", "--base", 3)
        result = self.cmd("restore")
        self.assertIn("第二任务", result)
        self.assertIn("通用中文", result)
        self.assertNotIn("禁止上传", result)
        self.assertNotIn("通用中文", Path(self.cmd("handoff")).read_text(encoding="utf-8"))
        self.assertNotIn("独立项目", result)
        self.assertIn("禁止上传", self.cmd("--task", "export", "restore"))

    def test_drives(self):
        if self.work.drive == BASE.drive:
            self.skipTest("需要两个可写盘符")
        with tempfile.TemporaryDirectory(dir=BASE / "tests") as temp:
            other = Path(temp) / self.work.name
            other.mkdir()
            self.start()
            self.cmd("--root", other, "init")
            self.assertNotIn("禁止上传", self.cmd("--root", other, "restore"))

    def test_empty_marker(self):
        (self.temp / ".git").mkdir()
        self.assertIn(str(self.work), self.cmd("restore"))

    def test_directory_identity(self):
        self.start()
        moved = self.temp / "new-name"
        self.work.rename(moved)
        self.cmd("restore", cwd=moved, fail=True)
        self.work.mkdir()
        for action in ("init", "restore"):
            self.assertIn("目录身份", self.cmd(action, fail=True))
        self.cmd("init", cwd=moved)
        self.assertNotIn("报表", self.cmd("restore", cwd=moved))

    def test_linked_worktree(self):
        self.start()
        linked = self.temp / "linked"
        def git(*args):
            subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                            "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={self.temp / 'no-hooks'}",
                            *args], cwd=self.work, check=True, capture_output=True)
        git("init", "-q")
        git("commit", "--allow-empty", "-m", "test")
        git("worktree", "add", "--detach", str(linked))
        child = linked / "src"
        child.mkdir()
        self.cmd("init", cwd=child)
        self.assertNotIn("报表", self.cmd("restore", cwd=linked))
        self.assertIn("报表", self.cmd("restore"))

    def test_forget_task_order_and_scope(self):
        self.start()
        self.cmd("capture", data=batch(2, entry("goal", "goal", "临时任务", accept="测试"),
                                        entry("part", "work", "仅供测试"), task="temp"))
        self.cmd("switch", "temp", "--base", 3)
        self.cmd("forget", "goal", "--base", 4, fail=True)
        self.assertIn("仅供测试", self.cmd("restore"))
        self.cmd("forget", "part", "goal", "--base", 4)
        self.assertNotIn("临时任务", self.cmd("list"))
        self.assertIn("switch", self.cmd("restore"))
        self.cmd("forget", "layout", "--base", 5, fail=True)
        self.assertIn("exporter.py", self.cmd("--task", "export", "show", "--id", "layout"))

    def test_shared_dependencies(self):
        self.start()
        self.cmd("capture", data=batch(2, entry("goal", "goal", "集成测试", accept="离线运行"),
                                        entry("run", "work", "执行测试", depends=["runtime"]), task="qa"))
        self.assertIn("qa/run", self.cmd("forget", "--shared", "runtime", "--base", 3, fail=True))
        self.assertIn("Python 3.12", self.cmd("--task", "qa", "brief", "run", "--base", 3))
        self.cmd("capture", data=batch(3, dict(kind="work", id="run", depends=[], source="user"), task="qa"))
        self.cmd("forget", "--shared", "runtime", "--base", 4)
        self.assertNotIn("Python 3.12", self.cmd("restore"))

    def test_credentials_in_chinese(self):
        self.start()
        marker = "CK_FAKE_CREDENTIAL_10001"
        note = "\n".join(prefix + marker for prefix in
                         ["登录密码为", "服务密钥：", "访问令牌是", "测试API Key=", "新口令: ",
                          "认证Header Authorization: Bearer ", "此处使用sk-"])
        self.cmd("capture", data=batch(2, entry("secret_case", "work", note)))
        self.cmd("capture", data=batch(3, entry("secret_case", "work", "已修订", reason=note)))
        self.cmd("handoff")
        self.assertNotIn(marker, self.cmd("history"))
        for path in self.home.rglob("*"):
            if path.is_file():
                self.assertNotIn(marker.encode(), path.read_bytes(), path)

    def test_redaction_and_forget(self):
        self.start()
        sentinel = "SYNTHETIC_SECRET_000005"
        terms = ["password=", "Authorization: Bearer ", "API_KEY: ", "cookie: sid=", "token=",
                 "密码：", "sk-", "https://demo:"]
        note = "\n".join(prefix + sentinel + "@domain.test" for prefix in terms)
        self.cmd("capture", data=batch(2, entry("zz", "lesson", note),
                                        entry("gone", "question", "唯一旧信息")))
        self.cmd("capture", data=batch(3, entry("gone", "question", "唯一新信息", resolved=True, reason="已纠正")))
        self.cmd("compact", "--base", 4)
        self.assertIn("唯一新信息", self.cmd("archive"))
        file = Path(self.cmd("handoff"))
        for path in self.home.rglob("*"):
            if path.is_file():
                self.assertNotIn(sentinel.encode(), path.read_bytes(), path)
        self.cmd("forget", "gone", "--base", 5)
        self.assertFalse(file.exists())
        self.cmd("compact", "--base", 6)
        for cmd in ["archive", "history", "restore", "show"]:
            self.assertNotIn("唯一", self.cmd(cmd))
        self.assertNotIn("唯一", Path(self.cmd("handoff")).read_text(encoding="utf-8"))
        for path in self.home.rglob("*"):
            if path.is_file():
                self.assertNotIn("唯一".encode(), path.read_bytes())

    def test_hooks(self):
        self.start()
        (self.work / "exporter.py").write_bytes(b"modified")
        config = json.loads(self.cmd("hooks-config"))
        for name in config["hooks"]:
            response = self.cmd("hook", data=dict(cwd=str(self.work), hook_event_name=name,
                                                   session_id="private-id", last_assistant_message="private-text"))
            if name == "SessionStart":
                self.assertIn("additionalContext", response)
        events = self.cmd("events")
        self.assertIn("SessionEnd", events)
        self.assertIn("exporter.py", events)
        self.assertIn("待复核", self.cmd("restore"))
        self.assertNotIn("private", events)
        self.assertEqual(self.cmd("hook", cwd=self.temp, data=dict(cwd=str(self.temp), hook_event_name="Stop")), "{}")
        if os.name == "nt":
            command = config["hooks"]["SessionStart"][0]["hooks"][0]["command"]
            reply = subprocess.run(command, shell=True, cwd=self.work, env=self.env,
                                   input=json.dumps(dict(cwd=str(self.work), hook_event_name="SessionStart")).encode(),
                                   capture_output=True, check=True)
            self.assertIn("additionalContext", reply.stdout.decode())

    def test_brief(self):
        self.start()
        self.cmd("capture", data=batch(2, entry("unrelated", "work", "无关测试信息" * 300)))
        files = list(self.home.rglob("*"))
        brief = self.cmd("brief", "emptyC", "--base", 3)
        for term in ["禁止上传", "目标", "D ·", "C ·", "待验证", "下一步", "test_json.py"]:
            self.assertIn(term, brief)
        for term in ["XML", "无关测试信息", "导出 CSV"]:
            self.assertNotIn(term, brief)
        self.assertEqual(files, list(self.home.rglob("*")))
        self.assertIn("超出预算", self.cmd("brief", "unrelated", "--base", 3, fail=True))
        self.assertIn("版本冲突", self.cmd("brief", "emptyC", "--base", 2, fail=True))
        self.assertIn("缺失", self.cmd("brief", "unknown", "--base", 3, fail=True))

    def test_invalid_input_and_boundaries(self):
        self.start()
        for path in ["../outside", "D:\\test", ".env", ".git/config", "auth.json", "id_rsa"]:
            self.cmd("capture", data=batch(2, entry("unsafe", "work", "异常", files=[path])), fail=True)
        self.assertIn("rev=2", self.cmd("restore"))
        self.cmd("capture", data=batch(2, entry("b", "work", "实现", check="passed", state="done",
                                                command="test", result="OK")))
        self.cmd("capture", data=batch(3, dict(id="b", kind="work", source="verified", result="失败")))
        self.assertIn("待验证", self.cmd("show", "--id", "b"))

    def test_long_compaction(self):
        self.start()
        self.cmd("capture", data=batch(2, entry("bug", "blocker", "锁未释放"),
                                      entry("cor", "correction", "以本地文件为准"),
                                      *(stage(f"s{i}") for i in range(180))))
        before = self.cmd("restore", "--budget", 1000000)
        packet = self.cmd("brief", "formatB", "--base", 3)
        print("brief bytes", len(packet.encode()) + 1)
        self.assertIn("超限", self.cmd("restore", "--budget", 1024))
        self.cmd("compact", "--base", 3, "--budget", 2800)
        self.cmd("compact", "--base", 4)
        after = self.cmd("restore", "--budget", 1000000)
        default = self.cmd("restore")
        facts = ["锁未释放", "以本地文件为准", "禁止上传", "A ·", "D ·", "C ·", "先运行 JSON", "待验证", "未开始"]
        for fact in facts:
            self.assertIn(fact, before)
            self.assertIn(fact, default)
        self.assertNotIn("超限", default)
        self.assertLessEqual(len(default.encode()) + 1, 2800)
        self.assertEqual(self.cmd("archive").count("size=128"), 180)
        self.assertLess(len(after.encode()), len(before.encode()))
        print("UTF-8 bytes (LF, final newline included)", *[len(s.encode()) + 1 for s in (before, after, default)],
              "facts retained", len(facts))


if __name__ == "__main__":
    unittest.main()
