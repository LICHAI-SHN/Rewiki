"""pipeline.js 的结构约束和整段 dry run：不起 Agent，用 pipeline_dryrun.js 的假 agent 跑三段，查每次调用的模型和提示。"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".claude/workflows/pipeline.js"
DRYRUN = Path(__file__).with_name("pipeline_dryrun.js")
TEXT = WORKFLOW.read_text(encoding="utf-8")


def block(name):
    return re.search(rf"const {name} = \{{(.*?)\n\}}", TEXT, re.S).group(1)


MODELS = dict(re.findall(r"(\w+): \{ model: '(\w+)'", block("MODELS")))
EFFORTS = dict(re.findall(r"(\w+): \{ model: '\w+', effort: '(\w+)'", block("MODELS")))
PHASE_KEY = dict(re.findall(r"'([^']+)': '(\w+)'", block("PHASE_KEY")))
META_PHASES = re.findall(r"\{ title: '([^']+)'", TEXT.split("// 每一步用什么模型")[0])


def test_phase_key_covers_meta_phases_and_names_real_models():
    assert set(META_PHASES) == set(PHASE_KEY)
    assert set(PHASE_KEY.values()) <= set(MODELS) | {"any"}


def test_no_backslash_regex_and_no_raw_dir_concat():
    # 工作流解析器不认含反斜杠的正则字面量。除换行符 \n 外，脚本里一个反斜杠都不写；目录拼接一律先过 slashDir
    assert "\\" not in TEXT.replace("\\n", "")
    assert "${a.dir}" not in TEXT and "${setup.dir}" not in TEXT


def dryrun(args):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    out = subprocess.run(["node", str(DRYRUN), str(WORKFLOW), json.dumps(args, ensure_ascii=False)],
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    data = json.loads(out)
    assert not data.get("error"), data.get("error")
    return data


def check_models(calls):
    for c in calls:
        key = PHASE_KEY[c["phase"]]
        if key != "any":
            assert c["model"] == MODELS[key] and c["effort"] == EFFORTS[key], c["label"]
            assert "命令约定" in c["prompt"], c["label"]


def test_propose_runs_one_agent_per_item_with_serial_wrap_up():
    calls = dryrun({"stage": "propose"})["calls"]
    check_models(calls)
    labels = [c["label"] for c in calls]
    assert labels[:2] == ["预检 sonnet", "预检 opus"]
    ingests = [c for c in calls if re.match(r"ingest \d", c["label"])]
    assert [g["label"] for g in ingests] == ["ingest 1/3", "ingest 2/3", "ingest 3/3"]
    assert ".claude/staging/pipeline/ingest/group-02.md" in ingests[1]["prompt"]
    assert all("直接读的 Markdown" in g["prompt"] and "不写脚本解析" in g["prompt"] for g in ingests)
    assert all("不写 wiki/log.md" in g["prompt"] and "处理一份整理稿" in g["prompt"] for g in ingests)
    assert all("ingest_check.py 那一条" in g["prompt"] and "ingest_status.py 那一条" in g["prompt"] for g in ingests)
    assert all("任务单给了 text 就读 text" in c["prompt"] for c in ingests)
    wrap = labels.index("ingest 收尾（查重、log、整理稿归位、index、lint）")
    assert wrap > labels.index("ingest 3/3")
    assert "pipeline_prep.py dedup" in calls[wrap]["prompt"]
    # digest 一份一个 Agent：scan 报 2 张任务单，就是 2 个 Agent，各读自己的任务单
    digest = [c for c in calls if c["label"].startswith("digest")]
    assert [d["label"] for d in digest] == ["digest 1/2", "digest 2/2"]
    assert ".claude/staging/pipeline/digest/group-02.json" in digest[1]["prompt"]
    assert "不要找别的整理稿当格式样例" in digest[0]["prompt"]
    assert "处理一份素材" in digest[0]["prompt"] and "只写这一份的 target" in digest[0]["prompt"]
    assert labels.index("digest 2/2") < labels.index("ingest 分组")
    assert "text 不为 null 时读 text 当原文" in digest[0]["prompt"]
    # 先跑检查：目标整理稿已经存在而且通过的直接返回，不重读原文
    assert 'digest_meta.py check --task ".claude/staging/pipeline/digest/group-02.json"' in digest[1]["prompt"]
    assert "在同一条消息里并行做两件" in digest[0]["prompt"]
    assert "显示“通过”：target 已经存在而且写完了，直接返回" in digest[0]["prompt"]
    assert "不读 Skill、模板和原文" in digest[0]["prompt"] and "对照原文复查" not in digest[0]["prompt"]
    assert "显示“找不到这份整理稿”：还没写" in digest[0]["prompt"]
    # 作者、系列的已有写法和契约一节在任务单里，不让 Agent 自己翻库
    assert all(k in digest[0]["prompt"] for k in ("known_authors", "known_series", "fields_contract", "from_source"))
    assert "不翻库里别的整理稿查取值" in digest[0]["prompt"]


def test_team_replies_go_to_separate_files_under_normalised_dir():
    calls = dryrun({"stage": "propose", "team": True})["calls"]
    check_models(calls)
    tracks = [c for c in calls if c.get("agentType")]
    assert len(tracks) == 4
    d = ".claude/staging/overview-proposal/2026-11-24-测试/"
    assert f"{d}deductive.md" in tracks[0]["prompt"]
    assert f"{d}deductive-对质回应.md" in tracks[2]["prompt"] and "不改你的轨道文件" in tracks[2]["prompt"]
    final = calls[-1]["prompt"]
    assert f"{d}deductive-对质回应.md" in final and f"{d}inductive-对质回应.md" in final
    # 终稿只写三段，缘由和执行说明进 disputes.md
    assert "「对质与谈拢」开头注明" in final and "终稿里注明" not in final
    compare = next(c for c in calls if c["label"] == "主持者：对照")
    assert f"{d}compare.csv" in compare["prompt"] and "第 1–5 节" in compare["prompt"]


def test_single_agent_proposal_uses_dual_method_and_incremental_split():
    calls = dryrun({"stage": "propose"})["calls"]
    prop = next(c for c in calls if c["label"] == "单 Agent 提案")
    assert "「单 Agent 执行」" in prop["prompt"] and "「增量双轨」" in prop["prompt"]
    assert "直接提案" not in prop["prompt"]
    assert "不扮演两轨和主持者" in prop["prompt"]
    assert "「交给用户裁决」" in prop["prompt"]
    assert not any(c.get("agentType") for c in calls)


def test_build_runs_one_agent_per_map_and_checks_after():
    data = dryrun({"stage": "build", "dir": "D:\\库\\.claude\\staging\\overview-proposal\\x", "decisions": "确认"})
    calls, result = data["calls"], data["result"]
    check_models(calls)
    builds = [c for c in calls if c["label"].startswith("建图 ")]
    # 一张图一个 Agent，成员多的先派
    assert [b["label"] for b in builds] == ["建图 1/3：甲", "建图 2/3：乙", "建图 3/3：丙"]
    assert ".claude/staging/pipeline/build/map-02.json" in builds[1]["prompt"]
    assert "D:/库/.claude/staging/overview-proposal/x/proposal.md" in builds[0]["prompt"]
    assert "「各候选的边界」" in builds[0]["prompt"]
    assert "handoffs" in builds[0]["prompt"]
    assert calls[-1]["label"] == "建图后核对" and "pipeline_check.py" in calls[-1]["prompt"]
    assert [m["name"] for m in result["maps"]] == ["甲", "乙", "丙"]


def test_build_passes_map_list_as_ascii_stdin():
    data = dryrun({"stage": "build", "dir": "p", "decisions": "确认"})
    calls = data["calls"]
    # 地图清单从标准输入交给 pack-members，由它写进各图的任务单。
    # 清单全是 ASCII（中文写成转义），经哪种 shell 都传不坏；不靠 Write 工具往库的 .claude/ 里写
    packed = next(c for c in calls if c["label"] == "拼成员读取包")
    payload = next(line for line in packed["prompt"].splitlines() if line.startswith("[{"))
    assert "--maps -" in packed["prompt"] and "用 Write 把" not in packed["prompt"]
    assert payload.isascii()
    assert [m["name"] for m in json.loads(payload)] == ["甲", "乙", "丙"]


def test_backfill_leaves_frame_candidates_to_the_user():
    calls = dryrun({"stage": "place", "dir": "p", "overviews": ["甲"], "decisions": "确认"})["calls"]
    filled = next(c for c in calls if c["label"] == "回填与收尾")
    assert "分段问答和涌现候选" in filled["prompt"] and "不写 frame.md" in filled["prompt"]


def test_place_runs_check_before_moving():
    calls = dryrun({"stage": "place", "dir": "p", "overviews": ["甲"], "decisions": "确认"})["calls"]
    check_models(calls)
    place = next(c for c in calls if c["label"] == "落位")
    assert "pipeline_check.py" in place["prompt"] and "整理稿不动" in place["prompt"]
    assert "maps-all.json --only \"甲\"" in place["prompt"]


def test_pool_caps_how_many_agents_run_at_once():
    # 默认同时最多 6 个，args.pool 可以改；超出的排队，做完一个补一个，结果仍按原顺序
    assert re.search(r"const POOL = a\.pool \|\| 6", TEXT)
    for name in ("sumTasks", "groupTasks", "bins"):
        assert re.search(rf"await pooled\({name}\.map", TEXT), name
    assert "await parallel(sumTasks" not in TEXT and "await parallel(groupTasks" not in TEXT


def test_only_serial_agents_may_record_delegated_rulings():
    # 代裁要看得到用户原话，且 wiki/rulings.md 只能一次一个写：整理裁决、回填能代裁，并行的 digest、ingest、建图不能
    calls = dryrun({"stage": "build", "dir": "p", "decisions": "按你的建议来"})["calls"]
    plan = next(c for c in calls if c["label"] == "整理裁决")
    assert "wiki/rulings.md" in plan["prompt"] and "rulings_added" in plan["prompt"]
    assert not any("wiki/rulings.md" in c["prompt"] for c in calls if c["label"].startswith("建图 "))
    filled = next(c for c in dryrun({"stage": "place", "dir": "p", "overviews": ["甲"], "decisions": "确认"})["calls"]
                  if c["label"] == "回填与收尾")
    assert "wiki/rulings.md" in filled["prompt"]
    propose = dryrun({"stage": "propose"})["calls"]
    assert not any("wiki/rulings.md" in c["prompt"] for c in propose if re.match(r"(digest|ingest) \d", c["label"]))


def dryrun_raw(args):
    if not shutil.which("node"):
        pytest.skip("没有 node")
    out = subprocess.run(["node", str(DRYRUN), str(WORKFLOW), json.dumps(args, ensure_ascii=False)],
                         capture_output=True, text=True, encoding="utf-8").stdout
    return json.loads(out) if out.strip() else {"error": "脚本没有跑起来", "calls": []}


def test_args_models_changes_only_the_named_step():
    data = dryrun_raw({"stage": "propose", "until": "ingest",
                       "models": {"digest": {"model": "sonnet"}, "ingest": {"effort": "medium"}}})
    assert not data.get("error"), data.get("error")
    by_phase = {}
    for c in data["calls"]:
        by_phase.setdefault(c["phase"], set()).add((c["model"], c["effort"]))
    assert by_phase["Digest"] == {("sonnet", EFFORTS["digest"])}
    ingest = {pair for c in data["calls"] if re.match(r"ingest \d", c["label"]) for pair in [(c["model"], c["effort"])]}
    assert ingest == {(MODELS["ingest"], "medium")}


def test_args_models_rejects_unknown_step_and_field():
    assert "nope" in dryrun_raw({"stage": "propose", "models": {"nope": {"model": "sonnet"}}}).get("error", "")
    assert "pool" in dryrun_raw({"stage": "propose", "models": {"digest": {"pool": 2}}}).get("error", "")
