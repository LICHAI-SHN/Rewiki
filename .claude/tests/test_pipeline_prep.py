"""pipeline_prep.py：派发前的扫描、分组、读取包、查重候选。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pipeline_prep  # noqa: E402
import pytest  # noqa: E402
from wikilib import PLACEMENT_COLUMNS, write_csv_table  # noqa: E402

OUT = ".claude/staging/pipeline"


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def digest(raw, graph=False):
    text = f'---\ntitle: "x"\ntype: digest\nsource: "[[{raw}|{Path(raw).name}]]"\nraw_path: "{raw}"\nlast_updated: 2026-11-24\n---\n\n正文\n'
    return text + ("\n## Ingest 关系图 (2026-11-24)\n" if graph else "")


def page(title, source, claim="主张", condition="条件"):
    return f"""---
title: "{title}"
type: assertion
sources:
  - "[[{source}]]"
belongs_to: []
last_updated: 2026-11-24
---

## 论断

{claim}

## 对手

x

## 依据

x

## 条件

{condition}

## 反证

x

## 来源说明

x
"""


def test_scan_skips_covered_sources_and_names_targets(tmp_path):
    write(tmp_path, "raw/sources/001-甲.md", "原文")
    write(tmp_path, "raw/sources/002-乙.md", "原文")
    write(tmp_path, "raw/sources/002-乙/img-01.jpg", "图")
    write(tmp_path, "raw/digest/_inbox/乙.md", digest("raw/sources/002-乙.md"))
    result = pipeline_prep.scan(tmp_path, OUT)
    assert [t["source"] for t in result["to_digest"]] == ["raw/sources/001-甲.md"]
    task = json.loads((tmp_path / result["to_digest"][0]["task"]).read_text(encoding="utf-8"))
    assert [i["target"] for i in task["items"]] == ["raw/digest/_inbox/001-甲.md"]
    assert task["template"] == pipeline_prep.DIGEST_TEMPLATE
    assert "naming" not in result   # 已有整理稿不同名也有效，对应看 raw_path
    assert pipeline_prep.digest_name("甲；乙.txt") == "甲，乙.md"


def test_scan_reads_source_link_by_path_and_by_old_name_form(tmp_path):
    write(tmp_path, "raw/sources/a/通胀.md", "原文")
    write(tmp_path, "raw/sources/b/利率.md", "原文")
    write(tmp_path, "raw/sources/c/汇率.md", "原文")
    # 带路径的双链，没有 raw_path 也认得
    write(tmp_path, "raw/digest/_inbox/通胀.md",
          '---\ntitle: "x"\ntype: digest\nsource: "[[raw/sources/a/通胀.md|通胀.md]]"\nlast_updated: 2026-11-24\n---\n')
    # 旧写法只有文件名，照旧认得
    write(tmp_path, "raw/digest/_inbox/利率.md",
          '---\ntitle: "x"\ntype: digest\nsource: "[[利率.md]]"\nlast_updated: 2026-11-24\n---\n')
    result = pipeline_prep.scan(tmp_path, OUT)
    assert [t["source"] for t in result["to_digest"]] == ["raw/sources/c/汇率.md"]


def test_scan_skips_image_files_of_every_suffix(tmp_path):
    write(tmp_path, "raw/sources/文章.md", "原文")
    for name in ("a.jpg", "b.JPEG", "c.png", "d.webp", "e.gif", "f.svg"):
        write(tmp_path, f"raw/sources/_assets/{name}", "图")
    result = pipeline_prep.scan(tmp_path, OUT)
    assert [t["source"] for t in result["to_digest"]] == ["raw/sources/文章.md"]


def sources_of(result):
    return [t["source"] for t in result["to_digest"]]


def test_scan_skips_other_formats_of_a_digested_source(tmp_path):
    write(tmp_path, "raw/sources/甲.md", "原文")
    write(tmp_path, "raw/sources/甲.m4a", "音")
    write(tmp_path, "raw/sources/甲.ai-zh.srt", "字幕")
    write(tmp_path, "raw/sources/乙.srt", "字幕")
    write(tmp_path, "raw/digest/_inbox/甲.md", digest("raw/sources/甲.md"))
    result = pipeline_prep.scan(tmp_path, OUT)
    assert sources_of(result) == ["raw/sources/乙.srt"]
    assert result["skipped"] == 2 and result["unsure"] == []
    skipped = json.loads((tmp_path / result["skipped_list"]).read_text(encoding="utf-8"))
    assert {s["source"] for s in skipped} == {"raw/sources/甲.m4a", "raw/sources/甲.ai-zh.srt"}
    assert all("raw/sources/甲.md" in s["reason"] for s in skipped)


def test_scan_digests_the_text_when_two_formats_are_new(tmp_path):
    write(tmp_path, "raw/sources/甲.m4a", "音")
    write(tmp_path, "raw/sources/甲.txt", "原文")
    assert sources_of(pipeline_prep.scan(tmp_path, OUT)) == ["raw/sources/甲.txt"]


def test_scan_lists_look_alikes_without_tasks(tmp_path):
    write(tmp_path, "raw/sources/a/讲座.md", "原文")
    write(tmp_path, "raw/sources/a/讲座 (1).md", "原文")
    write(tmp_path, "raw/sources/a/讲座_2026-10-19.m4a", "音")
    write(tmp_path, "raw/sources/b/讲座.pdf", "译本")
    write(tmp_path, "raw/sources/b/讲座之二.md", "原文")
    write(tmp_path, "raw/digest/_inbox/讲座.md", digest("raw/sources/a/讲座.md"))
    result = pipeline_prep.scan(tmp_path, OUT)
    assert sources_of(result) == ["raw/sources/b/讲座之二.md"]
    assert {u["source"] for u in result["unsure"]} == {
        "raw/sources/a/讲座 (1).md", "raw/sources/a/讲座_2026-10-19.m4a", "raw/sources/b/讲座.pdf"}
    assert {u["like"] for u in result["unsure"]} == {"raw/sources/a/讲座.md"}


def test_scan_obeys_skip_list_and_system_files(tmp_path):
    write(tmp_path, "raw/跳过的素材.txt", "# 译本\n信/zh/*\n目录[旧].md\n")
    for name in ("信/zh/1958.pdf", "信/en/1958.txt", "目录[旧].md", "信/Thumbs.db", "LICENSE"):
        write(tmp_path, f"raw/sources/{name}", "x")
    result = pipeline_prep.scan(tmp_path, OUT)
    assert sources_of(result) == ["raw/sources/信/en/1958.txt"]
    assert result["skipped"] == 2


def test_scan_does_named_sources_even_if_they_look_repeated(tmp_path):
    write(tmp_path, "raw/sources/甲.md", "原文")
    write(tmp_path, "raw/sources/甲.txt", "另一版")
    write(tmp_path, "raw/digest/_inbox/甲.md", digest("raw/sources/甲.md"))
    assert sources_of(pipeline_prep.scan(tmp_path, OUT, ["raw/sources/甲.txt"])) == ["raw/sources/甲.txt"]
    assert sources_of(pipeline_prep.scan(tmp_path, OUT, ["raw/sources/甲.md"])) == []


def test_scan_rewrites_task_files(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, f"{OUT}/digest/009.json", "{}")
    pipeline_prep.scan(tmp_path, OUT)
    assert sorted(p.name for p in (tmp_path / OUT / "digest").iterdir()) == ["group-01.json"]


def test_scan_writes_one_task_per_source(tmp_path):
    # 大小不论，一份素材一张任务单；配图仍折算进体量，只作参考
    write(tmp_path, "raw/sources/a.md", "短" * 100)
    write(tmp_path, "raw/sources/b.md", "长" * 30000)
    write(tmp_path, "raw/sources/h.md", "图文")
    for n in range(3):
        write(tmp_path, f"raw/sources/h/img-{n:02d}.jpg", "图")
    result = pipeline_prep.scan(tmp_path, OUT)
    tasks = [json.loads((tmp_path / t).read_text(encoding="utf-8")) for t in result["tasks"]]
    assert [[i["source"].rsplit("/", 1)[-1][:-3] for i in g["items"]] for g in tasks] == [["a"], ["b"], ["h"]]
    assert result["groups"] == 3 and result["tasks"][1].endswith("digest/group-02.json")
    assert tasks[2]["items"][0]["bytes"] > len("图文".encode("utf-8"))
    assert all(g["template"] == pipeline_prep.DIGEST_TEMPLATE for g in tasks)
    assert [t["task"] for t in result["to_digest"]] == result["tasks"]


def test_task_numbers_widen_past_99():
    assert pipeline_prep.task_name(7, 12) == "group-07.json"
    assert pipeline_prep.task_name(7, 120) == "group-007.json"
    assert pipeline_prep.task_name(120, 1200) == "group-0120.json"
    assert pipeline_prep.task_name(7, 120, ".md") == "group-007.md"


def test_scan_task_carries_known_values_contract_section_and_check_command(tmp_path):
    write(tmp_path, ".claude/contract.md",
          "# 契约\n\n## Mermaid\n\n别的节\n\n## 整理稿的字段与位置\n\n三个字段。\n\n| 字段 | 写什么 |\n|---|---|\n\n## 命名\n\n后一节\n")
    for i, (author, series) in enumerate([("作者乙", "LLM+RL"), ("作者乙", "LLM+RL"), ("作者乙", "LLM + RL"), ("作者甲", None)]):
        extra = f'author: "{author}"\n' + (f'series: "{series}"\n' if series else "")
        write(tmp_path, f"raw/digest/_inbox/旧{i}.md", digest(f"raw/sources/旧{i}.md").replace("last_updated", extra + "last_updated"))
    write(tmp_path, "raw/sources/[LLM+RL][04] 新篇_2025-05-01_BV.md", "标题\n")
    write(tmp_path, "raw/sources/访谈.md", "访谈标题\n2024年3月5日\n\n正文\n")
    result = pipeline_prep.scan(tmp_path, OUT)
    first, second = [json.loads((tmp_path / t).read_text(encoding="utf-8")) for t in result["tasks"]]
    # 库里已有的写法一次查好：作者按份数排，同一个系列只列最常见的写法
    assert first["known_authors"] == {"作者乙": 3, "作者甲": 1} and first["known_series"] == {"LLM+RL": "作者乙"}
    assert first["fields_contract"] == ["三个字段。", "", "| 字段 | 写什么 |", "|---|---|"]
    assert first["items"][0]["from_source"] == {"series": "LLM+RL", "published": "2025-05-01"}
    assert second["items"][0]["from_source"] == {"published": "2024-03-05"}
    assert first["check"] == f'python -X utf8 .claude/scripts/digest_meta.py check --task "{OUT}/digest/group-01.json"'
    assert "from_source" not in result["to_digest"][0]      # 打到 stdout 的清单不带


def test_scan_without_contract_or_digests_leaves_them_empty(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, "raw/sources/录音.mp3", "ÿû")
    result = pipeline_prep.scan(tmp_path, OUT)
    task = json.loads((tmp_path / result["tasks"][0]).read_text(encoding="utf-8"))
    assert task["known_authors"] == {} and task["known_series"] == {} and task["fields_contract"] == []
    assert task["items"][0]["from_source"] == {}


def test_groups_skip_processed_and_route_log_only_to_wrap_up(tmp_path):
    for name in ("a", "b", "c", "d", "e", "f"):
        write(tmp_path, f"raw/sources/{name}.md", "原" * 100)
    for name in ("a", "b", "c", "d"):
        write(tmp_path, f"raw/digest/_inbox/{name}.md", digest(f"raw/sources/{name}.md"))
    # e：断言和关系图都在，日志也写了 → processed
    write(tmp_path, "raw/digest/_inbox/e.md", digest("raw/sources/e.md", graph=True))
    write(tmp_path, "wiki/assertions/_inbox/e-甲.md", page("e-甲", "e.md"))
    # f：并行组做完了，只差收尾写日志
    write(tmp_path, "raw/digest/_inbox/f.md", digest("raw/sources/f.md", graph=True))
    write(tmp_path, "wiki/assertions/_inbox/f-乙.md", page("f-乙", "f.md"))
    write(tmp_path, "wiki/log.md", "## 2026-11-24\n\n* **Ingest**: 摄入 [[e-甲]]\n")

    write(tmp_path, f"{OUT}/ingest/group-09.json", "{}")   # 上一轮留下的任务单

    result = pipeline_prep.groups(tmp_path, OUT)
    assert result["skipped_processed"] == 1
    assert result["wrap_only"] == ["raw/digest/_inbox/f.md"]
    assert result["groups"] == 4 and result["digests"] == 4
    assert [t.rsplit("/", 1)[-1] for t in result["tasks"]] == [f"group-0{n}.md" for n in (1, 2, 3, 4)]
    tasks = [(tmp_path / t).read_text(encoding="utf-8") for t in result["tasks"]]
    assert [t.splitlines()[2] for t in tasks] == [f"- 整理稿（digest）：`raw/digest/_inbox/{n}.md`" for n in "abcd"]
    plan = json.loads((tmp_path / result["plan"]).read_text(encoding="utf-8"))
    assert plan["wrap_only"] == ["raw/digest/_inbox/f.md"] and len(plan["digests"]) == 4
    assert plan["groups"] == result["tasks"]
    assert sorted(p.name for p in (tmp_path / OUT / "ingest").glob("group-*")) == [f"group-0{n}.md" for n in (1, 2, 3, 4)]


def test_ingest_task_is_markdown_with_ready_commands(tmp_path):
    write(tmp_path, "raw/sources/讲座.txt", "原文")
    write(tmp_path, "raw/digest/_inbox/讲座.md", digest("raw/sources/讲座.txt"))
    # 做了一半：论断页在，关系图和日志还没有
    write(tmp_path, "raw/sources/b.md", "原文")
    write(tmp_path, "raw/digest/_inbox/b.md", digest("raw/sources/b.md"))
    write(tmp_path, "wiki/assertions/_inbox/b-甲.md", page("b-甲", "b.md"))
    result = pipeline_prep.groups(tmp_path, OUT)
    half, new = [(tmp_path / t).read_text(encoding="utf-8") for t in result["tasks"]]
    assert new.startswith("# ingest 任务单：讲座.md\n")
    assert "- 状态（status）：new\n" in new
    assert "- 原始素材（raw_path）：`raw/sources/讲座.txt`\n" in new
    assert f"- 原文的 md 文本（text）：`{OUT}/text/raw/sources/讲座.txt.md`，对照原文读这一份\n" in new
    assert f"- 论断页模板（template）：`{pipeline_prep.ASSERTION_TEMPLATE}`\n" in new
    assert 'python -X utf8 .claude/scripts/ingest_status.py "raw/digest/_inbox/讲座.md"\n' in new
    assert 'python -X utf8 .claude/scripts/ingest_check.py "raw/digest/_inbox/讲座.md"\n' in new
    assert "## 可能相关的已有论断（existing_pack）\n\n没有：" in new
    assert "- 状态（status）：incomplete，缺：整理稿关系图；日志\n" in half
    with pytest.raises(ValueError):
        json.loads(new)      # 任务单是给 Agent 直接读的文字，不是 JSON


def test_ingest_task_says_so_when_source_has_no_text(tmp_path):
    write(tmp_path, "raw/sources/录音.mp3", "ÿû")
    write(tmp_path, "raw/digest/_inbox/录音.md", digest("raw/sources/录音.mp3"))
    result = pipeline_prep.groups(tmp_path, OUT)
    task = (tmp_path / result["tasks"][0]).read_text(encoding="utf-8")
    assert "- 原文的 md 文本（text）：没有转好的文本，对照原文读 raw_path 指的原件\n" in task


def test_existing_pack_picks_overlapping_assertions(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, "raw/digest/_inbox/a.md", digest("raw/sources/a.md") + "\n农村包围城市的道路是武装割据的延伸\n")
    write(tmp_path, "wiki/assertions/_inbox/旧-农村包围城市.md", page("旧-农村包围城市", "old.md", "农村包围城市是武装割据的延伸"))
    write(tmp_path, "wiki/assertions/_inbox/旧-无关.md", page("旧-无关", "old.md", "量子计算的纠错码需要冗余比特"))
    result = pipeline_prep.groups(tmp_path, OUT)
    task = (tmp_path / result["tasks"][0]).read_text(encoding="utf-8")
    assert pipeline_prep.EXISTING_NOTE in task
    pack = f"{OUT}/ingest/existing-01-01.md"
    assert task.rstrip().endswith(f"- `{pack}`")
    text = (tmp_path / pack).read_text(encoding="utf-8")
    assert "旧-农村包围城市" in text and "旧-无关" not in text


def placement(root, folder, rows):
    """写提案目录里的 placement.csv。rows: [(断言, 候选) 或 (断言, 候选, 角色, 理由)]。"""
    full = [(tuple(r) + ("成员", ""))[:4] for r in rows]
    write_csv_table(root / folder / "placement.csv", PLACEMENT_COLUMNS, [dict(zip(PLACEMENT_COLUMNS, r)) for r in full])


def test_placement_rows_read_csv_and_strip_role_notes(tmp_path):
    placement(tmp_path, "prop", [("甲-一", "A", "成员（桥 C）", "理由"), ("[[甲-二]]", "A", "扩展", ""), ("", "A", "", "")])
    assert pipeline_prep.placement_rows(tmp_path / "prop/placement.csv") == [("甲-一", "A", "成员"), ("甲-二", "A", "扩展")]


def test_placement_rows_reject_wrong_header_and_missing_file(tmp_path):
    write(tmp_path, "prop/placement.csv", "断言,候选\n甲-一,A\n")
    with pytest.raises(ValueError, match="列名应为"):
        pipeline_prep.placement_rows(tmp_path / "prop/placement.csv")
    with pytest.raises(ValueError, match="找不到"):
        pipeline_prep.placement_rows(tmp_path / "nope/placement.csv")


def test_same_candidate():
    assert pipeline_prep.same_candidate("A", "A 总纲：国情")
    assert pipeline_prep.same_candidate("总纲：国情", "A 总纲：国情")
    assert not pipeline_prep.same_candidate("S1", "S2 社会主义改造")
    assert not pipeline_prep.same_candidate("A", "AB")


def test_load_maps_from_stdin_saves_maps_json(tmp_path):
    """会话不在库目录里时 Write 工具写不进库的 .claude/：地图清单从标准输入收，脚本自己存。"""
    import io
    payload = json.dumps([{"name": "总纲", "candidate": "A", "mode": "create"}])   # 默认 ensure_ascii，和工作流给的一样
    assert payload.isascii()
    maps = pipeline_prep.load_maps(tmp_path, OUT, "-", io.BytesIO(payload.encode("ascii")))
    assert maps[0]["name"] == "总纲"
    saved = json.loads((tmp_path / OUT / "build/maps.json").read_text(encoding="utf-8"))
    assert saved == maps
    # 给路径时照旧从文件读
    assert pipeline_prep.load_maps(tmp_path, OUT, f"{OUT}/build/maps.json") == maps


def test_pack_members_writes_tasks_and_accumulates_maps_all(tmp_path):
    write(tmp_path, "raw/digest/_inbox/a.md", digest("raw/sources/a.md"))
    write(tmp_path, "wiki/assertions/_inbox/甲-一.md", page("甲-一", "a.md", "一的主张", "一的条件"))
    placement(tmp_path, "prop", [("甲-一", "A"), ("甲-缺", "A"), ("甲-二", "B")])
    result = pipeline_prep.pack_members(tmp_path, OUT, "prop", [
        {"name": "总纲", "candidate": "A 总纲", "mode": "create"}])
    assert result["tasks"][0]["members"] == 2 and result["unresolved"] == ["总纲: 甲-缺"]
    task = json.loads((tmp_path / result["tasks"][0]["task"]).read_text(encoding="utf-8"))
    text = (tmp_path / task["member_pack"][0]).read_text(encoding="utf-8")
    assert "一的主张" in text and "一的条件" in text and "raw/digest/_inbox/a.md" in text
    pipeline_prep.pack_members(tmp_path, OUT, "prop", [{"name": "乙", "candidate": "B", "mode": "create"}])
    names = [m["name"] for m in json.loads((tmp_path / OUT / "build/maps-all.json").read_text(encoding="utf-8"))]
    assert names == ["总纲", "乙"]


def test_dedup_lists_near_duplicates_only(tmp_path):
    write(tmp_path, f"{OUT}/ingest/plan.json", json.dumps({"digests": ["raw/digest/_inbox/a.md"], "wrap_only": []}))
    write(tmp_path, "wiki/assertions/_inbox/甲-群众路线.md", page("甲-群众路线", "a.md", "群众路线要求从群众中来到群众中去"))
    write(tmp_path, "wiki/assertions/_inbox/旧-群众路线.md", page("旧-群众路线", "old.md", "群众路线要求从群众中来再到群众中去"))
    write(tmp_path, "wiki/assertions/_inbox/旧-土地.md", page("旧-土地", "old.md", "土地改革按人口平均分配土地"))
    result = pipeline_prep.dedup(tmp_path, OUT)
    assert result["new"] == 1
    assert [(p["a"], p["b"]) for p in result["pairs"]] == [
        ("wiki/assertions/_inbox/甲-群众路线.md", "wiki/assertions/_inbox/旧-群众路线.md")]


def test_status_report_lists_not_processed(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, "raw/digest/_inbox/a.md", digest("raw/sources/a.md"))
    write(tmp_path, "raw/digest/_inbox/坏.md", "---\ntitle: x\n---\n")
    result = pipeline_prep.status_report(tmp_path, OUT, everything=True)
    assert result["counts"] == {"new": 1, "error": 1}
    assert {x["digest"] for x in result["not_processed"]} == {"raw/digest/_inbox/a.md", "raw/digest/_inbox/坏.md"}
