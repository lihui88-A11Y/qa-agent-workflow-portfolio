# mcp_server：把证据门禁接到 AI 工具里

> 一个**零依赖**的 MCP 服务。接上之后，Claude、Codex 等 AI 工具可以在对话中直接调用“证据门禁”，判断一次测试能不能算通过。

[← 返回仓库首页](../README.md)

---

## 1. MCP 是什么（大白话）

MCP（Model Context Protocol）可以理解成 **AI 工具的通用插头标准**。

- 以前：每个 AI 工具接外部能力都要单独适配。
- 现在：只要按 MCP 标准写一个服务，支持 MCP 的 AI 工具都能直接接上。

本服务通过**标准输入/输出**（stdio）收发 JSON-RPC 2.0 消息，只用 Python 标准库实现，不需要 `pip install`。

---

## 2. 提供哪些工具

| 工具名 | 作用 | 输入 |
| --- | --- | --- |
| `explain_pass_requirements` | 列出“能说 PASS”的全部条件。建议 AI 在下结论前先调用 | 无 |
| `evaluate_run` | 用门禁检查一次测试，返回 PASS / NOT_PASS 以及缺了哪些条件 | `run`：测试记录 JSON（格式见 [`examples/`](../examples/)） |
| `record_observation` | 把日常测试结果记到入账本。**不会**授予评审或发版权限。`apply=false` 时只预览 | `workspace`、`ledger`、`observation`、`apply` |
| `summarize_ledger` | 汇总入账本：日常记录多少条、已评审多少条、能不能发版 | `ledger` |

出错时（比如缺参数、证据路径越界）返回 `isError: true` 和具体原因，不会让服务崩溃。

---

## 3. 接入方式

先把仓库克隆到本地，记下绝对路径（下面用 `/path/to/qa-agent-workflow-portfolio` 表示）。

### Claude Desktop / Claude Code

在 MCP 配置文件中加入：

```json
{
  "mcpServers": {
    "qa-evidence-gate": {
      "command": "python3",
      "args": ["/path/to/qa-agent-workflow-portfolio/mcp_server/server.py"]
    }
  }
}
```

### Codex CLI

在 `~/.codex/config.toml` 中加入：

```toml
[mcp_servers.qa-evidence-gate]
command = "python3"
args = ["/path/to/qa-agent-workflow-portfolio/mcp_server/server.py"]
```

接入后，可以对 AI 说：

> “先调用 explain_pass_requirements 看看通过条件，再用 evaluate_run 检查 examples/fail-http202-pending.json 这次测试能不能算通过。”

---

## 4. 不接 AI 工具，手动试一下

服务每行读一条 JSON 请求、每行回一条 JSON 响应，可以直接用管道测试：

```bash
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' \
  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"explain_pass_requirements","arguments":{}}}' \
  | python3 mcp_server/server.py
```

会依次看到：握手结果（服务名 `qa-evidence-gate`）、4 个工具的说明、通过条件清单。

---

## 5. 支持的协议方法

| 方法 | 说明 |
| --- | --- |
| `initialize` | 握手，协商协议版本（支持 `2025-06-18`、`2025-03-26`、`2024-11-05`） |
| `notifications/initialized` | 客户端通知，不回复 |
| `ping` | 心跳 |
| `tools/list` | 列出工具 |
| `tools/call` | 调用工具 |
| 其他方法 | 返回标准错误码 `-32601`（方法不存在） |

---

## 6. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`server.py`](server.py) | 完整服务实现（约 150 行），复用 [`qa_agent/gate.py`](../qa_agent/gate.py) 和 [`qa_agent/ledger.py`](../qa_agent/ledger.py) |

测试：[`tests/test_mcp_server.py`](../tests/test_mcp_server.py) 会真正启动一个服务进程，按 AI 工具的方式完成握手、列工具、调用工具、错误调用、未知方法，验证每一步的响应。

---

## 7. 局限性

- 只实现了 MCP 的 `tools` 能力，没有实现 `resources`、`prompts`。
- 只支持 stdio 方式，不支持 HTTP 方式。
- 这是演示级实现，生产环境建议使用官方 MCP SDK。
