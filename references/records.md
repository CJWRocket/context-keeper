# 写入协议

所有选项 `--root`、`--task`、`--global` 放在操作名前。`capture [文件]` 从 UTF-8 JSON 读一批变更，省略文件时读 stdin。例见 [初始任务](../assets/start.json) 和 [需求修订](../assets/revise.json)，均为合成数据，不要在真实项目套用示例事实。

```json
{"base":0,"task":"report","items":[
  {"id":"goal","kind":"goal","text":"离线生成报表","accept":"断网可运行","source":"user"},
  {"id":"render","kind":"requirement","text":"输出 HTML","source":"user","state":"doing","check":"pending"},
  {"id":"now","kind":"checkpoint","text":"已写渲染函数","source":"verified","files":["render.py"],"next":"检查 HTML 转义","verify":"py -3 -m unittest test_render"}
]}
```

- `base` 用刚读取的项目 rev。第一项任务自动成为活动任务，新增其他任务后显式 switch。所有写操作会核对版本（init 幂等，钩子和导出不改语义版本）。每个条目至少提供 id、kind、source，新条目还要 text。同一作用域 ID 唯一，1–64 字符，首字符为字母、汉字、数字或下划线，后续还可用点和横线。ID 不含隐私，按需求槽位命名，避免把易变的方案名写进 ID。
- 同 ID 同 kind 更新按字段合并，正文或验收条件更改需附 reason，旧版本留在 history。变更验收、方案或目标时一并更新依赖、检查点、旧依据和不再适用的字段，用空字符串或空数组清除可选内容。不同 ID 的语义冲突由 Agent 比对。source 表示本次记录来源，user 用户、agent 推测、verified 已核实、pending 待确认。若只更新进度，目标、需求和工作条目会分别显示内容来源和最新更新来源。修订正文或验收条件时，以本次来源为准。时间由脚本填 UTC。
- **项目共享**可用 project、architecture、environment、interface、rule、lesson。经验写 error、cause、fix、until。**任务**可用 goal（固定 id 为 goal，必填 accept）、requirement、work、ban、constraint、correction、decision、rejected（后两者须 reason）、question、blocker（解决时 resolved 为 true）、milestone（完成且有通过证据）。**现场**用 checkpoint，固定 id 为 now，必填 next 和 verify。**全局**先 `--global init`，再 `--global capture`，JSON 去掉 task，仅 preference 或 general-lesson 且 source 为 user。不要复制项目私有信息到全局。
- requirement 与 work 默认 state=todo、check=pending。state 选 todo、doing、done，check 选 pending、failed、passed。depends 为前置 ID 数组。验证时同时提供 command、result、proof（建议写相对路径及查找线索）、files（相对项目根的文件数组，重设指纹）。仅在确实运行后记录 passed，缺少命令或结果、任一项完全被脱敏、或同时报告错误时，passed 自动降为 pending。脚本不执行这些命令，也无法鉴定文字证据真假。失败记录 error 并更新 now。仅在复核后重新传 files，不要为了消除提示刷新基线。
- 确认遗忘对象时查看 `show`、`archive`、`history`。对任务用 `--task ID forget 键1 键2 --base N`，项目共享加 `--shared`，通用用 `--global forget 键 --base N`。同 ID 的当前、归档和历史一并删除，并清理现场事件与受管交接。删除目标需列出该任务全部键。检查其他 ID 是否手工复述了该内容，用户范围内一并删除，需保留其余字段时先整理无敏感副本再重建。核对 restore、history、archive、重新生成的交接。外部副本及其他记忆系统需单独处理。
- 删除共享条目前，脚本会检查所有任务的依赖。若仍有引用，命令会返回引用方的任务名和条目 ID，整批变更不会写入。删除当前活动任务后，用 `list` 核对剩余任务，再执行 `switch 任务ID --base N`。未选择任务时不会自动改写共享记录。
