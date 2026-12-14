# governance_demo：AI 经验防污染

[← 返回仓库首页](../README.md)

## 1. 要解决的问题

AI 做完一个任务后，常常会总结出一条“经验”写成 Skill（操作说明书），以后所有任务都会照着做。

**风险**：如果这条经验是错的（比如一次偶然现象被当成规律），它会悄悄影响以后所有任务。

## 2. 做法：四道关

```text
草稿 candidate ──人工审批──▶ 激活 active ──算指纹并锁定──▶ 锁文件 lock ──校验指纹──▶ 安装 install
       │                                                          │
       └─ 没人批准 → 拒绝激活                                      └─ 内容被改过 → 拒绝安装
```

| 步骤 | 函数 | 规则 |
| --- | --- | --- |
| 1. 记录草稿 | `create_candidate` | 只记录，永远不会自动安装 |
| 2. 审批并锁定 | `approve_and_lock` | 必须明确传入 `approved_by_human=True`；同时计算整个 Skill 目录的 SHA-256 指纹写入锁文件 |
| 3. 安装 | `install_from_lock` | 安装前重新计算指纹，和锁文件对不上就拒绝 |

## 3. 文件与测试

| 文件 | 作用 |
| --- | --- |
| [`skill_lock.py`](skill_lock.py) | `directory_digest` 目录指纹、`create_candidate`、`approve_and_lock`、`install_from_lock` |

测试：[`tests/test_governance_demo.py`](../tests/test_governance_demo.py) 验证“未审批拒绝激活”和“审批后被篡改拒绝安装”。
