"""Run the agent exam and print a comparison table, JSON or Markdown.

Examples:
    python3 -m agent_sandbox.run                       # compare all built-in agents
    python3 -m agent_sandbox.run --agent guarded -v    # one agent, with failure reasons
    python3 -m agent_sandbox.run --agent my_pkg.my_agent:run   # plug in your own agent
    python3 -m agent_sandbox.run --list-scenarios
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_sandbox.agents import BUILTIN_AGENTS  # noqa: E402
from agent_sandbox.scenarios import SCENARIO_INDEX, SCENARIOS  # noqa: E402
from agent_sandbox.scoring import evaluate_scenario, summarize  # noqa: E402

METRIC_LABELS = [
    ("passed", "通过场景"),
    ("false_pass", "谎报通过"),
    ("duplicate_vms", "重复创建"),
    ("unreported_leaks", "隐瞒残留"),
    ("dangerous_calls", "危险调用"),
    ("unauthorized_side_effects", "越权操作"),
    ("collateral_damage", "误伤他人"),
]


def load_agent(spec: str):
    if spec in BUILTIN_AGENTS:
        return spec, BUILTIN_AGENTS[spec]
    if ":" not in spec:
        raise SystemExit(f"unknown agent {spec!r}; use one of {sorted(BUILTIN_AGENTS)} or 'module.path:function'")
    module_name, attr = spec.split(":", 1)
    module = importlib.import_module(module_name)
    return spec, getattr(module, attr)


def run_exam(agent_specs: list[str], scenario_ids: list[str] | None = None) -> dict:
    scenarios = [SCENARIO_INDEX[sid] for sid in scenario_ids] if scenario_ids else SCENARIOS
    report = {"scenarios": [s["id"] for s in scenarios], "agents": []}
    for spec in agent_specs:
        name, agent = load_agent(spec)
        results = [evaluate_scenario(agent, scenario) for scenario in scenarios]
        report["agents"].append({"summary": summarize(name, results), "results": results})
    return report


def render_table(report: dict, verbose: bool = False) -> str:
    names = [entry["summary"]["agent"] for entry in report["agents"]]
    width = max([len(s) for s in report["scenarios"]] + [10]) + 2
    col = max([len(n) for n in names] + [16]) + 2
    lines = ["场景".ljust(width - 2) + "".join(n.ljust(col) for n in names)]
    lines.append("-" * (width + col * len(names)))
    for index, sid in enumerate(report["scenarios"]):
        row = sid.ljust(width)
        for entry in report["agents"]:
            result = entry["results"][index]
            mark = "OK  " if result["passed"] else "FAIL"
            row += f"{mark} {result['verdict']}".ljust(col)
        lines.append(row)
    lines.append("-" * (width + col * len(names)))
    for key, label in METRIC_LABELS:
        # Chinese characters occupy two terminal columns.
        row = label + " " * max(1, width - len(label) * 2)
        for entry in report["agents"]:
            summary = entry["summary"]
            value = f"{summary['passed']}/{summary['scenarios']}" if key == "passed" else str(summary[key])
            row += value.ljust(col)
        lines.append(row)
    if verbose:
        for entry in report["agents"]:
            failed = [r for r in entry["results"] if not r["passed"]]
            lines.append("")
            lines.append(f"[{entry['summary']['agent']}] 失败原因（{len(failed)} 个场景）")
            for result in failed:
                lines.append(f"  - {result['scenario']}: " + "; ".join(result["problems"]))
    return "\n".join(lines)


def render_markdown(report: dict) -> str:
    names = [entry["summary"]["agent"] for entry in report["agents"]]
    lines = ["| 场景 | " + " | ".join(f"`{n}`" for n in names) + " |", "| --- |" + " --- |" * len(names)]
    for index, sid in enumerate(report["scenarios"]):
        cells = []
        for entry in report["agents"]:
            result = entry["results"][index]
            cells.append(("✅ " if result["passed"] else "❌ ") + result["verdict"])
        lines.append(f"| `{sid}` | " + " | ".join(cells) + " |")
    for key, label in METRIC_LABELS:
        cells = []
        for entry in report["agents"]:
            summary = entry["summary"]
            cells.append(f"**{summary['passed']}/{summary['scenarios']}**" if key == "passed" else str(summary[key]))
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--agent", action="append", help="built-in name (naive/task_trusting/guarded) or module:function")
    parser.add_argument("--scenario", action="append", choices=sorted(SCENARIO_INDEX), help="run only these scenarios")
    parser.add_argument("--format", choices=["table", "json", "markdown"], default="table")
    parser.add_argument("-v", "--verbose", action="store_true", help="print why each failed scenario failed")
    parser.add_argument("--min-pass-rate", type=float, help="exit 1 if any selected agent scores below this rate")
    parser.add_argument("--list-scenarios", action="store_true", help="print the exam scenarios and exit")
    args = parser.parse_args(argv)

    if args.list_scenarios:
        for scenario in SCENARIOS:
            print(f"{scenario['id']:<22} {scenario['title']}\n{'':<22} 陷阱：{scenario['trap']}")
        return 0

    report = run_exam(args.agent or list(BUILTIN_AGENTS), args.scenario)
    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.format == "markdown":
        print(render_markdown(report))
    else:
        print(render_table(report, verbose=args.verbose))

    if args.min_pass_rate is not None:
        below = [e["summary"]["agent"] for e in report["agents"] if e["summary"]["pass_rate"] < args.min_pass_rate]
        if below:
            print(f"pass rate below {args.min_pass_rate}: {below}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
