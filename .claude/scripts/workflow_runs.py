#!/usr/bin/env python3
"""读 /pipeline 工作流的运行记录，只读。用途见 pipeline SKILL「核对实际模型」「卡死与续跑」。

运行记录在 ~/.claude/projects/<项目>/<会话>/subagents/workflows/<runId>/：
journal.jsonl 记每个 Agent 的 agentId、label、phase 和返回；agent-<id>.jsonl 是各 Agent 的完整对话，
其中 assistant 消息的 message.model 是实际用的模型。meta.json 里的 pickedEffortModel 不是实际模型，不用。

用法:
  python -X utf8 workflow_runs.py locate <runId>
      找出这个 run 的记录目录（可能在旧会话里）。
  python -X utf8 workflow_runs.py adopt <runId> [--session <新会话目录>]
      新会话里续跑找不到 journal 时，把旧会话的记录目录复制到当前会话下。不给 --session 时，
      当前会话取同一项目目录下最近写过对话记录的那个。已存在不覆盖。
  python -X utf8 workflow_runs.py models <runId 或目录> [--workflow .claude/workflows/pipeline.js] [--models JSON]
      每个 Agent 实际用的模型和 MODELS 对比；统计中断（<synthetic>）、API 报错、失败的工具调用、轮数。
      有不一致时退出码为 1。这次运行传过 args.models 的，把同一个 JSON 传给 --models。
  python -X utf8 workflow_runs.py usage <runId 或目录>
      这次运行各阶段用了多少 token：Agent 数、输出、没进缓存的输入、写缓存、读缓存，和每个 Agent 的平均数。
  python -X utf8 workflow_runs.py estimate [--digest N] [--ingest N] [--build N] [--from <runId 或目录>...] [--last 5]
      开跑前估 token：拿以前运行里同一阶段每个 Agent 的平均用量，乘这次要派的 Agent 数。
      --digest 是待 digest 的素材份数（pipeline_prep.py scan 的 count），--ingest 是整理稿份数，--build 是地图张数。
      不给 --from 时取本机最近 --last 次运行。以前没跑过这个阶段的，写 null，不猜。
  python -X utf8 workflow_runs.py watch <runId 或目录> [--stall 15] [--interval 60] [--once]
      盯着正在跑的 Agent：有 Agent 超过 --stall 分钟没有新记录，或最近一条是 429 / 5xx 报错，就打印一行并退出 2；
      没有在跑的 Agent、journal 也连续三次不再变化时退出 0。--once 只看一次，打印快照。
"""

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = Path.home() / ".claude" / "projects"


def locate(run_id, projects=PROJECTS):
    return sorted(projects.glob(f"*/*/subagents/workflows/{run_id}"))


def resolve(target, projects=PROJECTS):
    path = Path(target)
    if path.is_dir():
        return path
    found = locate(target, projects)
    if not found:
        raise ValueError(f"找不到运行记录: {target}")
    return max(found, key=lambda p: (p / "journal.jsonl").stat().st_mtime if (p / "journal.jsonl").is_file() else 0)


def records(path):
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # 正在写的最后一行可能不完整
    return out


def journal(run_dir):
    """返回 {agentId: {label, phase, done, superseded}}。

    续跑（resumeFromRunId）时，上次中断的 Agent 在 journal 里只有 started、没有结果，续跑又为同一个 label
    开一个新 agentId。同一 label、同一 phase 有更晚的 started 时，较早那个没做完的记 superseded：
    它已被续跑接替，不再算“在跑”。
    """
    agents, latest, seq = {}, {}, 0
    for event in records(run_dir / "journal.jsonl"):
        aid = event.get("agentId")
        if not aid:
            continue
        info = agents.setdefault(aid, {"label": "", "phase": "", "done": False, "superseded": False})
        if event.get("type") == "started":
            info.update(label=event.get("label", ""), phase=event.get("phase", ""))
            seq += 1
            latest[(info["label"], info["phase"])] = (seq, aid)
        elif event.get("type") in ("result", "error", "skipped", "failed"):
            info["done"] = True
    for aid, info in agents.items():
        newest = latest.get((info["label"], info["phase"]))
        if info["label"] and newest and newest[1] != aid and not info["done"]:
            info["superseded"] = True
    return agents


