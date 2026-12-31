# 验证报告

2026-12-31，Windows 10.0.26300 x64，PowerShell 7.6.9，Python 3.12.1，SQLite 3.43.1，Git 2.56.1.windows.2。所有业务数据均为合成样例。工作区已有业务工程未接入，用户的 Codex 配置和会话文件未改写。

## 复现

完整验收需要 Git、PowerShell 7、Python 3.11+ 和本机 Codex CLI。在仓库根目录运行以下命令。

```powershell
py -3 -B tests/run_all.py
```

验收程序先在含中文与空格的临时工程进行 PowerShell 安装、中文录入、恢复、压缩、生成任务包、交接、移出技能目录、重新安装、遗忘及完整性检查，然后执行下列各项。宿主测试使用真实 Codex 进程、临时 CODEX_HOME 和回环地址上的模拟模型，不使用个人账号。测试仅对临时目录内与本项目配置逐项匹配的钩子写入信任记录。测试用的插件开关和 Git 传输限制只作用于子进程。

各项也可分别执行。前两项无需 Codex。最后一项为独立的 skill-creator 格式检查，需要本地具备该工具。

```powershell
py -3 -m unittest discover -s tests -v
py -3 tests/demo.py
py -3 tests/probe_host.py
py -3 tests/host_lifecycle.py
py -3 tests/probe_forks.py
$env:PYTHONUTF8 = '1'
py -3 "$HOME/.codex/skills/.system/skill-creator/scripts/quick_validate.py" .
```

## 自动测试

在 Python 3.12.1 x64 和 Python 3.11.9 x86 上分别运行核心套件，各 21 项全部通过，未跳过用例。每次调用命令都启动新进程，CK_HOME 指向临时目录。完整宿主流程使用 Python 3.12.1。

| 测试 | 核对结果 |
| --- | --- |
| resume_revise_handoff | 保留 A、D、C、禁令和验证状态。B 只在历史与交接旧版出现 |
| evidence_and_staleness | 外部改写和删除文件均使已通过记录提示复核，证据不全时保留待验证 |
| parallel_cas_and_duplicate | 两个进程同一版本竞争，只有一个提交，另一方得到版本及条目位置。相同内容重放不增加版本 |
| crash_and_transaction_rollback | 无效批次整体失败。子进程修改数据库页后用 os._exit(47) 强制退出，重开后完整性正常，摘要与中断前一致 |
| isolation_git_tasks_and_global | Git 子目录、显式独立子根、非 Git、任务切换、全局偏好与项目交接相互隔离 |
| drives | C 和 D 盘同名临时工程互相隔离。单盘环境会跳过 |
| empty_marker | 无效空 .git 祖先不会导致误合并 |
| directory_identity | 工程改名后不会自动继承原位置的记忆。在原路径新建不同目录，初始化和恢复均拒绝合并 |
| linked_worktree | 通过真实 Git worktree 的子目录识别工作树根，主工作树与关联工作树的记录相互隔离 |
| forget_task_order_and_scope | 部分删除目标时回滚，整项删除与键顺序无关。未选择任务时不会误删项目共享记录 |
| shared_dependencies | 删除共享记录前检查非活动任务的引用。清除依赖后才可删除 |
| credentials_in_chinese | 中文与凭据字段相连时，正文、修订原因、历史和交接中均未检出合成凭据 |
| redaction_and_forget | 逐文件检查合成敏感标记。修订、归档、删除、再压缩和重导出后没有被删除的标记 |
| hooks | 六种事件模拟 stdin，另在 Windows 执行生成命令。保留现场差异，不采集助手回答，不覆盖基线 |
| brief | 选中项和传递依赖存在，无关条目排除。缺依赖、预算不足、版本冲突均报错，未另建上下文文件 |
| invalid_input_and_boundaries | 拒绝越界及敏感路径，更改结果不会沿用旧的通过状态 |
| long_compaction | 两轮压缩后仍保留关键事实和全部归档阶段，超限有提示 |
| verify_then_revise_acceptance | 实际运行 JSON 测试后写回状态，用户需求与验证来源分开显示。仅修改验收条件时，交接仍保留原条件与修订依据 |
| blocked_brief | 摘要包含未解决问题，已解决问题不再作为必选项。检测到循环依赖时拒绝生成 |
| redacted_evidence_and_error | 结果已完全脱敏或更新中报告新错误时，不沿用通过状态 |
| handoff_write_failure | 模拟临时文件不可写，原 Markdown 仍可读，最新数据库记录没有丢失 |

