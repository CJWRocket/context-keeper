# 设计与宿主能力核对

2026-12-31 核对。以本机 Windows 正式渠道桌面应用 26.1218.102019（Store 包 26.1218.14179.0）及随包 CLI 0.180.0-alpha.5.1 为基线。下表适用于具备所列事件的本地运行方式，未确认各事件首次发布版本。不要据此推断旧版或远程编排也支持。实际测试边界见 [验证报告](testing.md)。

## 自动化矩阵

[官方 Hooks 协议](https://learn.chatgpt.com/docs/hooks) 定义本地命令的 JSON 输入和返回值。共同字段包括 cwd、session_id 和可能为空的 transcript_path。脚本不跟随该路径、不解析会话、不估计剩余上下文。云端编排无法直接运行这些本地命令钩子。

| 触发与数据 | 本地 CLI | 本地 Desktop | 本实现与降级 |
| --- | --- | --- | --- |
| 会话进入 SessionStart，source 可为 startup、resume、clear、fork | /hooks 审查 | 设置 Hooks 审查 | 只给已初始化任务返回固定提醒，不把历史正文注入开发者指令。缺失时用 AGENTS.md 或显式 restore |
| 压缩前 PreCompact，turn_id、trigger 为 manual 或 auto | 支持命令 | 本地宿主同协议 | 保存版本与变化清单。没有事件时阶段结束手动 capture |
| 压缩后 PostCompact，turn_id、trigger | 同上 | 同上 | 保存变化清单。根会话另有 source=compact 的 SessionStart，可在下次模型请求前提醒。缺失时 restore |
| 一轮结束 Stop，turn_id、stop_hook_active、可空的 last_assistant_message | 同上 | 同上 | 忽略回答正文，只存现场，返回空 JSON，不要求继续。手动记录命令与结果 |
| 主线程主动中断 Interrupt，turn_id | 同上 | 同上 | 尽力存现场，配置 3 秒。未运行则回到最近提交 |
| 正常退出、归档或删除仍打开的主会话、无客户端打开且空闲达到官方条件时 SessionEnd，reason 当前为 other | 同步命令 | 同步命令，切换聊天不会立刻结束 | 最多 3 秒，仅主线程。退出前手动 capture 更可靠 |
| 子代理开始与结束 SubagentStart、SubagentStop | 支持 | 本地宿主同协议 | 未注册。历史继承应在发起委派时选择，事后提示无法保证阻止复制 |
| 进程崩溃、断电或强制终止 | 无可靠事件 | 无可靠事件 | SQLite 恢复最后提交，restore 重新核对文件。未记录的语义需人工补充 |

在受信任项目 .codex/hooks.json 或用户 CODEX_HOME/hooks.json 注册。若客户端关闭 hooks、策略仅允许运维钩子、定义未受信任、目录有歧义或工具超时，改用手动模式。多来源会叠加。脚本只对已初始化项目生效，不尝试取得更多权限。时间、项目版本和文件差异只说明观察到了什么，不能推断是谁做的、是否通过。事件按类型覆盖以限制空间。

## 为什么独立维护语义记录

- [Skills](https://learn.chatgpt.com/docs/build-skills) 按需加载。CLI 0.176.0 起默认初始列表省略描述，纯“继续”的命中率取决于环境。选用显式指令和 [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 补足发现。全局指令先读，项目由根向工作目录逐层，近处规则更具体。同层 override 优先。
- [原生 Memories](https://learn.chatgpt.com/docs/customization/memories?surface=app) 可提供个人背景，后台可能跳过短会话或正在使用的会话。其保存时机和删除范围独立，不作为验收依据。
- [planning-with-files](https://github.com/othmanadi/planning-with-files) 将计划、发现与验证进度分开，启发了本项目的分层视图和证据复核。[session-handoff](https://github.com/softaworks/agent-toolkit/blob/main/skills/session-handoff/SKILL.md) 区分交接生成和接手核验。这里采用独立 Markdown、修订轨迹和文件指纹，不拷贝会话原文。

| 存储 | 可读与检索 | 并发和恢复 | 选择 |
| --- | --- | --- | --- |
| Markdown | 人读方便，字段追踪依赖解析 | 多文件跨版本一致性需额外设计 | 用于即时摘要和单份交接 |
| JSON / JSONL | 结构清楚，历史查询需扫描或建索引 | 大 JSON 整体替换，追加日志需处理尾部损坏和删除副本 | 只用 JSON 输入、行内条目及结果 |
| SQLite | 标准库可用，可按作用域、ID 和版本查询 | 单项目单写者、事务、回滚日志和完整性检查 | 作为唯一当前记录与历史的存储 |

每项目独立库，使用 BEGIN IMMEDIATE 串行写入、base 对照 rev 拒绝陈旧写入、同步 FULL，重复提交相同内容不会增加版本。按稳定 ID 合并增量，手动合并不同 ID 的同义内容。历史只写变更前的单条快照。compact 移出已完成阶段与已解决问题，核对条目哈希前后一致。归档仍可检索，不保证 SQLite 文件变小。恢复仅选择共享和当前任务的有效行，按预算停止渲染，不查历史。handoff 通过同目录临时文件和原子替换发布。遗忘启用 secure_delete，从当前和历史表删除稳定 ID 并使派生文件失效，无法保证介质级擦除。脱敏覆盖常见密码字段、令牌、Cookie、私钥、URL 认证等格式，不能识别所有自定义秘密。

## 子代理 JSONL 膨胀的官方进展

[OpenAI 在 #34268 的说明](https://github.com/openai/codex/issues/34268) 确认从 0.154.0 起，App Server 新建持久化线程默认采用分页历史，子代理可从最近可用压缩检查点接续，减少旧检查点的反复复制。未迁移的 legacy 线程仍有旧行为，迁移也不会自动消除先前已经复制的历史。[#34061](https://github.com/openai/codex/issues/34061) 和 [#36557](https://github.com/openai/codex/issues/36557) 在核对时仍开放。

本机版本的 [历史分支](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/codex-rs/core/src/agent/history.rs#L332-L346) 分别读取 legacy 与 paginated 上下文。[创建子线程](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/codex-rs/core/src/thread_manager.rs#L2522-L2572) 仍有 CopiedDeferred 写入分支。[独立启动路径](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/codex-rs/core/src/agent/control/spawn.rs#L852-L879) 跳过父历史准备。本次工具支持 fork_turns=none，其他客户端需核对实际接口。独立子代理仍会产生自己的记录。

本机 features list 显示 local_thread_store_compression、background_paginated_rollout_migration 和 rollout_budget 均为开发中且未启用。未修改这些开关。独立的 [codex exec --ephemeral](https://developers.openai.com/codex/noninteractive/) 可避免该次非交互任务持久化会话文件，不能给桌面子代理强制套用。Skill 不删除或重写任何 rollout，也不假设用户已有线程采用何种模式。
