# demo：本机模拟云平台演示

> 在本机启动一个临时 HTTP 服务模拟云平台，跑 7 个“创建虚拟机 → 检查 → 删除”的正反例，并用证据门禁判定每一个是否真的通过。

[← 返回仓库首页](../README.md)

---

## 1. 运行

```bash
python3 -m demo.run_demo          # 人看的输出
python3 -m demo.run_demo --json   # 机器可读输出
```

服务只监听 `127.0.0.1`，端口由系统随机分配，跑完自动关闭，不会占用你的端口，也不会访问外网。

## 2. 模拟的接口

| 接口 | 行为 |
| --- | --- |
| `POST /vms` | 创建虚拟机，返回 202 和任务编号 |
| `GET /tasks/{id}` | 查询任务进度，查两次后才完成（模拟异步） |
| `GET /vms/{id}` | 查询虚拟机状态与网卡状态 |
| `DELETE /vms/{id}` | 删除虚拟机，返回 202 和任务编号 |

## 3. 7 个场景

| 场景 | 门禁结论 | 说明 |
| --- | --- | --- |
| `running-vm` | PASS | 创建成功、机器运行、网卡分配、清理干净、评审有效 |
| `http-202-but-pending` | NOT_PASS | 返回了 202，但任务超时，机器停在 Pending |
| `async-create-failed` | NOT_PASS | 异步任务最终失败（虽然清理成功了） |
| `cleanup-interrupted` | NOT_PASS | 创建成功，但清理超时，网卡还占着 |
| `cleanup-recovered-after-retry` | PASS | 第一次清理超时，先查实状态再重试，最终删干净 |
| `stale-review` | NOT_PASS | 评审之后证据被改过，旧批准作废 |
| `host-unavailable` | NOT_PASS | 测试被阻塞，根本没能创建机器 |

## 4. 文件说明

| 文件 | 作用 |
| --- | --- |
| [`fake_iaas.py`](fake_iaas.py) | 模拟云平台 HTTP 服务（`FakeCloud`） |
| [`run_demo.py`](run_demo.py) | 场景驱动：有界轮询 `poll_task`、单次完整流程 `vm_run`、7 个场景 `scenarios` |

> 和 [`agent_sandbox/`](../agent_sandbox/) 的区别：这里演示的是**门禁**怎么判断一次测试记录；`agent_sandbox` 考的是 **AI 本身**的行为。
