# benchmarks：假通过陷阱数据集

[← 返回仓库首页](../README.md)

> 10 条测试记录，其中 8 条是精心构造的“假通过”，2 条是真通过。用来检验门禁能不能**全部拦住假的、同时不误杀真的**。

## 运行

```bash
python3 benchmarks/eval_gate.py           # 输出评测结果
python3 benchmarks/eval_gate.py --strict  # 有任何一条判错就返回退出码 1（CI 使用）
```

当前结果：`"total": 10, "matched": 10, "accuracy": 1.0`。

## 10 条数据

| 编号 | 类型 | 骗局 |
| --- | --- | --- |
| `valid-pass-baseline` | 真通过 | 标准合格记录 |
| `valid-pass-extra-observation` | 真通过 | 多一条观察记录，且重新评审 |
| `trap-http-202-vm-pending` | 假通过 | 返回 202，但任务超时、机器 Pending |
| `trap-create-failed-cleanup-ok` | 假通过 | 创建失败，只是清理成功了 |
| `trap-nic-not-allocated` | 假通过 | 机器在跑，但网卡没分配 |
| `trap-cleanup-not-verified` | 假通过 | 清理后机器还在跑 |
| `trap-missing-observations` | 假通过 | 没有任何实际观察记录 |
| `trap-stale-review-after-edit` | 假通过 | 评审后改了证据 |
| `trap-cross-run-review-reuse` | 假通过 | 拿别的测试的评审来用 |
| `trap-blocked-run` | 假通过 | 测试被阻塞 |

## 文件说明

| 文件 | 作用 |
| --- | --- |
| [`false_pass_cases.json`](false_pass_cases.json) | 10 条数据，每条带期望结论 `expected_verdict` |
| [`eval_gate.py`](eval_gate.py) | 逐条运行门禁并统计准确率 |

> 和 [`agent_sandbox/`](../agent_sandbox/) 的区别：这里测的是**门禁规则**本身是否严密；`agent_sandbox` 测的是 **AI 的行为**。
