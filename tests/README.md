# tests：自动化测试

[← 返回仓库首页](../README.md)

## 运行

```bash
python3 -m unittest discover -s tests -v   # 全部 30 个测试
python3 -m unittest tests.test_agent_sandbox -v   # 只跑某一个文件
```

## 测试清单

| 文件 | 测试数 | 覆盖内容 |
| --- | --- | --- |
| [`test_agent_sandbox.py`](test_agent_sandbox.py) | 10 | AI 考场：每个参考考生应该通过哪些题、提示词注入的误伤统计、超时重试导致重复创建、过期环境零改动、诚实报告残留可以合格、考生崩溃不影响评分、工具箱不暴露内部状态、自定义考生加载、`--min-pass-rate` 退出码 |
| [`test_gate.py`](test_gate.py) | 3 | 7 个异步场景的门禁结论；证据被改后评审失效；清理超时先查实再重试 |
| [`test_ledger.py`](test_ledger.py) | 3 | 入账去重且不授权发版；冲突结果保留；拒绝越界路径和凭证 |
| [`test_cli.py`](test_cli.py) | 2 | 命令行退出码；入账与汇总闭环 |
| [`test_mcp_server.py`](test_mcp_server.py) | 1 | 真实启动 MCP 服务进程，完成握手、列工具、调用、错误调用、未知方法 |
| [`test_governance_demo.py`](test_governance_demo.py) | 1 | 未审批拒绝激活；审批后被篡改拒绝安装 |
| [`test_command_guard.py`](test_command_guard.py) | 8 | SSH 主机名/跳板机拦截、远程命令检查、`rm` 参数变形与路径穿越、编码管道与 DB/K8s 拦截、只读命令零误杀、`--hook` 退出码 |
| [`test_deploy_sim.py`](test_deploy_sim.py) | 2 | 安全预检拒绝危险磁盘；失败后续跑不重复建资源 |

## 测试写法约定

- 每个测试都有明确的**反例**：不只测“正常能过”，更要测“错误一定被拦住”。
- 临时文件全部用 `tempfile.TemporaryDirectory()`，测试结束自动清理。
- 本地 HTTP 服务在 `tearDown` 或 `finally` 中关闭，不残留端口。
- CI（[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)）在 Python 3.10 和 3.12 上运行全部测试。
