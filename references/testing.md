# 验证报告

2026-12-31，Windows 10.0.26300 x64，PowerShell 7.6.9，Python 3.12.1，SQLite 3.43.1，Git 2.56.1.windows.2。所有业务数据均为合成样例。工作区已有业务工程未接入，用户的 Codex 配置和会话文件未改写。

## 复现

在 context-keeper 目录运行前两行即可做核心验证。第三行可选，要求本机有 codex 和 Git，会在临时 CODEX_HOME 启动真实 App Server 检查发现能力，不请求模型回合。最后一行是开发环境的 skill-creator 检查器，需要本地有对应系统 Skill。

```powershell
py -3 -m unittest discover -s tests -v
py -3 tests/demo.py
py -3 tests/probe_host.py
$env:PYTHONUTF8 = '1'
py -3 "$HOME/.codex/skills/.system/skill-creator/scripts/quick_validate.py" .
```

## 自动测试

17 项测试全部通过，未跳过任何用例。每次调用命令都启动新进程，CK_HOME 指向临时目录。PowerShell 另测了使用指南的中文标准输入、任务包、compact 和 validate。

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

### 同一样本的输出量

测试从 [初始数据](../assets/start.json) 和 [修订](../assets/revise.json) 加入 180 个通过验证的合成里程碑、1 个阻塞和 1 项纠正。按 UTF-8 Markdown 字节数计，统一 LF，含末尾换行。路径长度会影响结果。没有估算 Token。

| 输出 | 字节 |
| --- | ---: |
| 压缩前有效视图，临时放宽预算 | 42,370 |
| 两次 compact 后有效视图，临时放宽预算 | 1,910 |
| 同库默认 restore，已配置上限 2,800 | 1,910 |
| 压缩前针对 D 生成 brief，上限 3,072 | 1,109 |

恢复检查的 9 项全部保留，包括阻塞、纠正、禁令、A、D、C、下一步、待验证及未开始状态。归档可查回 180 条带参数的记录。默认读取量指交给模型的文本，不代表 SQLite 扫描的物理页数。没有测量宿主 JSONL 实际占用，不能用这组数据推算磁盘回收量。

## 宿主与独立试用

- skill-creator quick_validate 通过。本机桌面随包 codex-cli 0.180.0-alpha.5.1 的 App Server 在隔离工程通过 skills/list 发现已启用的 context-keeper。hooks/list 识别六个用户级事件，解析错误为 0，状态均为 untrusted，符合未授权的测试设置。
- 独立子代理按 SKILL.md 在临时库完成“离线文本与 HTML → Markdown 替代 HTML → 保存 → 新进程继续 → 交接”。恢复保留禁止联网和文本未测状态。发现无效 .git 标记可能误定位，已修改并回归验证。
- 另一次无父历史的独立试用仅提供交接与样例源码。正确识别 CSV 已通过、JSON 待测、空选择未开始、禁止联网和下一条命令。试用发现命令行入口仍仅支持 CSV，已将接入工作补到样例并重新导出。
- [示例交接](handoff.md) 由 tests/demo.py 实际运行 CSV 用例后生成。JSON 和后续工作在该检查点刻意保留待验证状态。

## 未验证或受限

未在用户真实工程安装或授权 Hook。未验证真实 Desktop UI、CLI 交互式“继续”的自动选择率、宿主实际压缩或退出回调、强制断电、旧版客户端、网络盘以及 macOS/Linux。未扫描任何现存用户会话来判定其历史模式。语义冲突、跨 ID 的同义复述、权限判断和测试是否覆盖需求仍需 Agent 复核。
