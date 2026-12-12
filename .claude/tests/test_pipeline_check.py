"""pipeline_check.py：建图后、落位前的机械核对。重现 2026-11-23 复盘里并行建图漏收断言的情形。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pipeline_check  # noqa: E402
from test_pipeline_prep import page, placement, write  # noqa: E402
from wikilib import MEMBER_COLUMNS, write_csv_table  # noqa: E402

MAPS = [{"name": "甲图", "candidate": "A 甲图"}, {"name": "乙图", "candidate": "B 乙图"}]


def write_map(root, name, members, outside=""):
    """写一张 Overview 和它的成员表 CSV。"""
    write(root, f"wiki/overviews/{name}.md", overview(name, outside))
    write_csv_table(root / f"wiki/overviews/{name}.csv", MEMBER_COLUMNS,
                    [{"断言": m, "链与角色": "链一·核心", "来源": "a.md", "归因依据": "依据"} for m in members])


def overview(name, outside=""):
    return f"""---
title: "x"
type: overview
last_updated: 2026-11-24
---

## 核心追问

x

## 地图说明

x

## 逻辑总览图

x

## 对核心追问的回答

x

## 未关闭问题

x

## 关联连接

- [[乙图]]：相邻

## 相邻但出界

{outside}
"""


def base(tmp_path):
    for name in ("s-一", "s-二", "s-三", "s-四"):
        write(tmp_path, f"wiki/assertions/_inbox/{name}.md", page(name, "a.md"))
    placement(tmp_path, "prop", [("s-一", "A"), ("s-二", "A"), ("s-三", "B"), ("s-四", "B")])
    return tmp_path


def test_orphan_when_a_points_to_b_and_b_does_not_take_it(tmp_path):
    base(tmp_path)
    write_map(tmp_path, "甲图", ["s-一"], "- [[s-二]]：实际解释的是乙图的问题，建议归乙图")
    write_map(tmp_path, "乙图", ["s-三", "s-四"])
    result = pipeline_check.check(tmp_path, "prop", MAPS)
    assert result["orphans"] == [{"assertion": "s-二", "candidate_of": "甲图", "pointed_to": ["乙图"]}]
    assert result["missed"] == [] and result["blocking"]


def test_missed_and_multi_ownership(tmp_path):
    base(tmp_path)
    write_map(tmp_path, "甲图", ["s-一", "s-三"])
    write_map(tmp_path, "乙图", ["s-三"])
    result = pipeline_check.check(tmp_path, "prop", MAPS)
    assert [m["assertion"] for m in result["missed"]] == ["s-二", "s-四"]
    assert result["multi"] == [{"assertion": "s-三", "overviews": ["乙图", "甲图"]}]


def test_clean_batch_is_not_blocking(tmp_path):
    base(tmp_path)
    write_map(tmp_path, "甲图", ["s-一", "s-二"])
    write_map(tmp_path, "乙图", ["s-三", "s-四"])
    write(tmp_path, "wiki/frame.md", "## 总问题\n\nx\n\n## 总主轴\n\n| 领域 | 在主轴上的位置 | 大类 | 状态 |\n"
                                     "|---|---|---|---|\n| 甲图 | 第一段 | 国家与政权 | 已建图 |\n"
                                     "| 乙图 | 第二段 | 身体 | 已确认未建图 |\n| 丙图 | 第一段 | 国家与政权、判断与方法 | 已建图 |\n\n"
                                     "## 分段问答\n\n### 第一段\n\n- **问**：q\n- **答**：a\n- **图**：[[甲图]]、[[丙图]]\n")
    result = pipeline_check.check(tmp_path, "prop", MAPS)
    assert not result["blocking"] and result["broken_links"] == []
    assert any("乙图" in f and "已确认未建图" in f for f in result["frame"])
    assert any("丙图" in f for f in result["frame"])


def test_frame_rows_reads_three_column_table(tmp_path):
    """已有的 frame 按“领域｜大类｜状态”写的总主轴表照样读。"""
    write(tmp_path, "wiki/frame.md", "## 总主轴\n\n| 领域 | 大类 | 状态 |\n|---|---|---|\n"
                                     "| [[甲图]] | 国家与政权 | 已建图 |\n| 乙图 | 身体 | 已确认未建图 |\n")
    assert pipeline_check.frame_rows(tmp_path) == [
        ("frame.md", "甲图", "已建图"), ("frame.md", "乙图", "已确认未建图")]


def test_frame_rows_skips_other_tables_and_reads_every_library(tmp_path):
    """领域表以外的表不读；各文件夹库的框架页都读。"""
    (tmp_path / "论断库").mkdir()
    write(tmp_path, "增量库/投资/frame.md", "## 总主轴\n\n| 段 | 交出什么 |\n|---|---|\n| 估值 | 一个价 |\n\n"
                                     "| 领域 | 在主轴上的位置 | 管什么 | 状态 |\n|---|---|---|---|\n"
                                     "| 甲图 | 估值 | x | 已建图 |\n")
    write(tmp_path, "主干库/巴菲特/frame.md", "## 总主轴\n\n| 领域 | 在主轴上的位置 | 管什么 | 状态 |\n|---|---|---|---|\n"
                                          "| 乙图 | 第一段 | y | 已建图 |\n")
    assert pipeline_check.frame_rows(tmp_path) == [
        ("主干库/巴菲特/frame.md", "乙图", "已建图"), ("增量库/投资/frame.md", "甲图", "已建图")]


def test_page_end_footnotes_do_not_count_as_out_of_bounds(tmp_path):
    """断言脚注的定义集中在页尾，紧跟「相邻但出界」；它们不算出界断言。"""
    base(tmp_path)
    write_map(tmp_path, "甲图", ["s-一"], "| [[s-三]] | 讲乙图的问题 | 乙图 |\n\n[^a1]: [[s-一]]\n[^a2]: [[s-二]]")
    write_map(tmp_path, "乙图", ["s-三", "s-四"])
    result = pipeline_check.check(tmp_path, "prop", MAPS)
    assert result["missed"] == [{"assertion": "s-二", "candidate_of": "甲图"}]


def test_missing_member_page_and_missing_map_block(tmp_path):
    base(tmp_path)
    write_map(tmp_path, "甲图", ["s-一", "s-二", "s-不存在"])
    result = pipeline_check.check(tmp_path, "prop", MAPS)
    assert result["unresolved"] == [{"overview": "甲图", "assertion": "s-不存在"}]
    assert "本批的「乙图」没有建成页面" in result["frame"] and result["blocking"]
