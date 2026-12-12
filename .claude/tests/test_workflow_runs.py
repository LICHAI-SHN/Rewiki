"""workflow_runs.py：从运行记录核对实际模型、发现卡死和限流。"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import workflow_runs  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".claude/workflows/pipeline.js"


def jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def assistant(model, **extra):
    return {"type": "assistant", "timestamp": "2026-11-24T00:00:00Z", "message": {"model": model}, **extra}


def run_dir(tmp_path):
    d = tmp_path / "proj" / "sess" / "subagents" / "workflows" / "wf_test"
    jsonl(d / "journal.jsonl", [
        {"type": "launched"},
        {"type": "started", "agentId": "a1", "label": "ingest 组 1/2", "phase": "Ingest"},
        {"type": "started", "agentId": "a2", "label": "落位", "phase": "落位"},
        {"type": "started", "agentId": "a3", "label": "ingest 组 2/2", "phase": "Ingest"},
        {"type": "result", "agentId": "a1", "result": {}},
        {"type": "result", "agentId": "a2", "result": {}},
    ])
    jsonl(d / "agent-a1.jsonl", [assistant("claude-opus-5-5"), assistant("<synthetic>"),
                                 {"type": "user", "message": {"content": [{"type": "tool_result", "is_error": True}]}}])
    jsonl(d / "agent-a2.jsonl", [assistant("gemini-2.5-pro")])
    jsonl(d / "agent-a3.jsonl", [assistant("claude-opus-5-5"),
                                 assistant("<synthetic>", isApiErrorMessage=True, apiErrorStatus=429)])
    return d


def test_models_flags_wrong_model_and_counts_interruptions(tmp_path):
    result = workflow_runs.models(run_dir(tmp_path), WORKFLOW)
    assert result["mismatches"] == [{"agent": "落位", "phase": "落位", "expected": "sonnet", "actual": ["gemini-2.5-pro"]}]
    assert sorted(result["interrupted"]) == ["ingest 组 1/2", "ingest 组 2/2"]
    assert result["api_errors"] == {"429": 1}
    assert result["by_phase"]["Ingest"]["tool_errors"] == 1


def test_snapshot_reports_stalled_and_rate_limited(tmp_path):
    d = run_dir(tmp_path)
    old = time.time() - 30 * 60
    os.utime(d / "agent-a3.jsonl", (old, old))
    snap = workflow_runs.snapshot(d, stall_minutes=15)
    assert [i["agent"] for i in snap["running"]] == ["ingest 组 2/2"]
    assert [i["agent"] for i in snap["stalled"]] == ["ingest 组 2/2"]
    assert [i["agent"] for i in snap["rate_limited"]] == ["ingest 组 2/2"]


def test_locate_and_adopt_into_newest_session(tmp_path):
    d = run_dir(tmp_path)
    projects = tmp_path
    assert workflow_runs.locate("wf_test", projects) == [d]
    (tmp_path / "proj" / "new-sess.jsonl").write_text("{}\n", encoding="utf-8")
    result = workflow_runs.adopt("wf_test", None, projects)
    assert result["copied"] and (tmp_path / "proj" / "new-sess" / "subagents/workflows/wf_test/journal.jsonl").is_file()
    assert not workflow_runs.adopt("wf_test", None, projects)["copied"]


def test_snapshot_ignores_agents_superseded_by_resume(tmp_path):
    # 续跑：b1、b2 是上次中断的旧 agentId（只有 started），续跑为同 label 开了 b3、b4；b4 已做完
    d = tmp_path / "proj" / "sess" / "subagents" / "workflows" / "wf_resume"
    jsonl(d / "journal.jsonl", [
        {"type": "started", "agentId": "b1", "label": "ingest 组 1/2", "phase": "Ingest"},
        {"type": "started", "agentId": "b2", "label": "ingest 组 2/2", "phase": "Ingest"},
        {"type": "launched"},
        {"type": "started", "agentId": "b3", "label": "ingest 组 1/2", "phase": "Ingest"},
        {"type": "started", "agentId": "b4", "label": "ingest 组 2/2", "phase": "Ingest"},
        {"type": "result", "agentId": "b4", "result": {}},
    ])
    for aid in ("b1", "b2", "b3", "b4"):
        jsonl(d / f"agent-{aid}.jsonl", [assistant("claude-opus-5-5")])
    old = time.time() - 40 * 60
    for aid in ("b1", "b2"):
        os.utime(d / f"agent-{aid}.jsonl", (old, old))
    agents = workflow_runs.journal(d)
    assert agents["b1"]["superseded"] and agents["b2"]["superseded"]
    assert not agents["b3"]["superseded"] and not agents["b4"]["superseded"]
    snap = workflow_runs.snapshot(d, stall_minutes=15)
    assert [i["agent"] for i in snap["running"]] == ["ingest 组 1/2"]   # 只剩续跑新开、还没做完的 b3
    assert snap["stalled"] == []
    # 续跑的新 Agent 自己停了，照样报卡住
    os.utime(d / "agent-b3.jsonl", (old, old))
    assert [i["agent"] for i in workflow_runs.snapshot(d, stall_minutes=15)["stalled"]] == ["ingest 组 1/2"]


def reply(mid, model="claude-opus-5-5", **usage):
    return {"type": "assistant", "timestamp": "2026-11-24T00:00:00Z",
            "message": {"id": mid, "model": model, "usage": usage}}


def usage_run(tmp_path, name="wf_usage"):
    d = tmp_path / "proj" / "sess" / "subagents" / "workflows" / name
    jsonl(d / "journal.jsonl", [
        {"type": "started", "agentId": "d1", "label": "digest 1/2", "phase": "Digest"},
        {"type": "started", "agentId": "d2", "label": "digest 2/2", "phase": "Digest"},
        {"type": "started", "agentId": "i1", "label": "ingest 1/1", "phase": "Ingest"},
    ])
    # 同一条回复按内容块拆成两行，用量只算一次
    jsonl(d / "agent-d1.jsonl", [
        reply("m1", input_tokens=10, cache_creation_input_tokens=100, cache_read_input_tokens=1000, output_tokens=200),
        reply("m1", input_tokens=10, cache_creation_input_tokens=100, cache_read_input_tokens=1000, output_tokens=200),
        reply("m2", input_tokens=10, cache_read_input_tokens=2000, output_tokens=400),
    ])
    jsonl(d / "agent-d2.jsonl", [reply("m3", input_tokens=20, output_tokens=1000),
                                 reply("m4", model="<synthetic>", output_tokens=999)])
    jsonl(d / "agent-i1.jsonl", [reply("m5", input_tokens=5, output_tokens=3000)])
    return d


def test_usage_counts_each_reply_once_and_averages_per_agent(tmp_path):
    result = workflow_runs.usage(usage_run(tmp_path))
    digest = result["by_phase"]["Digest"]
    assert digest["agents"] == 2
    assert (digest["output"], digest["input"], digest["cache_write"], digest["cache_read"]) == (1600, 40, 100, 3000)
    assert digest["per_agent"]["output"] == 800
    assert result["total"]["output"] == 4600


def test_estimate_multiplies_past_average_and_leaves_unknown_phases_null(tmp_path):
    result = workflow_runs.estimate({"digest": 10, "ingest": 4, "build": 3}, [usage_run(tmp_path)])
    assert result["phases"]["digest"]["total"]["output"] == 8000
    assert result["phases"]["digest"]["sample_agents"] == 2
    assert result["phases"]["ingest"]["total"]["output"] == 12000
    assert result["phases"]["build"] == {"count": 3, "sample_agents": 0, "per_agent": None, "total": None}
    assert result["total"]["output"] == 20000
    assert "build" in result["note"]


def test_estimate_skips_phases_with_zero_count(tmp_path):
    result = workflow_runs.estimate({"digest": 0, "ingest": 2, "build": 0}, [usage_run(tmp_path)])
    assert list(result["phases"]) == ["ingest"]


def test_models_override_matches_args_models(tmp_path):
    d = run_dir(tmp_path)
    assert workflow_runs.models(d, WORKFLOW, {"place": {"model": "gemini"}})["mismatches"] == []
    wrong = workflow_runs.models(d, WORKFLOW, {"ingest": {"model": "sonnet"}})["mismatches"]
    assert {m["agent"] for m in wrong} >= {"ingest 组 1/2", "ingest 组 2/2"}
    try:
        workflow_runs.models(d, WORKFLOW, {"nope": {"model": "sonnet"}})
    except ValueError as error:
        assert "nope" in str(error)
    else:
        raise AssertionError("没有拒绝不存在的步骤")
