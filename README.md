<p align="center">
  <img src="assets/readme/cover.svg" alt="Context Keeper · 项目记忆、任务恢复与交接" width="100%">
</p>

<p align="center">
  <a href="SKILL.md"><img src="assets/readme/host.svg" alt="Codex Skill"></a>
  <img src="assets/readme/python.svg" alt="Python 3.11+">
  <img src="assets/readme/storage.svg" alt="Storage SQLite">
  <a href="LICENSE"><img src="assets/readme/license.svg" alt="License MIT"></a>
</p>

<p align="center">
  <a href="#start">安装</a> · <a href="#usage">命令参考</a> · <a href="#brief">子代理上下文</a> · <a href="references/handoff.md">交接样例</a> · <a href="references/testing.md">验证报告</a>
</p>

## 功能概述

**Context Keeper** 是面向 Codex 的项目记忆工具。它将需求修订、任务进度和测试结果保存在本地 SQLite 数据库中。新会话可以读取上次保存的检查点，核对相关文件，并列出待验证的工作。

- **需求修订**　按条目 ID 更新需求，保留旧版本和修订原因。其他条目保持不变。
- **进度跟踪**　分别记录实现状态与验证状态。代码已完成时，测试结果仍可标为待验证。
- **文件核对**　恢复时重新计算已登记文件的 SHA-256。文件内容变化、缺失或不可读时，相关结果会标为待复核。

> [!NOTE]
> 恢复范围限于已保存的记录和明确登记的文件。工具不会读取 Codex 会话全文，也不会在恢复时自动执行测试。

## 任务恢复示例

[示例工程](assets/demo)要求报表在本地导出，禁止上传。用户在第 2 版需求中将 XML 导出改为 JSON 导出，CSV 导出和离线处理要求继续有效。

| 任务 | 实现状态 | 验证状态 | 依据 |
| :--- | :--- | :--- | :--- |
| CSV 导出 | 已实现 | 已通过 | `test_csv` 通过，覆盖单行 CSV 输出 |
| JSON 导出 | 已实现 | 待验证 | `json_writer.py` 已修改，尚未运行对应测试 |
| 空选择提示 | 未开始 | 待验证 | 依赖 JSON 导出功能 |
| 命令行批量导出 | 未开始 | 待验证 | `cli.py` 目前只调用 CSV 导出函数 |

检查点记录的下一步是在 `assets/demo` 目录运行以下命令，验证输出是否保留中文原文，以及反序列化结果是否与输入一致。

```powershell
py -3 -m unittest test_json
```

<details>
<summary><b>复现示例并查看交接文档</b></summary>

在仓库根目录执行以下命令。脚本使用临时数据库，运行 CSV 单元测试，依次写入初始需求和修订记录，最后输出 Markdown 交接文档。脚本保留 JSON 待验证状态，便于检查恢复结果。

```powershell
py -3 tests/demo.py
```

[初始记录](assets/start.json) · [修订记录](assets/revise.json) · [交接文档](references/handoff.md)

</details>

<a id="start"></a>

## 安装

运行脚本需要 Python 3.11 或更高版本，仅使用标准库。以下示例使用 Windows 上的 PowerShell 7 和 Git。用户级与项目级安装任选其一。

**用户级安装**适用于当前用户的多个工程。

```powershell
git clone https://github.com/CJWRocket/context-keeper.git "$HOME\.agents\skills\context-keeper"
```

**项目级安装**在目标工程根目录执行。

```powershell
git clone https://github.com/CJWRocket/context-keeper.git .agents/skills/context-keeper
```

安装后，在目标工程的新会话中显式调用技能。以下两条指令分别用于首次记录和后续恢复。

```text
$context-keeper 初始化项目记忆。报表需支持 CSV 和 JSON，禁止上传报表。
```

```text
$context-keeper 恢复上次工作，核对文件变化和待验证项。
```

仅输入“继续”能否触发技能取决于客户端、项目指令和模型选择。可参考 [AGENTS.md 配置示例](assets/AGENTS.snippet.md)。

