# QA Agent Workflow Portfolio（AI 测试证据门禁与异步 IaaS 验证演示系统）

[![CI](https://github.com/lihui88-A11Y/qa-agent-workflow-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/lihui88-A11Y/qa-agent-workflow-portfolio/actions/workflows/ci.yml)

> **一句话看懂这个项目**：这是一个**防止 AI（或自动化脚本）“谎报测试通过”的质量门禁系统**。它用一套本地可运行的“模拟云平台”，演示了如何通过硬编码校验、SHA-256 证据指纹和账本隔离，拦截各种“假 PASS”。

---

## 一、为什么需要这个项目？（新手也能看懂的 4 个痛点）

在实际的云计算 / 分布式系统测试中，用 AI 辅助跑测试最容易出现 4 种“假通过”翻车现场：

| 常见翻车现场 | 发生了什么？ | 为什么很危险？ | 本项目怎么拦住？ |
| --- | --- | --- | --- |
| **1. 只看 HTTP 202 就报通过** | 调用“创建虚拟机”接口返回了 `HTTP 202 Accepted`，AI 就宣布“创建成功”。 | `202` 只代表**任务已接收**，后台可能超时卡死，虚拟机其实停在 `Pending`。 | `qa_agent/gate.py` 强制校验异步任务终态 `Success` **且** 资源状态 `Running` + 网卡 `Allocated`。 |
| **2. 测完没清理、残留资源** | 测试成功创建了虚拟机，但最后清理（DELETE）超时了，测试网卡还一直占着。 | 环境里留下僵尸资源，导致后续所有测试都因为资源耗尽失败。 | 门禁强制要求校验清理终态 `Destroyed` + 网卡 `Released`；超时后支持查实再重试恢复。 |
| **3. 证据被改了还在用旧评审** | 评审人审核通过后，有人又修改了测试结果或观察证据，但没重新评审。 | 拿“旧批准”掩护“新数据”，结论已经不可信。 | 用 `evidence_digest` 计算证据 JSON 的 SHA-256，只要证据变动 1 个字符，门禁立刻报 `review is stale`。 |
| **4. 随手记的日常结果冒充“可发版”** | 日常测了一半随手记了条结果，直接被当成正式发布依据。 | 局部手工观察没有经过独立复核，不能授权发版。 | `qa_agent/ledger.py` 将日常直录（`direct_recorded`）与独立评审（`reviewed_projection`）严格隔离，直录永远不会把 `release_ready` 变成 `true`。 |

---

## 二、整体架构与数据流转

```text
[1] 运行测试 (demo/fake_iaas.py 在本机 127.0.0.1 模拟异步云平台)
       │  发 POST /vms -> 拿到 202 + taskUuid -> 有界轮询任务 -> 查 VM/网卡状态 -> DELETE 清理
       ▼
[2] 产出证据 JSON (记录请求码、任务终态、业务终态、清理终态、观察列表)
       │
       ├──► 路径 A（正式门禁校验）：qa_agent/gate.py + qa_agent/cli.py evaluate
       │      ├─ 核对 10 项业务硬条件（缺任何一项 -> NOT_PASS）
       │      └─ 核对独立评审 run_id + 证据 SHA-256 指纹（不匹配 -> stale review）
       │
       └──► 路径 B（日常测完直接入账）：qa_agent/ledger.py + qa_agent/cli.py record
              ├─ 校验路径安全（禁止 ../ 越界、禁止软链接、禁止元数据里夹带密码/token）
              ├─ 同一证据自动去重（幂等）；同用例冲突结果同时保留并告警（不悄悄覆盖）
              └─ 标记 trust="direct_recorded" / release_authorized=false（绝不冒充已审核）
```

---

## 三、零基础 3 步跑通（不需要云账号、数据库或第三方包）

**环境要求**：Python 3.10 或更高版本（全部基于 Python 标准库编写，`git clone` 下来直接能跑）。

### 第 1 步：运行全部单元测试（验证 8 个核心行为）

```bash
python3 -m unittest discover -s tests -v
```

你会看到 8 个测试全部 `ok`：
- `test_gate.py`：验证 7 种异步 IaaS 场景、证据篡改失效、清理超时查实重试；
- `test_ledger.py`：验证直接入账幂等去重、冲突保留、拒绝越界路径和泄露凭证；
- `test_cli.py`：验证命令行退出码（通过返回 `0`，未通过返回 `2`）和入账汇总闭环。

### 第 2 步：运行“模拟云平台”端到端演示

```bash
python3 -m demo.run_demo
```

命令会在本机 `127.0.0.1` 自动启动一个临时 HTTP 服务（跑完自动关闭），依次跑完 7 个典型正反例，你会看到类似输出：

```text
running-vm: PASS — all evidence checks passed
http-202-but-pending: NOT_PASS — VM create task did not reach Success; VM did not reach Running; VM NIC was not allocated
async-create-failed: NOT_PASS — VM create task did not reach Success; VM did not reach Running; VM NIC was not allocated
cleanup-interrupted: NOT_PASS — test VM cleanup was not verified; VM cleanup task did not reach Success; VM NIC release was not verified
cleanup-recovered-after-retry: PASS — all evidence checks passed
stale-review: NOT_PASS — review is stale for the current evidence
host-unavailable: NOT_PASS — run is blocked; no VM result can be accepted
```

如果想看机器可读的结构化 JSON 输出，执行：

```bash
python3 -m demo.run_demo --json
```

### 第 3 步：亲自试用 CLI 门禁、直接入账和对抗评测集

1. **用 CLI 检查“通过样例”与“假通过样例”**：
   ```bash
   # 1）通过样例：返回 verdict=PASS，进程退出码为 0
   python3 -m qa_agent.cli evaluate examples/pass-running-vm.json

   # 2）HTTP 202 但虚拟机仍卡在 Pending：返回 NOT_PASS，退出码为 2
   python3 -m qa_agent.cli evaluate examples/fail-http202-pending.json

   # 3）证据在评审后被改过：返回 NOT_PASS（review is stale），退出码为 2
   python3 -m qa_agent.cli evaluate examples/fail-stale-review.json
   ```

2. **体验“日常测试直接入账”（记入进度但不授权发版）**：
   ```bash
   # 写入一条日常观察记录到 /tmp/ledger.json
   python3 -m qa_agent.cli record --workspace . --ledger /tmp/ledger.json --input examples/direct-recorded-not-release-ready.json --apply

   # 查看账本汇总：会看到 total_observations=1，但 release_ready=false
   python3 -m qa_agent.cli summary --ledger /tmp/ledger.json
   ```

3. **跑 10 条“专门坑 AI 的假 PASS 对抗评测集”**：
   ```bash
   python3 benchmarks/eval_gate.py --strict
   ```
   输出 `"total": 10, "matched": 10, "accuracy": 1.0`，证明 8 个陷阱样例 100% 被拦截、2 个合法样例 0 误杀。

4. **运行 Skill 契约自检脚本**：
   ```bash
   bash skills/async-iaas-gate/verify.sh
   ```

---

## 四、仓库每个目录和文件是干什么的？（导览表）

| 路径 | 是什么 | 新手先看哪 |
| --- | --- | --- |
| [`qa_agent/gate.py`](qa_agent/gate.py) | **核心门禁逻辑**（仅 46 行） | 先看 `evaluate(run)`：一共检查哪 10 个条件才允许 `PASS`。 |
| [`qa_agent/ledger.py`](qa_agent/ledger.py) | **直接入账账本**（防覆盖/防越界/防泄露） | 看 `record_observation()` 如何算证据哈希、去重、保留冲突并隔离发布状态。 |
| [`qa_agent/cli.py`](qa_agent/cli.py) | **命令行入口** | 封装 `evaluate` / `record` / `summary` 三个子命令和退出码。 |
| [`demo/fake_iaas.py`](demo/fake_iaas.py) | **本地模拟云平台 HTTP 服务** | 模拟 `/vms`、`DELETE /vms/{id}` 和 `/tasks/{id}` 异步状态机。 |
| [`demo/run_demo.py`](demo/run_demo.py) | **7 场景端到端演示脚本** | 看 `vm_run()` 如何做有界轮询，以及清理超时时如何先查实再重试。 |
| [`examples/`](examples/) | **4 份开箱即用的 JSON 样例** | 对照看正常样例、202 卡死样例、旧评审失效样例、直接入账样例的数据长什么样。 |
| [`benchmarks/`](benchmarks/) | **假 PASS 拦截率评测集** | `false_pass_cases.json` 含 10 条对抗样本，`eval_gate.py` 严格跑分。 |
| [`skills/async-iaas-gate/`](skills/async-iaas-gate/) | **AI Skill 工程化范例** | 展示一个合格的 Skill 不只是提示词 `SKILL.md`，还必须带可执行 `verify.sh`。 |
| [`governance_demo/`](governance_demo/) | **Skill 治理与防污染闭环** | 演示“草稿 → 人工审批 → SHA-256 锁 → 安装”，未审批或被篡改直接拒装。 |
| [`deploy_sim/`](deploy_sim/) | **断点续跑与设备安全预检** | 演示分阶段部署中断后不重复建资源，且预检阻止覆盖在用/有数据设备。 |
| [`tests/`](tests/) | **自动化测试集** | `test_gate.py`、`test_ledger.py`、`test_cli.py`、`test_governance_demo.py`、`test_deploy_sim.py`。 |
| [`docs/`](docs/) | **设计文档与扩展路线** | `architecture.md`（信任边界）、`evidence-contract.md`、`public-skill-roadmap.md`。 |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | **GitHub Actions CI 配置** | 每次 push/PR 自动在 Python 3.10 和 3.12 上跑完所有检查。 |

---

## 五、开源脱敏声明

本仓库为个人独立编写的合成模型与工程演示，**不包含**任何雇主源码、内部系统域名/IP、真实业务日志、客户数据、Jira 原文或账号凭证。
