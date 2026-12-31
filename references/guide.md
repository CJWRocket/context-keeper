# Context Keeper 操作指南

按工程维护有效需求、决策、进度、验证证据与下一步。Skill 判断语义，Python 脚本管理版本和核对文件。所有核心操作均可手动运行。默认不读取 Codex 会话文件，也不会自动启用钩子。

[宿主能力与技术选择](research.md) · [录入协议](records.md) · [交接样例](handoff.md) · [验证报告](testing.md)

本项目采用 [MIT 许可证](../LICENSE)。

## 先试用

使用 PowerShell 7 和 Python 3.11 以上版本，只需标准库。自动识别 Git 工程需要 Git。在仓库根目录执行以下命令。演示脚本使用临时记忆库，运行 CSV 测试，写入 A、B、C 和禁令，将 B 修订为 D，输出交接文档。

```powershell
py -3 -V
py -3 tests/demo.py
```

## 从本地副本安装

如果已按[首页](../README.md#start)使用 Git 安装，请直接阅读下方的[初始化](#初始化)部分。

从解压目录或源码目录安装时，将下方项目路径改为目标工程，在仓库根目录运行。工程级适合专用仓库，用户级适合多项目。只选一个安装位置，同名 Skill 可能同时出现。Codex 从当前目录向上扫描到 Git 根的各层 .agents/skills。非 Git 项目在工程根启动或采用用户级安装。

```powershell
$src = (Get-Location).Path
$project = (Resolve-Path 'D:\Work\Report').Path
$parent = Join-Path $project '.agents\skills'
# 用户级安装改用下面这行
# $parent = Join-Path $HOME '.agents\skills'
$dest = Join-Path $parent 'context-keeper'
if (Test-Path -LiteralPath $dest) { throw '目录已存在，请先核对本地修改' }
New-Item -ItemType Directory -Force -Path $parent | Out-Null
New-Item -ItemType Directory -Path $dest | Out-Null
foreach ($item in 'SKILL.md','README.md','LICENSE','agents','assets','references','scripts','tests') {
    Copy-Item -LiteralPath (Join-Path $src $item) -Destination $dest -Recurse
}
Set-Location -LiteralPath $project
```

## 初始化

在目标工程的新会话中显式调用 `$context-keeper 初始化项目记忆`，并提供目标、验收条件和限制。后续可以请求保存进度、生成交接文档或遗忘指定记录。为提高新会话只说“继续”时的命中率，可将 [示例指令](../assets/AGENTS.snippet.md) 合并到工程 AGENTS.md，保留原有规则。若有同层 AGENTS.override.md，检查实际生效文件。

使用命令行时，在目标工程根目录设置下列变量，再执行初始化。若使用项目级安装，请将第一行中的 `$HOME` 改为 `$PWD.Path`。后续示例沿用当前 PowerShell 会话中的变量。

```powershell
$ck = Join-Path $HOME '.agents\skills\context-keeper\scripts\ck.py'
$project = (Get-Location).Path
py -3 -I $ck init
```

## 项目识别与版本管理

init 重复执行保留数据。默认存放于 `$HOME\.context-keeper\projects\<路径摘要>\memory.sqlite3`，全局在同一根下的 global。可把 CK_HOME 设为本地绝对目录，CLI、桌面应用和钩子需看到相同变量，设置后重启相关进程。默认不写业务目录。使用可信、当前用户独占的可写本地目录，数据库未加密。

- 显式 --root 优先。普通启动验证最近的 Git 根（含 worktree），没有仓库则使用当前目录。仓库内独立子项目用 --root 单独初始化并始终明确指定。从非 Git 子目录操作也要指定原根。先核对 list 的目录和编号。
- 解析真实绝对路径，按平台规范化大小写，含盘符的路径经 SHA-256 生成目录键，另核对目录设备与文件编号。移动、改名或复制会得到新键。原位置重建时若目录身份变化会拒绝访问。迁移前在旧位置导出 handoff，在新根 init，核对后按有效项重新 capture 并复验文件。不要直接复制数据库冒充另一个根。已移动时可先恢复目录位置再导出。
- --task 临时覆盖活动任务。多个任务共享项目背景和项目经验。通用偏好放全局。当前指令与项目规则优先于历史偏好。冲突时重新读取差异再合并。
- 仅核对 files 明列的相对路径，使用 SHA-256，不抓源码正文、Git diff 或日志。修改、缺失或不可读时给出路径与新旧指纹提示。未跟踪的依赖、环境变化和业务语义由 Agent 检查。

## 手动工作流

编号为新库示例，按最近一次读取的 rev 调整。按 [字段协议](records.md) 录入。输入前移除凭据，外部 JSON 文件、终端历史和日志由调用方管理。

```powershell
py -3 -I $ck restore
@'
{"base":0,"task":"report","items":[
  {"kind":"goal","id":"goal","source":"user","text":"离线输出报告","accept":"断网测试通过"},
  {"kind":"ban","id":"local","source":"user","text":"禁止联网"},
  {"kind":"work","id":"render","source":"user","text":"实现本地渲染"},
  {"kind":"checkpoint","id":"now","source":"verified","text":"完成需求记录","next":"检查渲染入口","verify":"py -3 -m unittest discover"}
]}
'@ | py -3 -I $ck capture
py -3 -I $ck list
py -3 -I $ck --task report restore
py -3 -I $ck show --id render
py -3 -I $ck history --id render
py -3 -I $ck audit
py -3 -I $ck brief render --base 1
py -3 -I $ck compact --base 1 --budget 4096
py -3 -I $ck archive
py -3 -I $ck handoff
py -3 -I $ck validate
```

restore 输出 Markdown，默认 6000 UTF-8 字节，最低 1024。可单次执行 `restore --budget 8192`。超限先 show 查看全量有效条目，独立查看全局用 `--global show`。compact 校验记录并归档完成里程碑与已解决问题，不删除历史或压缩 Codex 对话。handoff 在项目记忆目录原子替换同名 Markdown，包含所选任务和项目共享记录，排除全局偏好。更新后重新生成。分享前检查路径和商业信息。

## 为子代理生成任务摘要

仅在已获准委派时，用支持 `fork_turns="none"` 的宿主启动独立上下文。传递本次范围、授权边界及以下命令，脚本和项目路径需实际展开。下例沿用手动工作流中的任务和压缩后的版本号，实际使用时以 restore 输出的 rev 为准。

```powershell
py -3 -I $ck --root $project --task report brief render --base 2 --budget 3072
```

brief 包含目标、规则、禁令、纠正、未解阻塞和问题、最近检查点、选中项及传递依赖。可追加其他 ID。默认 3072 字节，超限、依赖缺失或成环、版本变化时会拒绝生成。主代理补充相关通用要求，核对返回的结论、路径与证据后统一保存。完整记录留在本地，可按 ID 查，无需另写任务包。宿主只能继承全历史时，可复用已有子代理或由主代理执行。Skill 无法强制更改宿主写盘方式。详见 [官方修复范围](research.md)。

## 可选的本地钩子

先安装到最终位置，再生成配置。推荐项目级，用户级可将 $dir 改为 $env:CODEX_HOME 或默认 $HOME\.codex。只选一处。用户级钩子应使用用户独占的可信安装路径。

```powershell
$dir = Join-Path $project '.codex'
$target = Join-Path $dir 'hooks.json'
$config = py -3 -I $ck hooks-config
if ($LASTEXITCODE -ne 0) { throw '生成失败' }
if (Test-Path -LiteralPath $target) {
    $config  # 仅显示，合并同一事件的数组，勿覆盖已有配置
} else {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $config | Set-Content -LiteralPath $target -Encoding utf8NoBOM
}
```

检查解释器和脚本路径。重开受信任项目，在 CLI 的 /hooks 或桌面设置 Hooks 审查定义。config.toml 内联钩子也会执行，避免重复注册。只处理已初始化且身份一致的项目。SessionStart 提醒恢复，其他事件记录时间、版本、会话摘要标识和最多 32 处指纹变化，每种保留最后一次。用 events 检查。钩子无法代写需求，不更新验证基线。显式子根、权限、超时或组织策略导致未触发时手动 capture 和 restore。

## 排错、遗忘与卸载

- 找不到项目先核对目录、CK_HOME、任务与运行账户。Git 不可用时显式传 --root。权限不足时使用获准的私有可写目录。
- 写入中断后在原目录执行 validate 和 restore，SQLite 打开时处理回滚日志。遇锁等待其他写入结束，再看 rev。不要删除 journal。磁盘故障或损坏时停止所有写入，保留现场并从完整离线备份恢复到原位置。备份时停止相关进程并复制整个记忆目录。无备份时以交接为依据重建，未验工作仍标待验证。
- 按 [遗忘步骤](records.md) 清除指定 ID。托管交接会被删除。脚本无法撤回已分享文件、旧备份、宿主会话、原生 Memories 或已进入模型的内容，恢复旧备份会带回旧记录。脱敏仅覆盖常见格式。
- 卸载时从 hooks.json 或 config.toml 中移除本 Skill 的处理器和 AGENTS.md 中添加的指令，保留其他配置。仅删除安装的 .agents/skills/context-keeper 并重启。记忆默认保留。若要清除项目，用 init 核对存储路径，停止写入后仅删除对应哈希目录。全局数据独立管理。
