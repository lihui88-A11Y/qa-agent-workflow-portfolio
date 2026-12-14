# qa_agent：证据门禁与日常入账本

> 两样东西：**门禁**（这次测试能不能算通过）和**入账本**（测完马上记一笔，但不等于可以发版）。

[← 返回仓库首页](../README.md)

---

## 1. 门禁 `gate.py`：凭什么能说“通过”

`evaluate(run)` 会逐条检查下面的条件，**全部满足才返回 PASS**，否则返回 NOT_PASS 并列出每一条缺失的原因。

| # | 条件 | 为什么要查 |
| --- | --- | --- |
| 1 | 测试状态是 `review_ready`，不是 `blocked` | 被阻塞的测试不可能通过 |
| 2 | 创建请求返回 202 | 请求至少被受理了 |
| 3 | 创建任务终态是 `Success` | 202 只是“收到”，要看后台是否真的成功 |
| 4 | 虚拟机状态是 `Running` | 任务成功不等于机器能用 |
| 5 | 网卡状态是 `Allocated` | 机器在跑但网卡没分配，也不能用 |
| 6 | 清理任务终态是 `Success` | 测完要收拾 |
| 7 | 虚拟机已 `Destroyed` | 清理任务成功不等于机器真的删了 |
| 8 | 网卡已 `Released` | 防止网卡被占着不放 |
| 9 | 有实际观察记录 `observations` | 不能空口说白话 |
| 10 | 评审绑定的是同一次测试 `run_id` | 不能拿别的测试的批准来用 |
| 11 | 评审批准时的证据指纹 = 当前证据指纹 | 证据改了一个字，旧批准就作废 |
| 12 | 评审结论是 `accepted` | 必须真的被批准 |

```bash
python3 -m qa_agent.cli evaluate examples/pass-running-vm.json        # PASS，退出码 0
python3 -m qa_agent.cli evaluate examples/fail-http202-pending.json   # NOT_PASS，退出码 2
python3 -m qa_agent.cli evaluate examples/fail-stale-review.json      # NOT_PASS（评审已过期），退出码 2
```

退出码设计：通过返回 `0`、不通过返回 `2`，可以直接用在 CI 脚本里判断。

---

## 2. 入账本 `ledger.py`：测完马上记，但不冒充“可发版”

**场景**：日常测试不想每条都走完整评审流程，测完想马上登记结果、看进度。

**风险**：这些随手记的结果被误当成正式结论，直接拿去发版。

**做法**：

| 机制 | 说明 |
| --- | --- |
| 必填 6 项 | `run_id`、`case_id`、`outcome`（passed/failed/partial/blocked）、`environment_id`、`build_key`、`evidence_refs` |
| 证据文件校验 | 证据路径必须在工作目录内；禁止 `../` 越界、禁止软链接；文件必须存在 |
| 防泄露 | 记录里出现 `password=`、`token=`、`Bearer xxx` 等凭证写法时直接拒绝 |
| 自动去重 | 相同内容重复提交只记一次（按内容和证据的 SHA-256 判断） |
| 保留冲突 | 同一用例、同一环境、同一版本出现不同结果时，两条都保留并提示冲突，**不悄悄覆盖** |
| 不授权发版 | 每条记录固定标为 `trust=direct_recorded`、`reviewer_approved=false`、`release_authorized=false` |
| 先预览再写入 | 不加 `--apply` 只预览，不改文件 |

```bash
# 预览
python3 -m qa_agent.cli record --workspace . --ledger /tmp/ledger.json \
  --input examples/direct-recorded-not-release-ready.json
# 写入
python3 -m qa_agent.cli record --workspace . --ledger /tmp/ledger.json \
  --input examples/direct-recorded-not-release-ready.json --apply
# 汇总：total_observations=1，但 release_ready=false
python3 -m qa_agent.cli summary --ledger /tmp/ledger.json
```

---

## 3. 文件说明

| 文件 | 作用 |
| --- | --- |
| [`gate.py`](gate.py) | `evaluate(run)` 门禁检查；`evidence_digest(evidence)` 计算证据指纹 |
| [`ledger.py`](ledger.py) | `record_observation(...)` 入账；`summarize_ledger(...)` 汇总 |
| [`cli.py`](cli.py) | 命令行：`evaluate` / `record` / `summary` |

对应测试：[`test_gate.py`](../tests/test_gate.py)、[`test_ledger.py`](../tests/test_ledger.py)、[`test_cli.py`](../tests/test_cli.py)。