def workflow_config(workflow):
    """从 pipeline.js 读 MODELS 和 PHASE_KEY，和 test_pipeline_models.py 用同一种写法。"""
    text = Path(workflow).read_text(encoding="utf-8")
    block = re.search(r"const MODELS = \{(.*?)\n\}", text, re.S).group(1)
    models = {k: m for k, m, _ in re.findall(r"(\w+): \{ model: '(\w+)', effort: '(\w+)' \}", block)}
    phase_block = re.search(r"const PHASE_KEY = \{(.*?)\n\}", text, re.S)
    phases = dict(re.findall(r"'?([^\s:',]+)'?: '(\w+)'", phase_block.group(1))) if phase_block else {}
    return models, phases


def agent_stats(path):
    stats = {"models": set(), "interrupted": 0, "api_errors": {}, "tool_errors": 0, "turns": 0, "last": None}
    for r in records(path):
        stats["last"] = r.get("timestamp") or stats["last"]
        message = r.get("message") or {}
        if r.get("type") == "assistant":
            model = message.get("model")
            if model == "<synthetic>":
                stats["interrupted"] += 1
            elif model:
                stats["models"].add(model)
                stats["turns"] += 1
            if r.get("isApiErrorMessage"):
                code = str(r.get("apiErrorStatus", "?"))
                stats["api_errors"][code] = stats["api_errors"].get(code, 0) + 1
        elif r.get("type") == "user" and isinstance(message.get("content"), list):
            stats["tool_errors"] += sum(1 for c in message["content"]
                                        if isinstance(c, dict) and c.get("type") == "tool_result" and c.get("is_error"))
    return stats


def models(run_dir, workflow, override=None):
    """返回 {agents, mismatches, interrupted, api_errors, by_phase}。override 是这次运行传的 args.models。"""
    expected, phase_key = workflow_config(workflow)
    for key, value in (override or {}).items():
        if key not in expected:
            raise ValueError(f"--models 里的 {key} 不是 MODELS 的步骤")
        expected[key] = (value or {}).get("model", expected[key])
    agents = journal(run_dir)
    mismatches, interrupted, api_errors, by_phase = [], [], {}, {}
    for aid, info in sorted(agents.items()):
        s = agent_stats(run_dir / f"agent-{aid}.jsonl")
        key = phase_key.get(info["phase"])
        want = expected.get(key)
        wrong = sorted(m for m in s["models"] if want and want not in m)
        if wrong or (want and not s["models"] and s["turns"]):
            mismatches.append({"agent": info["label"], "phase": info["phase"], "expected": want, "actual": wrong})
        if not key:
            mismatches.append({"agent": info["label"], "phase": info["phase"], "expected": None,
                               "actual": sorted(s["models"]), "note": "PHASE_KEY 里没有这个 phase"})
        if s["interrupted"]:
            interrupted.append(info["label"])
        for code, n in s["api_errors"].items():
            api_errors[code] = api_errors.get(code, 0) + n
        p = by_phase.setdefault(info["phase"], {"agents": 0, "turns": 0, "tool_errors": 0, "models": set()})
        p["agents"] += 1
        p["turns"] += s["turns"]
        p["tool_errors"] += s["tool_errors"]
        p["models"] |= s["models"]
    for p in by_phase.values():
        p["models"] = sorted(p["models"])
    return {"run": run_dir.name, "agents": len(agents), "mismatches": mismatches, "interrupted": interrupted,
            "api_errors": api_errors, "by_phase": by_phase}


USAGE_FIELDS = {"output": "output_tokens", "input": "input_tokens",
                "cache_write": "cache_creation_input_tokens", "cache_read": "cache_read_input_tokens"}
# estimate 的参数 → 工作流里一份一个 Agent 的阶段
PER_ITEM_PHASES = {"digest": "Digest", "ingest": "Ingest", "build": "建图"}


