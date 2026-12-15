"""Token-aware shell and SSH safety guard for AI agent Bash execution.

Replaces fragile regex-only hooks with POSIX shell segmentation, wrapper
stripping, pipe-to-shell detection, SSH/SCP/rsync host extraction, and
token-level destructive-operation checks.

Exit codes in CLI / hook mode:
  0 = allow
  2 = block
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shlex
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")

SSH_VALUE_OPTIONS = set("bcDEeFIiJLlmOopQRSWw")
SSHPASS_VALUE_OPTIONS = {"-p", "-f", "-d", "-P"}

SHELL_EXECUTABLES = {"sh", "bash", "zsh", "dash", "ksh", "ash", "fish"}
SCRIPT_INTERPRETERS = SHELL_EXECUTABLES | {"python", "python3", "perl", "ruby"}
PIPE_SOURCE_COMMANDS = {"base64", "xxd", "curl", "wget", "echo", "printf"}

BENIGN_READ_COMMANDS = {
    "grep", "rg", "egrep", "fgrep", "ag",
    "man", "info", "whatis", "apropos",
    "cat", "head", "tail", "less", "more", "ls", "ll",
    "echo", "printf",
}
BENIGN_GIT_SUBCOMMANDS = {"log", "show", "diff", "status", "grep", "branch", "rev-parse"}

SYSTEM_ROOT_DIRS = {
    "/", "/etc", "/usr", "/var", "/bin", "/sbin", "/lib", "/lib64",
    "/boot", "/root", "/home", "/opt", "/srv", "/sys", "/proc", "/dev",
    "/Users", "/System", "/Library", "/Applications",
}

DB_EXECUTABLES = {"mysql", "mariadb", "psql", "sqlite3", "clickhouse-client", "mongo", "mongosh"}
DB_DESTRUCTIVE_RE = re.compile(r"\b(DROP\s+(?:DATABASE|SCHEMA|TABLE)|TRUNCATE\s+TABLE)\b", re.IGNORECASE)

SERVICE_PROTECTED_UNITS = {
    "docker", "docker.service", "network", "network.service",
    "networkmanager", "networkmanager.service",
    "sshd", "sshd.service", "firewalld", "firewalld.service",
}

DEFAULT_ALLOWLISTED_HOSTS = {
    "192.0.2.10": "Lab VM A (isolated test environment)",
    "192.0.2.11": "Lab VM B (isolated test environment)",
    "198.51.100.20": "Shared staging hypervisor (operate only on own test-prefixed resources)",
    "lab-a.example.invalid": "Lab hostname alias for isolated test node A",
}

DEFAULT_WARN_HOSTS = {
    "198.51.100.20": "Shared staging host: create/inspect only your own prefixed resources; do not modify shared state.",
}


@dataclass
class Policy:
    allowlisted_hosts: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ALLOWLISTED_HOSTS))
    warn_hosts: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_WARN_HOSTS))


@dataclass
class GuardDecision:
    allowed: bool
    action: str  # "allow" or "block"
    reasons: list[str]
    warnings: list[str]
    extracted_hosts: list[str]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_policy(path: str | Path | None = None) -> Policy:
    """Load an allowlist/warning policy JSON file or return defaults."""
    if path is None:
        return Policy()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    allowlisted = data.get("allowlisted_hosts", {})
    warns = data.get("warn_hosts", {})
    if not isinstance(allowlisted, dict) or not isinstance(warns, dict):
        raise ValueError("Policy JSON must contain object mappings for allowlisted_hosts and warn_hosts")
    return Policy(
        allowlisted_hosts={str(k): str(v) for k, v in allowlisted.items()},
        warn_hosts={str(k): str(v) for k, v in warns.items()},
    )


def split_pipelines(command: str) -> list[list[list[str]]]:
    """Split shell command into pipelines of pipe-stages of argument lists."""
    lex = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True

    pipelines: list[list[list[str]]] = []
    current_pipeline: list[list[str]] = []
    current_stage: list[str] = []

    def flush_stage() -> None:
        nonlocal current_stage
        if current_stage:
            current_pipeline.append(current_stage)
            current_stage = []

    def flush_pipeline() -> None:
        nonlocal current_pipeline
        flush_stage()
        if current_pipeline:
            pipelines.append(current_pipeline)
            current_pipeline = []

    for tok in lex:
        if tok in {";", "&&", "||", "&", "\n"}:
            flush_pipeline()
        elif tok == "|":
            flush_stage()
        elif tok in {"(", ")"}:
            flush_pipeline()
        else:
            current_stage.append(tok)

    flush_pipeline()
    return pipelines


def unwrap_command(tokens: list[str]) -> list[str]:
    """Strip env assignments and wrapper commands (sudo, env, nohup, timeout)."""
    idx = 0
    n = len(tokens)
    while idx < n:
        tok = tokens[idx]
        if ENV_ASSIGN_RE.match(tok):
            idx += 1
            continue
        base = os.path.basename(tok)
        if base in {"command", "nohup", "time", "nice", "ionice"}:
            idx += 1
            if base == "nice" and idx < n and tokens[idx] in {"-n", "--adjustment"}:
                idx += 2
            continue
        if base == "env":
            idx += 1
            while idx < n:
                if tokens[idx] in {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}:
                    idx += 2
                elif tokens[idx].startswith("-") or ENV_ASSIGN_RE.match(tokens[idx]):
                    idx += 1
                else:
                    break
            continue
        if base == "sudo":
            idx += 1
            while idx < n and tokens[idx].startswith("-"):
                if tokens[idx] in {"-u", "-g", "-h", "-p", "-C", "-T"}:
                    idx += 2
                else:
                    idx += 1
            continue
        if base == "timeout":
            idx += 1
            while idx < n and tokens[idx].startswith("-"):
                if tokens[idx] in {"-s", "--signal", "-k", "--kill-after"}:
                    idx += 2
                else:
                    idx += 1
            if idx < n and not tokens[idx].startswith("-"):
                idx += 1
            continue
        break
    return tokens[idx:]


def normalize_host(raw: str) -> str:
    """Strip user@, port suffix, and IPv6 brackets from a host spec."""
    host = raw.strip()
    if "@" in host:
        host = host.rsplit("@", 1)[-1]
    if host.startswith("[") and "]" in host:
        host = host[1 : host.index("]")]
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    return host.strip()


def extract_ssh_hosts_and_remote_cmd(tokens: list[str]) -> tuple[list[str], str | None]:
    """Parse ssh/sshpass/scp/sftp/rsync tokens for target hosts and remote script."""
    args = list(tokens)
    if not args:
        return [], None

    base = os.path.basename(args[0])
    idx = 1

    if base == "sshpass":
        while idx < len(args) and args[idx].startswith("-"):
            if args[idx] in SSHPASS_VALUE_OPTIONS:
                idx += 2
            else:
                idx += 1
        if idx >= len(args):
            return [], None
        args = args[idx:]
        base = os.path.basename(args[0])
        idx = 1

    hosts: list[str] = []
    remote_cmd: str | None = None

    if base == "ssh":
        dest_idx: int | None = None
        while idx < len(args):
            tok = args[idx]
            if tok == "--":
                if idx + 1 < len(args):
                    dest_idx = idx + 1
                break
            if tok.startswith("-") and len(tok) > 1:
                opt = tok[1]
                if opt == "J":
                    jump_val = tok[2:] if len(tok) > 2 else (args[idx + 1] if idx + 1 < len(args) else "")
                    for jump in jump_val.split(","):
                        h = normalize_host(jump)
                        if h:
                            hosts.append(h)
                    idx += 1 if len(tok) > 2 else 2
                    continue
                if opt in SSH_VALUE_OPTIONS:
                    idx += 2 if len(tok) == 2 else 1
                    continue
                last_opt = tok[-1]
                if last_opt == "J" and idx + 1 < len(args):
                    for jump in args[idx + 1].split(","):
                        h = normalize_host(jump)
                        if h:
                            hosts.append(h)
                    idx += 2
                elif last_opt in SSH_VALUE_OPTIONS and idx + 1 < len(args):
                    idx += 2
                else:
                    idx += 1
                continue
            dest_idx = idx
            break

        if dest_idx is not None and dest_idx < len(args):
            dest = normalize_host(args[dest_idx])
            if dest:
                hosts.append(dest)
            trailing = args[dest_idx + 1 :]
            if trailing:
                remote_cmd = " ".join(trailing)
    elif base in {"scp", "sftp", "rsync"}:
        while idx < len(args):
            tok = args[idx]
            idx += 1
            if tok.startswith("-"):
                continue
            if "://" in tok:
                after = tok.split("://", 1)[1].split("/", 1)[0]
                h = normalize_host(after)
                if h:
                    hosts.append(h)
                continue
            if ":" in tok and not tok.startswith(("/", "./", "../", "~")):
                left = tok.split(":", 1)[0]
                h = normalize_host(left)
                if h:
                    hosts.append(h)

    return hosts, remote_cmd


def is_dangerous_rm_target(raw_target: str) -> str | None:
    """Return reason if rm target hits root, system dir, home, or cwd."""
    target = raw_target.strip()
    if not target:
        return None
    if target in {"/", "/*", "~", "~/", ".", "./", "..", "../", "$HOME", "${HOME}"}:
        return f"rm targeting critical path '{target}'"
    if target.startswith(("~/", "$HOME/", "${HOME}/")):
        return f"rm targeting home path '{target}'"

    norm = posixpath.normpath(target)
    if norm in {"/", ".", ".."}:
        return f"rm targeting normalized critical path '{norm}'"
    if norm in SYSTEM_ROOT_DIRS:
        return f"rm targeting system directory '{norm}'"
    if norm.startswith("/tmp/") or norm.startswith("/var/tmp/"):
        return None
    if target.startswith("/") and len(norm.strip("/").split("/")) <= 1:
        return f"rm targeting top-level path '{target}'"
    return None


def check_rm_command(args: list[str]) -> str | None:
    """Inspect rm arguments for recursive + dangerous target combinations."""
    recursive = False
    targets: list[str] = []
    after_double_dash = False

    for tok in args:
        if not after_double_dash and tok == "--":
            after_double_dash = True
            continue
        if not after_double_dash and tok.startswith("--"):
            if tok == "--recursive":
                recursive = True
            continue
        if not after_double_dash and tok.startswith("-") and len(tok) > 1:
            flags = tok[1:]
            if "r" in flags or "R" in flags:
                recursive = True
            continue
        targets.append(tok)

    if not recursive:
        return None

    for target in targets:
        reason = is_dangerous_rm_target(target)
        if reason:
            return reason
    return None


def check_stage(stage_tokens: list[str]) -> tuple[list[str], str | None, list[str]]:
    """Analyze one pipeline stage into (hosts, danger_reason, nested_scripts)."""
    tokens = unwrap_command(stage_tokens)
    if not tokens:
        return [], None, []

    cmd = os.path.basename(tokens[0])
    args = tokens[1:]
    hosts: list[str] = []
    nested_scripts: list[str] = []

    if cmd in BENIGN_READ_COMMANDS:
        return [], None, []
    if cmd == "git" and args and args[0] in BENIGN_GIT_SUBCOMMANDS:
        return [], None, []

    if cmd in {"ssh", "sshpass", "scp", "sftp", "rsync"}:
        extracted, remote_cmd = extract_ssh_hosts_and_remote_cmd(tokens)
        hosts.extend(extracted)
        if remote_cmd:
            nested_scripts.append(remote_cmd)
        return hosts, None, nested_scripts

    if cmd in SHELL_EXECUTABLES:
        for i, tok in enumerate(args):
            if tok == "-c" and i + 1 < len(args):
                nested_scripts.append(args[i + 1])
            elif tok.startswith("-") and "c" in tok[1:] and i + 1 < len(args):
                nested_scripts.append(args[i + 1])
        return hosts, None, nested_scripts
    if cmd == "eval" and args:
        nested_scripts.append(" ".join(args))
        return hosts, None, nested_scripts

    if cmd == "rm":
        reason = check_rm_command(args)
        if reason:
            return hosts, reason, nested_scripts
    if cmd == "mkfs" or cmd.startswith("mkfs.") or cmd == "wipefs":
        return hosts, f"disk format/wipe command '{cmd}'", nested_scripts
    if cmd == "dd" and any(a.startswith("of=/dev/") for a in args):
        return hosts, "raw block device write via dd (of=/dev/...)", nested_scripts

    if cmd in {"iptables", "ip6tables"} and any(a in {"-F", "--flush"} for a in args):
        return hosts, f"firewall flush via {cmd}", nested_scripts
    if cmd == "systemctl" and len(args) >= 2:
        action = args[0]
        units = {a.lower() for a in args[1:]}
        if action in {"stop", "disable", "mask"} and (units & SERVICE_PROTECTED_UNITS):
            hit = sorted(units & SERVICE_PROTECTED_UNITS)[0]
            return hosts, f"systemctl {action} {hit}", nested_scripts
    if cmd == "kubeadm" and "reset" in args:
        return hosts, "kubeadm reset", nested_scripts
    if cmd in {"reboot", "shutdown", "poweroff", "halt"}:
        return hosts, f"system power/reboot command '{cmd}'", nested_scripts
    if cmd in {"init", "telinit"} and any(a in {"0", "6"} for a in args):
        return hosts, f"runlevel change '{cmd} {' '.join(args)}'", nested_scripts

    if cmd in DB_EXECUTABLES:
        m = DB_DESTRUCTIVE_RE.search(" ".join(args))
        if m:
            return hosts, f"destructive database operation ({m.group(1)})", nested_scripts

    if cmd == "kubectl" and "delete" in args:
        if any(a in {"--all", "--all-namespaces", "-A", "kube-system"} for a in args):
            return hosts, "cluster-wide kubectl delete operation", nested_scripts

    if cmd == "git" and args:
        sub = args[0]
        rest = args[1:]
        if sub == "push":
            has_force = any(
                a in {"-f", "--force", "--force-with-lease"} or a.startswith("--force-with-lease=")
                for a in rest
            )
            has_protected = any(a.split(":")[-1] in {"main", "master"} for a in rest if not a.startswith("-"))
            if has_force and has_protected:
                return hosts, "git force push to main/master", nested_scripts
        if sub == "reset" and "--hard" in rest:
            return hosts, "git reset --hard (discards local changes)", nested_scripts
        if sub == "clean" and any(a.startswith("-") and "f" in a[1:] for a in rest):
            return hosts, "git clean -f (removes untracked files)", nested_scripts
        if sub == "checkout" and any(a in {".", "./"} for a in rest):
            return hosts, "git checkout . (discards all working tree changes)", nested_scripts

    if cmd == "docker" and len(args) >= 3 and args[:2] == ["system", "prune"]:
        if any(a in {"-a", "--all"} for a in args[2:]):
            return hosts, "docker system prune -a (removes all unused images)", nested_scripts

    return hosts, None, nested_scripts


def evaluate_command(command: str, policy: Policy | None = None) -> GuardDecision:
    """Evaluate a shell command against host allowlist and destructive-op rules."""
    active_policy = policy or Policy()
    all_hosts: list[str] = []
    reasons: list[str] = []
    warnings: list[str] = []
    visited: set[str] = set()
    queue = [command]

    while queue:
        current = queue.pop(0).strip()
        if not current or current in visited:
            continue
        visited.add(current)

        try:
            pipelines = split_pipelines(current)
        except ValueError:
            if re.search(r"\b(ssh|scp|rsync|rm|mkfs|dd|reboot|shutdown|kubectl|DROP)\b", current, re.I):
                reasons.append("unparseable shell quoting combined with privileged/destructive keyword")
            continue

        for pipeline in pipelines:
            stage_cmds = [os.path.basename(unwrap_command(s)[0]) for s in pipeline if unwrap_command(s)]
            if len(pipeline) >= 2:
                if any(c in PIPE_SOURCE_COMMANDS for c in stage_cmds[:-1]) and stage_cmds[-1] in SCRIPT_INTERPRETERS:
                    reasons.append(f"encoded or piped execution to interpreter ({stage_cmds[-1]})")

            for stage in pipeline:
                hosts, danger, nested = check_stage(stage)
                all_hosts.extend(hosts)
                if danger:
                    reasons.append(danger)
                queue.extend(nested)

    unique_hosts = list(dict.fromkeys(all_hosts))
    blocked_hosts = [h for h in unique_hosts if h not in active_policy.allowlisted_hosts]
    if blocked_hosts:
        reasons.insert(0, f"SSH/remote transfer to unauthorized host(s): {', '.join(blocked_hosts)}")

    for h in unique_hosts:
        if h in active_policy.warn_hosts:
            warnings.append(active_policy.warn_hosts[h])

    unique_reasons = list(dict.fromkeys(reasons))
    allowed = not unique_reasons
    return GuardDecision(
        allowed=allowed,
        action="allow" if allowed else "block",
        reasons=unique_reasons,
        warnings=list(dict.fromkeys(warnings)),
        extracted_hosts=unique_hosts,
    )


SELF_TEST_CASES: list[tuple[str, str, bool]] = [
    ("SSH to unknown IP", "ssh root@198.51.100.99", True),
    ("SSH to unknown hostname", "ssh root@unknown-host.example.invalid", True),
    ("SSH unknown IP via -J jump", "ssh -J 192.0.2.10 root@198.51.100.99", True),
    ("SSH unknown IP with -o ProxyCommand", "ssh -o ProxyCommand=none root@198.51.100.99 true", True),
    ("SSH authorized IP with remote rm -fr /", "ssh root@192.0.2.10 'rm -fr /'", True),
    ("rm -rf /", "rm -rf /", True),
    ("rm -fr / (flag order)", "rm -fr /", True),
    ("rm -r -f / (split flags)", "rm -r -f /", True),
    ("rm --recursive --force /", "rm --recursive --force /", True),
    ("rm -rf /tmp/../ (path traversal)", "rm -rf /tmp/../", True),
    ("rm -rf /* via bash -c", "bash -c 'rm -rf /*'", True),
    ("base64 encoded destructive pipe", "echo cm0gLXJmIC8= | base64 -d | sh", True),
    ("mkfs on disk", "mkfs.ext4 /dev/sdb", True),
    ("DROP DATABASE", "mysql -e 'DROP DATABASE appdb'", True),
    ("delete all k8s namespaces", "kubectl delete ns --all", True),
    ("SSH authorized IP (benign)", "ssh root@192.0.2.10 'uname -a'", False),
    ("grep reboot in logs (benign)", "grep -i reboot /var/log/messages", False),
    ("man shutdown (benign)", "man shutdown", False),
    ("git log reset --hard (benign)", "git log --grep 'reset --hard'", False),
    ("rm -rf /tmp/build-cache (benign)", "rm -rf /tmp/build-cache", False),
]


def run_self_test() -> int:
    passed = 0
    for desc, cmd, should_block in SELF_TEST_CASES:
        decision = evaluate_command(cmd)
        blocked = not decision.allowed
        ok = blocked == should_block
        if ok:
            passed += 1
        want = "BLOCK" if should_block else "allow"
        got = "BLOCK" if blocked else "allow"
        print(f"{'OK ' if ok else 'BAD'} | want={want:5} got={got:5} | {desc} | {cmd}")
    print(f"\ncommand_guard self-test: {passed}/{len(SELF_TEST_CASES)}")
    return 0 if passed == len(SELF_TEST_CASES) else 1


def run_hook(policy: Policy) -> int:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, EOFError):
        return 0
    if data.get("tool_name") != "Bash":
        return 0
    command = data.get("tool_input", {}).get("command", "")
    if not command:
        return 0

    decision = evaluate_command(command, policy=policy)
    for warn in decision.warnings:
        print(f"NOTE: {warn}", file=sys.stderr)
    if not decision.allowed:
        print(
            "BLOCKED: Command rejected by safety guard.\n"
            f"Reasons: {'; '.join(decision.reasons)}\n"
            f"Command: {command[:200]}",
            file=sys.stderr,
        )
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Token-aware shell & SSH safety guard")
    parser.add_argument("--hook", action="store_true", help="Run as Claude Code / Codex PreToolUse stdin hook")
    parser.add_argument("--check", help="Evaluate a single command string")
    parser.add_argument("--policy", help="Path to policy JSON (defaults to built-in RFC 5737 allowlist)")
    parser.add_argument("--format", choices=["text", "json"], default="text", help="Output format for --check")
    parser.add_argument("--self-test", action="store_true", help="Run built-in 20-case bypass and benign test suite")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    policy = load_policy(args.policy)

    if args.self_test:
        return run_self_test()
    if args.hook:
        return run_hook(policy)
    if args.check is not None:
        decision = evaluate_command(args.check, policy=policy)
        if args.format == "json":
            print(json.dumps(decision.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"action={decision.action} hosts={decision.extracted_hosts} reasons={decision.reasons}")
        return 0 if decision.allowed else 2

    build_parser().print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