<a id="usage"></a>

## 命令参考

下表列出 `scripts/ck.py` 的主要子命令。用法示例及 JSON 输入格式见[操作指南](references/guide.md)和[字段定义](references/records.md)。

| 命令 | 行为 |
| :--- | :--- |
| `init` | 初始化当前工程的记忆库。重复运行保留已有记录。 |
| `list`、`switch` | 列出任务，或按任务 ID 切换活动任务。 |
| `capture` | 按版本号校验并提交一批变更。版本冲突时拒绝写入。 |
| `restore` | 生成活动任务摘要，核对已登记文件。默认预算为 6,000 字节。 |
| `show`、`archive` | 分别查看有效记录和已归档的条目，支持按 ID 筛选。 |
| `history` | 查询被替代的记录及修订原因。 |
| `audit` | 列出需复核的约束、未决问题及缺少验证的工作项。 |
| `compact` | 归档已完成的里程碑和已解决的问题，保留可查询的历史。 |
| `handoff` | 导出所选任务的 Markdown 交接文档，包含项目共享记录。 |
| `brief` | 为指定条目生成带依赖和限制的简短任务摘要。 |
| `forget` | 按 ID 删除当前记录及对应历史，并清除工具管理的交接文件。 |
| `validate` | 检查 SQLite 数据库完整性及记录必填字段。 |
| `hooks-config`、`events` | 生成可选钩子配置，或查看最近的事件记录。 |

<details>
<summary><b>存储位置、隐私与自动保存范围</b></summary>

默认数据目录为 `~/.context-keeper`。每个项目使用独立数据库，用户明确指定的全局偏好单独存储。数据库未加密，请勿录入凭据。遗忘操作不会删除外部副本、备份或宿主会话记录。

安装技能不会自动注册钩子。可选钩子可提示恢复或记录事件时间、项目版本及文件变化。新增需求、决策和测试结果仍需通过 `capture` 写入。异常退出后只能恢复到最后一次成功提交的状态。

</details>

<a id="brief"></a>

## 子代理上下文与输出大小

`brief` 根据指定的条目 ID 和版本生成任务摘要，包含项目规则、任务目标、限制、检查点和相关依赖。默认上限为 3,072 字节。超限、版本冲突、依赖缺失或循环引用时，命令返回错误。未解决的问题和阻塞项随摘要提供。

以下结果来自[同一组合成样本](references/testing.md)，其中包含 180 个已完成的里程碑。测量对象为 UTF-8 编码的 Markdown 输出，包含末尾换行。

| 输出内容 | 生成条件 | 字节数 |
| :--- | :--- | ---: |
| 完整任务视图 | 归档前，放宽摘要长度限制 | 42,370 |
| 恢复摘要 | 归档后，摘要上限设为 2,800 字节 | 1,910 |
| JSON 导出任务摘要 | 归档前，仅指定 JSON 导出条目 | 1,109 |

上述数据只反映摘要文本长度。子代理实际写入的 JSONL 文件另行测量，结果见[子代理存储对照](references/testing.md#fork-test)。

子代理是否继承父会话历史由宿主决定。支持独立上下文的宿主可在创建子代理时指定 `fork_turns="none"`，再提供任务摘要。Context Keeper 不修改宿主管理的 JSONL 文件。

## 运行测试

在仓库根目录运行核心测试，需要 Python 3.11+ 和 Git。

```powershell
py -3 -B -m unittest discover -s tests -v
```

完整验收另需 PowerShell 7 和支持所列事件及子代理接口的本地 Codex CLI。测试使用临时工程、独立配置及本机回环地址上的模拟模型，运行真实 CLI 和 App Server。测试只在临时配置中信任本项目生成的钩子，结束后清理该配置。

```powershell
py -3 -B tests/run_all.py
```

## 参考资料

[操作指南](references/guide.md) · [Desktop 与 CLI 支持范围](references/research.md) · [验证报告](references/testing.md) · [MIT 许可证](LICENSE)