def agent_usage(path):
    """一个 Agent 的 token 用量。同一条回复在记录里按内容块拆成几行，用量相同，按 message.id 只算一次。"""
    total, seen = dict.fromkeys(USAGE_FIELDS, 0), set()
    for r in records(path):
        message = r.get("message") or {}
        usage = message.get("usage")
        if r.get("type") != "assistant" or not isinstance(usage, dict) or message.get("model") == "<synthetic>":
            continue
        mid = message.get("id")
        if mid:
            if mid in seen:
                continue
            seen.add(mid)
        for name, field in USAGE_FIELDS.items():
            total[name] += int(usage.get(field) or 0)
    return total


def usage(run_dir):
    """返回 {run, total, by_phase: {阶段: {agents, output, input, cache_write, cache_read, per_agent}}}。

    被续跑接替的 Agent 也算进去：它们的 token 已经花了。per_agent 是这一阶段每个 Agent 的平均数。
    """
    by_phase, total = {}, dict.fromkeys(USAGE_FIELDS, 0)
    for aid, info in sorted(journal(run_dir).items()):
        u = agent_usage(run_dir / f"agent-{aid}.jsonl")
        p = by_phase.setdefault(info["phase"], {"agents": 0, **dict.fromkeys(USAGE_FIELDS, 0)})
        p["agents"] += 1
        for name in USAGE_FIELDS:
            p[name] += u[name]
            total[name] += u[name]
    for p in by_phase.values():
        p["per_agent"] = {name: round(p[name] / p["agents"]) for name in USAGE_FIELDS}
    return {"run": run_dir.name, "total": total, "by_phase": by_phase}


def recent_runs(last, projects=PROJECTS):
    runs = [p for p in projects.glob("*/*/subagents/workflows/*") if (p / "journal.jsonl").is_file()]
    return sorted(runs, key=lambda p: (p / "journal.jsonl").stat().st_mtime)[-last:]


def estimate(counts, run_dirs):
    """返回 {based_on, phases: {digest|ingest|build: {count, sample_agents, per_agent, total}}, total, note}。

    counts 是 {digest, ingest, build} 各要派几个 Agent。per_agent 取 run_dirs 里同一阶段全部 Agent 的平均；
    一个样本都没有时 per_agent、total 是 null。只估一份一个 Agent 的三个阶段，扫描、收尾、提案、落位、回填不在内。
    """
    pooled = {}
    for d in run_dirs:
        for phase, p in usage(d)["by_phase"].items():
            acc = pooled.setdefault(phase, {"agents": 0, **dict.fromkeys(USAGE_FIELDS, 0)})
            acc["agents"] += p["agents"]
            for name in USAGE_FIELDS:
                acc[name] += p[name]
    phases, grand, missing = {}, dict.fromkeys(USAGE_FIELDS, 0), []
    for key, phase in PER_ITEM_PHASES.items():
        count = counts.get(key) or 0
        if not count:
            continue
        acc = pooled.get(phase)
        if not acc or not acc["agents"]:
            phases[key] = {"count": count, "sample_agents": 0, "per_agent": None, "total": None}
            missing.append(key)
            continue
        per = {name: round(acc[name] / acc["agents"]) for name in USAGE_FIELDS}
        tot = {name: per[name] * count for name in USAGE_FIELDS}
        phases[key] = {"count": count, "sample_agents": acc["agents"], "per_agent": per, "total": tot}
        for name in USAGE_FIELDS:
            grand[name] += tot[name]
    note = "只估 digest、ingest、建图三个一份一个 Agent 的阶段；样本换了模型档位或素材长短差得多时，数字只能当量级看。"
    if missing:
        note += "没有样本、估不出的阶段：" + "、".join(missing) + "。"
    return {"based_on": [d.name for d in run_dirs], "phases": phases, "total": grand, "note": note}


