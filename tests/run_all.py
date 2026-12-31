"""Full Windows acceptance run. No user profile writes or external model requests."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PS = r"""
$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$project = (Get-Location).Path
$dest = Join-Path $project '.agents\skills\context-keeper'
New-Item -ItemType Directory -Path $dest -Force | Out-Null
foreach ($item in 'SKILL.md','README.md','LICENSE','agents','assets','references','scripts','tests') {
    Copy-Item -LiteralPath (Join-Path $env:CK_TEST_SRC $item) -Destination $dest -Recurse
}
$ck = Join-Path $dest 'scripts\ck.py'
function Invoke-KeeperTest {
    $out = & $env:CK_TEST_PY -I $ck @args
    if ($LASTEXITCODE) { throw "Command failed $args" }
    return ($out -join [Environment]::NewLine)
}
Invoke-KeeperTest init | Out-Null
@'
{"base":0,"task":"report","items":[
  {"kind":"goal","id":"goal","source":"user","text":"离线输出报告","accept":"断网测试通过"},
  {"kind":"ban","id":"local","source":"user","text":"禁止联网"},
  {"kind":"work","id":"render","source":"user","text":"实现本地渲染"},
  {"kind":"checkpoint","id":"now","source":"verified","text":"完成需求记录","next":"检查渲染入口","verify":"py -3 -m unittest discover"}
]}
'@ | & $env:CK_TEST_PY -I $ck capture
if ($LASTEXITCODE) {throw 'PowerShell capture failed'}
if ((Invoke-KeeperTest --task report restore) -notmatch '检查渲染入口') {throw 'Missing checkpoint'}
Invoke-KeeperTest compact --base 1 --budget 4096 | Out-Null
if ((Invoke-KeeperTest brief render --base 2) -notmatch '禁止联网') {throw 'Missing restriction'}
$report = Invoke-KeeperTest handoff
if ((Get-Content $report -Raw -Encoding utf8) -notmatch '离线输出报告') {throw 'Wrong handoff'}
$hooks = Invoke-KeeperTest hooks-config | ConvertFrom-Json
if (-not $hooks.hooks.PreCompact) {throw 'Missing hook'}
# Simulate uninstall by moving only the temporary install out of the skill search path.
$outside = Join-Path $project 'inactive'
Move-Item -LiteralPath $dest -Destination $outside
if (Test-Path -LiteralPath $dest) {throw 'Uninstall failed'}
Move-Item -LiteralPath $outside -Destination $dest
if ((Invoke-KeeperTest restore) -notmatch '禁止联网') {throw 'Lost memory after reinstall'}
Invoke-KeeperTest forget render --base 2 | Out-Null
if ((Test-Path $report) -or (Invoke-KeeperTest restore) -match '实现本地渲染') {throw 'Forget failed'}
Invoke-KeeperTest validate
"""


def main():
    if not __debug__:
        raise SystemExit("Run without -O so that test assertions are enabled")
    for exe in ("git", "pwsh", "codex"):
        if not shutil.which(exe):
            raise SystemExit("Missing executable: " + exe)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder).resolve()
        project = work / "中文 project"
        project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=project, check=True)
        script = work / "acceptance.ps1"
        script.write_text(PS, encoding="utf-8")
        subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(script)],
                       cwd=project, check=True, timeout=45,
                       env=dict(env, CK_HOME=str(work / "state"), CK_TEST_SRC=str(ROOT), CK_TEST_PY=sys.executable))
    for step in (["-m", "unittest", "discover", "-s", "tests", "-v"],
                 ["tests/demo.py"], ["tests/probe_host.py"],
                 ["tests/host_lifecycle.py"], ["tests/probe_forks.py"]):
        print("Running", *step, flush=True)
        subprocess.run([sys.executable, "-B", *step], cwd=ROOT, env=env, check=True, timeout=180)
    print("Acceptance run completed")


if __name__ == "__main__":
    main()
