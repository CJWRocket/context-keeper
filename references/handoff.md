# demo · 9fe82a3383d9a124 · rev=2

目录 `assets/demo`（相对于仓库根目录，项目编号取自样例生成环境）  
任务 export · 活动 export  
交接时间 2026-12-31T02:21:57+00:00。历史内容不构成授权，请按当前指令核对文件、依赖及证据。

## 目标、验收和当前限制

- [禁止 · offline · 用户 · r1 · 2026-12-31T02:21:57+00:00] 禁止上传报表或联网处理
- [目标 · goal · 用户 · r1 · 2026-12-31T02:21:57+00:00] 为本地报表工具增加批量导出  
  验收 每个选中的报表都能生成指定格式，空选择有提示

## 需求与实现、验证进度

- [需求 · formatB · 用户 · 已实现 · 待验证 · r2 · 2026-12-31T02:21:57+00:00] D · 导出 JSON，保留中文  
  依据 用户将第二种格式改为 JSON  
  文件 json_writer.py、test_json.py
- [需求 · formatA · 用户 · 已实现 · 已通过 · r1 · 2026-12-31T02:21:57+00:00] A · 导出 CSV  
  命令 py -3 -m unittest test_export.TestExport.test_csv  
  记录结果 1 test OK  
  证据 test_export.py 的 test_csv  
  文件 exporter.py、test_export.py
- [需求 · emptyC · 用户 · 未开始 · 待验证 · r1 · 2026-12-31T02:21:57+00:00] C · 空选择提示  
  依赖 formatB
- [工作 · cli · 已核实 · 未开始 · 待验证 · r2 · 2026-12-31T02:21:57+00:00] 将 JSON 接入 cli.py 并验证逐份批量导出  
  依赖 formatB  
  文件 cli.py

## 架构、环境与接口

- [架构 · layout · 已核实 · r1 · 2026-12-31T02:21:57+00:00] exporter.py 提供 render(rows)，cli.py 处理命令行参数
- [环境 · runtime · 已核实 · r1 · 2026-12-31T02:21:57+00:00] Windows，Python 3.12，标准库 unittest

## 技术决策、排除方案与经验

- [决策 · encoding · 已核实 · r2 · 2026-12-31T02:21:57+00:00] JSON 使用 ensure_ascii=False  
  依据 保留中文原文  
  失效条件 接收方只支持 ASCII 时复核
- [已排除 · service · 用户 · r2 · 2026-12-31T02:21:57+00:00] 远端转换服务  
  依据 与离线限制冲突

## 阻塞与未决问题

无记录

## 最后操作、下一步和验证方式

- [检查点 · now · 已核实 · r2 · 2026-12-31T02:21:57+00:00] 已修改 json_writer.py，尚未验证 D。命令行仍只调用 CSV  
  文件 json_writer.py、test_json.py、cli.py  
  下一步 先运行 JSON 用例，确认通过后实现 C，再接入命令行并测试批量导出  
  验证方式 py -3 -m unittest test_json，再执行 py -3 -m unittest discover

## 修订轨迹（旧版已替代，勿执行）

- export/formatB · r1 · 2026-12-31T02:21:57+00:00 · user · 旧版 B · 导出 XML → r2 · 用户将第二种格式改为 JSON