### 同一样本的输出量

测试从 [初始数据](../assets/start.json) 和 [修订](../assets/revise.json) 加入 180 个通过验证的合成里程碑、1 个阻塞和 1 项纠正。按 UTF-8 Markdown 字节数计，统一 LF，含末尾换行。路径长度会影响结果。没有估算 Token。

| 输出 | 字节 |
| --- | ---: |
| 压缩前有效视图，临时放宽预算 | 42,370 |
| 两次 compact 后有效视图，临时放宽预算 | 1,910 |
| 同库默认 restore，已配置上限 2,800 | 1,910 |
| 压缩前针对 D 生成 brief，上限 3,072 | 1,109 |

恢复检查的 9 项全部保留，包括阻塞、纠正、禁令、A、D、C、下一步、待验证及未开始状态。归档可查回 180 条带参数的记录。上述数据只衡量提供给模型的文本长度。

<a id="fork-test"></a>

## 子代理 JSONL 对照

[对照脚本](../tests/probe_forks.py) 启动两个独立的本地 App Server 环境。两组父线程均先收到 65,536 字节的合成文本，再使用同一任务条目生成 brief。模拟模型请求真实的 `collaboration.spawn_agent`，两组分别选择继承父历史与独立上下文。测试读取新建子线程的输入和专属 JSONL，未读取已有用户会话。

| 模式 | 子线程 JSONL 逻辑长度 | 父文本标记 | 离线禁令与测试路径 |
| --- | ---: | --- | --- |
| `fork_turns=all` | 153,095 字节 | 存在 | 均存在 |
| `fork_turns=none` | 53,539 字节 | 不存在 | 均存在 |

单次完整验收中相差 99,556 字节。另一次独立运行相差 99,551 字节。线程元数据、路径、时间戳与宿主版本会影响结果。该测试没有测量磁盘实际分配量、SQLite、其他日志、模型计费或长期累计节省比例。两组都提供了 brief，差异来自宿主历史继承选项。

## 宿主与独立试用

- skill-creator quick_validate 通过。本机桌面随包 codex-cli 0.180.0-alpha.5.1 的 App Server 在隔离工程通过 skills/list 发现已启用的 context-keeper。hooks/list 识别六个用户级事件，解析错误为 0，状态均为 untrusted，符合未授权的测试设置。
- [生命周期测试](../tests/host_lifecycle.py) 在独立配置中确认六个事件获得信任后，依次执行首次请求、手动压缩、第二轮请求、中断和归档。实际观察到 SessionStart、Stop、PreCompact、PostCompact、再次 SessionStart、Interrupt 和 SessionEnd。模拟模型收到恢复提示。五类现场记录均包含外部文件修改，项目版本仍为 2，恢复提示待复核。另用真实 `codex exec --ephemeral` 验证 SessionStart 上下文传递。
- 在独立的无历史会话中，提供临时工程、项目指令及“继续”测试要求。会话从 rev=2 恢复，实际运行 JSON 中文及往返测试，1 项通过，写回 rev=3。独立复读确认离线禁令仍在，下一步为实现空选择提示。此实验不衡量客户端自动选中技能的概率。
- 独立子代理按 SKILL.md 在临时库完成“离线文本与 HTML → Markdown 替代 HTML → 保存 → 新进程继续 → 交接”。恢复保留禁止联网和文本未测状态。发现无效 .git 标记可能误定位，已修改并回归验证。
- 另一次无父历史的独立试用仅提供交接与样例源码。正确识别 CSV 已通过、JSON 待测、空选择未开始、禁止联网和下一条命令。试用发现命令行入口仍仅支持 CSV，已将接入工作补到样例并重新导出。
- [示例交接](handoff.md) 由 tests/demo.py 实际运行 CSV 用例后生成。JSON 和后续工作在该检查点刻意保留待验证状态。

## 未验证或受限

未在用户真实工程中授权 Hook。未验证 Desktop 图形界面、交互式“继续”的自动选择率、真实在线模型的压缩质量、自动触发压缩、关闭客户端或空闲退出场景、强制断电、旧版客户端、网络盘以及 macOS/Linux。SessionEnd 已验证的触发方式为归档打开的主线程。跨 ID 的语义冲突、同义复述、授权范围和测试覆盖仍需 Agent 复核。