def snapshot(run_dir, stall_minutes, now=None):
    """返回 {running: [...], stalled: [...], rate_limited: [...]}。"""
    now = now or time.time()
    running, stalled, limited = [], [], []
    for aid, info in journal(run_dir).items():
        if info["done"] or info["superseded"]:
            continue
        path = run_dir / f"agent-{aid}.jsonl"
        idle = (now - path.stat().st_mtime) / 60 if path.is_file() else 0
        item = {"agent": info["label"], "phase": info["phase"], "idle_minutes": round(idle, 1)}
        running.append(item)
        if idle >= stall_minutes:
            stalled.append(item)
        tail = records(path)[-3:]
        if any(r.get("isApiErrorMessage") and str(r.get("apiErrorStatus", "")).startswith(("429", "5")) for r in tail):
            limited.append(item)
    return {"running": running, "stalled": stalled, "rate_limited": limited}


def watch(run_dir, stall, interval, once):
    quiet, last_size = 0, -1
    while True:
        snap = snapshot(run_dir, stall)
        if once:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
            return 0
        if snap["stalled"] or snap["rate_limited"]:
            kind = "限流或服务端报错" if snap["rate_limited"] else f"超过 {stall} 分钟没有新记录"
            who = "、".join(i["agent"] for i in (snap["rate_limited"] or snap["stalled"]))
            print(f"工作流可能卡住：{who} {kind}。记录目录 {run_dir}")
            return 2
        size = (run_dir / "journal.jsonl").stat().st_size if (run_dir / "journal.jsonl").is_file() else 0
        quiet = quiet + 1 if not snap["running"] and size == last_size else 0
        if quiet >= 3:
            print("没有在跑的 Agent，journal 也不再变化")
            return 0
        last_size = size
        time.sleep(interval)


def newest_session(project):
    """同一项目目录下最近写过对话记录的会话目录，就是当前会话。"""
    transcripts = sorted(project.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    if not transcripts:
        raise ValueError(f"{project} 下没有会话记录，用 --session 指定")
    return project / transcripts[-1].stem


def adopt(run_id, session=None, projects=PROJECTS):
    src = resolve(run_id, projects)
    session = Path(session) if session else newest_session(src.parents[3])
    dest = session / "subagents" / "workflows" / run_id
    if dest.exists():
        return {"copied": False, "path": dest.as_posix(), "note": "目标已存在，没有覆盖"}
    shutil.copytree(src, dest)
    return {"copied": True, "from": src.as_posix(), "path": dest.as_posix()}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("locate").add_argument("run")
    a = sub.add_parser("adopt")
    a.add_argument("run")
    a.add_argument("--session")
    m = sub.add_parser("models")
    m.add_argument("run")
    m.add_argument("--workflow", default=str(ROOT / ".claude/workflows/pipeline.js"))
    m.add_argument("--models", help="这次运行传的 args.models，JSON")
    sub.add_parser("usage").add_argument("run")
    e = sub.add_parser("estimate")
    for key in PER_ITEM_PHASES:
        e.add_argument(f"--{key}", type=int, default=0)
    e.add_argument("--from", dest="runs", nargs="*", default=[])
    e.add_argument("--last", type=int, default=5)
    w = sub.add_parser("watch")
    w.add_argument("run")
    w.add_argument("--stall", type=float, default=15)
    w.add_argument("--interval", type=float, default=60)
    w.add_argument("--once", action="store_true")
    args = parser.parse_args()
    try:
        if args.cmd == "locate":
            print(json.dumps([p.as_posix() for p in locate(args.run)], ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "adopt":
            print(json.dumps(adopt(args.run, args.session), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "estimate":
            run_dirs = [resolve(r) for r in args.runs] if args.runs else recent_runs(args.last)
            counts = {key: getattr(args, key) for key in PER_ITEM_PHASES}
            print(json.dumps(estimate(counts, run_dirs), ensure_ascii=False, indent=2))
            return 0
        run_dir = resolve(args.run)
        if args.cmd == "usage":
            print(json.dumps(usage(run_dir), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "models":
            result = models(run_dir, args.workflow, json.loads(args.models) if args.models else None)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1 if result["mismatches"] else 0
        return watch(run_dir, args.stall, args.interval, args.once)
    except (OSError, ValueError, AttributeError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
