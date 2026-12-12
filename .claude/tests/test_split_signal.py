"""split_signal.py：分库提醒的旁证，数两个整体之间的链接、共享来源和多归属。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import split_signal  # noqa: E402
from test_pipeline_prep import page, placement, write  # noqa: E402
from wikilib import MEMBER_COLUMNS, write_csv_table  # noqa: E402
from test_pipeline_check import overview  # noqa: E402


def assertion(root, name, source, links=()):
    body = page(name, source) + "".join(f"\n见 [[{t}]]。\n" for t in links)
    write(root, f"wiki/assertions/_inbox/{name}.md", body)


def vault(root):
    """整体一：甲-一、甲-二（来源 a）；整体二：乙-一（来源 a）、乙-二（来源 b）；丙-一 待定。"""
    assertion(root, "甲-一", "a.md", links=["乙-一", "甲-二"])
    assertion(root, "甲-二", "a.md")
    assertion(root, "乙-一", "a.md", links=["甲-一"])
    assertion(root, "乙-二", "b.md")
    assertion(root, "丙-一", "c.md", links=["乙-二"])


def pair(result, a, b):
    return next(p for p in result["pairs"] if {p["a"], p["b"]} == {a, b})


def test_counts_cross_links_once_per_pair_and_shared_sources(tmp_path):
    vault(tmp_path)
    placement(tmp_path, "prop", [("甲-一", "A 训练"), ("甲-二", "A 训练"), ("乙-一", "B 运行"),
                                 ("乙-二", "B 运行"), ("丙-一", "B 运行", "待定", "缺关系")])
    groups = split_signal.parse_groups(["一=A", "二=B 运行"])
    result = split_signal.run(tmp_path, groups, "prop")
    p = pair(result, "一", "二")
    assert p["links"] == 1 and p["link_examples"] == [["乙-一", "甲-一"]]  # 双向链接只算一对；组内链接不算
    assert p["shared_sources"] == 1 and p["shared_source_examples"] == ["a"]
    assert p["shared_assertions"] == 0
    assert result["groups"]["一"]["assertions"] == 2 and result["groups"]["二"]["assertions"] == 2  # 待定不计
    assert (result["groups"]["二"]["sources"], result["groups"]["二"]["sources_shared"]) == (2, 1)
    assert result["unmatched"] == [] and result["unassigned"] == 0


def test_reports_unmatched_candidates_and_unassigned_rows(tmp_path):
    vault(tmp_path)
    placement(tmp_path, "prop", [("甲-一", "A"), ("乙-一", "B"), ("乙-二", "C")])
    result = split_signal.run(tmp_path, split_signal.parse_groups(["一=A,X", "二=B"]), "prop")
    assert result["unmatched"] == ["X"] and result["unassigned"] == 1


def test_built_maps_count_multi_belonging(tmp_path):
    vault(tmp_path)
    for name, members in (("图甲", ["甲-一", "甲-二", "乙-一"]), ("图乙", ["乙-一", "乙-二"])):
        write(tmp_path, f"wiki/overviews/{name}.md", overview(name))
        write_csv_table(tmp_path / f"wiki/overviews/{name}.csv", MEMBER_COLUMNS,
                        [{"断言": m, "链与角色": "链一·核心", "来源": "a.md", "归因依据": "依据"} for m in members])
    result = split_signal.run(tmp_path, split_signal.parse_groups(["一=图甲", "二=图乙,图丁"]))
    p = pair(result, "一", "二")
    assert p["shared_assertions"] == 1 and p["shared_assertion_examples"] == ["乙-一"]
    assert result["unmatched"] == ["图丁"] and result["source"] == "wiki/overviews"


def test_group_spec_errors():
    with pytest.raises(ValueError, match="至少要两个"):
        split_signal.parse_groups(["一=A"])
    with pytest.raises(ValueError, match="名字="):
        split_signal.parse_groups(["一A", "二=B"])
