# command_guard：防止 AI 乱连测试机、乱删目录的命令护栏

[← 返回仓库首页](../README.md)

> **一句话**：用 AI 跑命令时，纯靠“几条正则表达式”写的安全钩子非常脆弱——把 `rm -rf /` 拆成 `rm -r -f /`、改个参数顺序 `rm -fr /`、或者用 `base64` 编解码再管道执行就能绕过去；反过来查日志 `grep -i reboot` 还会被误杀。
> 这个模块用**命令词法解析 + 参数语义分析**重写了安全护栏，把绕过和误杀一起解决掉。

---

## 一、为什么正则版护栏不够用？（真实对比）

在最初一版只写正则的钩子里，用 18 条常见用例（13 条必须拦截的绕过手法 + 5 条应该放行的正常只读命令）实测只对了 **9/18**：

| 常见坑 | 正则版为什么翻车 | 本模块怎么解决 |
| --- | --- | --- |
| `ssh root@unknown-host.example.invalid` | 只从 `ssh` 里抓数字 IP，遇到主机名直接放行 | 按 `ssh` 参数结构定位目标 `[user@]host`，IP 和域名都抓 |
| `ssh -J 192.0.2.10 root@198.51.100.99` | 只抓到一个跳板机就放行，漏了真正的目标机 | 解析 `-J` 跳板机列表 + 真正目标机，**每一跳**都必须在白名单 |
| `rm -fr /`、`rm -r -f /`、`rm --recursive --force /` | 正则死写 `rm -rf /`，换个顺序或拆分写法就失效 | 真正拆解 `rm` 的短参数、长参数和路径，还用 `posixpath.normpath` 防 `/tmp/../` |
| `echo ... \| base64 -d \| sh` | 原文里根本没有 `rm` 两个字母 | 识别管道右侧是 `sh/bash/python` 等解释器且左侧有解码/下载命令，直接拦截 |
| `ssh root@192.0.2.10 'rm -fr /'` | 连上了白名单机器，里面干坏事却不管 | 提取远程脚本递归送入检查，白名单机器上也不能干危险操作 |
| `grep -i reboot /var/log/messages`、`man shutdown`、`git log --grep 'reset --hard'` | 只看到关键字 `reboot` / `shutdown` 就误杀 | 先识别实际执行的命令是不是只读/查资料工具，不把搜索词当命令 |

---

## 二、30 秒跑起来

```bash
# 1. 一键跑内置 20 条绕过与放行测试（应看到 command_guard self-test: 20/20）
python3 -m command_guard.guard --self-test

# 2. 检查单条命令（允许返回退出码 0，拦截返回退出码 2）
python3 -m command_guard.guard --check "ssh root@198.51.100.99" --format json
python3 -m command_guard.guard --check "rm -rf /tmp/build-cache" --format json

# 3. 加载自定义白名单策略
python3 -m command_guard.guard --policy command_guard/policy.example.json --check "ssh root@192.0.2.10 'uname -a'"
```

---

## 三、接入 Claude Code / Codex Hooks

把 `guard.py --hook` 配成 `PreToolUse` 钩子即可。工具会从标准输入读取 JSON，只在 `tool_name == "Bash"` 时检查；放行退出 `0`，拦截把原因打到 `stderr` 并退出 `2`。

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -m command_guard.guard --hook --policy /path/to/policy.json"
          }
        ]
      }
    ]
  }
}
```

也可以直接用管道模拟钩子输入测试：

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"rm -r -f /"}}' | python3 -m command_guard.guard --hook
# 退出码为 2，stderr 打印拦截原因
```

---

## 四、策略文件格式（`policy.example.json`）

仓库里全部使用 **RFC 5737 文档保留 IP（`192.0.2.x`、`198.51.100.x`）** 和 `.example.invalid` 域名作为演示样例：

```json
{
  "allowlisted_hosts": {
    "192.0.2.10": "Lab VM A (isolated test environment)",
    "198.51.100.20": "Shared staging hypervisor",
    "lab-a.example.invalid": "Lab hostname alias"
  },
  "warn_hosts": {
    "198.51.100.20": "Shared staging host: create/inspect only your own prefixed resources."
  }
}
```

- `allowlisted_hosts`：允许 `ssh` / `scp` / `rsync` / `sftp` 连接的主机白名单（支持 IP 与主机名）。
- `warn_hosts`：允许连接但在 `stderr` 输出注意事项的共享环境（比如只准动自己前缀的资源）。

---

## 五、文件清单

| 文件 | 作用 |
| --- | --- |
| [`guard.py`](guard.py) | 命令分段器、包装命令剥离、SSH 主机提取、危险操作检查、CLI 与 `--hook` 入口 |
| [`policy.example.json`](policy.example.json) | 脱敏白名单与共享环境告警策略示例 |
| [`../tests/test_command_guard.py`](../tests/test_command_guard.py) | 自动化单元测试 |
