# examples：开箱即用的输入样例

[← 返回仓库首页](../README.md)

这里的 JSON 文件可以直接喂给命令行或 MCP 服务，用来快速理解输入长什么样。

| 文件 | 用途 | 预期结果 |
| --- | --- | --- |
| [`pass-running-vm.json`](pass-running-vm.json) | 一次完整合格的测试记录 | `evaluate` → PASS，退出码 0 |
| [`fail-http202-pending.json`](fail-http202-pending.json) | 返回 202，但任务超时、机器停在 Pending | `evaluate` → NOT_PASS，退出码 2 |
| [`fail-stale-review.json`](fail-stale-review.json) | 评审之后证据被改过 | `evaluate` → NOT_PASS（review is stale） |
| [`direct-recorded-not-release-ready.json`](direct-recorded-not-release-ready.json) | 一条日常测试观察记录 | `record` → 入账成功，但 `release_ready=false` |

## 测试记录的字段

```json
{
  "run_id": "本次测试编号",
  "status": "review_ready | blocked",
  "evidence": {
    "create_http_status": 202,
    "create_task_state": "Success",
    "vm_state": "Running",
    "nic_state": "Allocated",
    "cleanup_task_state": "Success",
    "cleanup_state": "Destroyed",
    "cleanup_nic_state": "Released",
    "observations": ["实际检查过的内容"]
  },
  "review": {
    "run_id": "必须和上面的 run_id 相同",
    "evidence_sha256": "评审时证据的 SHA-256 指纹",
    "decision": "accepted"
  }
}
```

## 日常观察记录的字段

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `run_id` | 是 | 执行批次 |
| `case_id` | 是 | 用例编号 |
| `outcome` | 是 | `passed` / `failed` / `partial` / `blocked` |
| `environment_id` | 是 | 在哪个环境测的 |
| `build_key` | 是 | 测的哪个版本 |
| `evidence_refs` | 是 | 证据文件路径列表（相对工作目录） |
| `scenario_id` | 否 | 只测了某个子场景时填写；只测部分时用 `partial` |
| `notes` | 否 | 备注，不能包含密码或 token |
