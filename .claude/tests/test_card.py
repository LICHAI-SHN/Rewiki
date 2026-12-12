"""断言卡片：节次识别、读取层、lint 黄灯、读取包分层、card_check 的点名核对。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import card_check  # noqa: E402
import lint  # noqa: E402
import pipeline_prep  # noqa: E402
from wikilib import assertion_layout, layer, parse_frontmatter  # noqa: E402

CARD = """---
title: "{name}"
type: assertion
sources:
  - "[[{source}]]"
belongs_to: []
last_updated: 2026-11-27
---

## 问题

靠精耕细作提高单产，能不能解决吃饭问题？

## 论断

{claim}

## 条件

- 前提：纲要指标以“抓紧”为前提。
- 不代表：能养活更多人所以该多生。

## 对手

人多地少、注定吃不饱的悲观看法。

## 反证

- 如果长期单产远低于设想，改成：人口压力须优先靠控制生育解决。

## 依据

四段论证。

## 另见

- [[别的断言]]：相关
"""

CLASSIC = """---
title: "{name}"
type: assertion
sources:
  - "[[{source}]]"
belongs_to: []
last_updated: 2026-11-27
---

## 论断

{claim}

## 对手

对手。

## 依据

很长的依据。

## 条件

条件。

## 反证

如果……就要改。

## 来源说明

说明。
"""


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def card(name="甲-卡", source="a.md", claim="精耕细作能大幅提高单产。"):
    return CARD.format(name=name, source=source, claim=claim)


def test_layout_and_layers_cover_new_and_old_structures():
    new = parse_frontmatter(card())
    old = parse_frontmatter(CLASSIC.format(name="乙", source="b.md", claim="旧论断。"))
    assert assertion_layout(new.body) == "card" and assertion_layout(old.body) == "classic"
    assert "**问题**" in layer(new, 1) and "**对手**" not in layer(new, 1)
    face = layer(new, 2)
    assert face.startswith("**问题**") and "**反证**" in face and "四段论证" not in face and "别的断言" not in face
    old_face = layer(old, 2)
    assert "**来源说明**" in old_face and "很长的依据" not in old_face
    assert "很长的依据" in layer(old, 3)


def lint_issues(tmp_path, text):
    write(tmp_path, "wiki/assertions/_inbox/甲-卡.md", text)
    return [i["issue"] for i in lint.check_contract(lint.Vault(tmp_path / "wiki")) if i["file"].endswith("甲-卡.md")]


def test_clean_card_passes_lint(tmp_path):
    assert lint_issues(tmp_path, card()) == []


def test_card_limits_are_yellow_lights(tmp_path):
    text = card(claim="很" * 130).replace("- 不代表：能养活更多人所以该多生。", "- 别的写法")
    write(tmp_path, "wiki/assertions/_inbox/甲-卡.md", text)
    found = lint.check_contract(lint.Vault(tmp_path / "wiki"))
    assert {i["level"] for i in found} == {"warn"}
    issues = " ".join(i["issue"] for i in found)
    assert "## 论断 130 字" in issues and "前提：/不代表：/没讲：" in issues


def test_card_missing_basis_fails_and_wrong_order_warns(tmp_path):
    no_basis = card().replace("## 依据\n\n四段论证。\n\n", "")
    assert "缺强制节: ## 依据" in lint_issues(tmp_path, no_basis)
    moved = card().replace("## 依据\n\n四段论证。\n\n", "").replace("## 条件", "## 依据\n\n四段论证。\n\n## 条件")
    assert any("顺序" in i for i in lint_issues(tmp_path, moved))


def test_classic_pages_still_pass(tmp_path):
    assert lint_issues(tmp_path, CLASSIC.format(name="甲-卡", source="a.md", claim="旧论断。")) == []


def test_existing_pack_layers_top_entries_as_card_face(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline_prep, "PACK_DEEP", 1)
    write(tmp_path, "raw/digest/_inbox/新.md", "---\ntitle: \"新\"\n---\n精耕细作提高单产 农村包围城市 武装割据\n")
    write(tmp_path, "wiki/assertions/_inbox/甲-卡.md", card(claim="精耕细作提高单产。"))
    write(tmp_path, "wiki/assertions/_inbox/乙-旧.md", CLASSIC.format(name="乙-旧", source="b.md", claim="农村包围城市是武装割据的延伸"))
    result = pipeline_prep.existing(tmp_path, ".claude/staging/pipeline", ["raw/digest/_inbox/新.md"])
    assert result["count"] == 2 and result["deep"] == 1
    text = (tmp_path / result["pack"][0]).read_text(encoding="utf-8")
    assert text.count("**对手**") == 1           # 只有第一条给了卡面
    assert "很长的依据" not in text and "四段论证" not in text


GRAPH = """
---

## Ingest 关系图 (2026-11-27)

> 叙事还原：x

**节点索引**

| 编号 | 断言 | 叙事角色 |
|---|---|---|
| A1 | [[{node}]] | 主张 |
| X1 | [[乙-旧]] | 外部候选，待 Overview 核验 |
"""

SHEET = """# 核对：新.md

**核对结果**

| 编号 | 断言 | 节 | 卡面原句 | 整理稿原句 | 问题 | 处理 |
|---|---|---|---|---|---|---|
| C1 | [[甲-卡]] | 条件 | 「x」 | 「y」（第一节） | 强度：更强 | {handled} |
"""


DIGEST_HEAD = '---\ntitle: "新"\n---\n正文\n'


def check_vault(tmp_path, node="甲-卡", handled="已改：改弱了", sheet=True):
    write(tmp_path, "raw/digest/_inbox/新.md", DIGEST_HEAD + GRAPH.format(node=node))
    write(tmp_path, "wiki/assertions/_inbox/甲-卡.md", card(source="新.md"))
    write(tmp_path, "wiki/assertions/_inbox/乙-旧.md", CLASSIC.format(name="乙-旧", source="b.md", claim="农村包围城市是武装割据的延伸"))
    if sheet:
        write(tmp_path, ".claude/staging/ingest/核对-新.md", SHEET.format(handled=handled))
    return card_check.check_digest(tmp_path, lint.Vault(tmp_path / "wiki"), "raw/digest/_inbox/新.md")


def test_card_check_passes_when_graph_and_sheet_are_complete(tmp_path):
    result = check_vault(tmp_path)
    assert result["problems"] == [] and result["rows"] == 2


def test_card_check_catches_missing_node_missing_graph_and_unhandled_rows(tmp_path):
    assert any("[[甲-无]] 不存在" in p for p in check_vault(tmp_path / "1", node="甲-无")["problems"])
    assert any("已改 或 不改" in p for p in check_vault(tmp_path / "3", handled="")["problems"])
    assert check_vault(tmp_path / "4", sheet=False)["problems"] == []   # 核对按需，没有核对单不算问题
    write(tmp_path / "5", "raw/digest/_inbox/新.md", DIGEST_HEAD)
    result = card_check.check_digest(tmp_path / "5", lint.Vault(tmp_path / "5" / "wiki"), "raw/digest/_inbox/新.md")
    assert any("Ingest 关系图" in p for p in result["problems"])


def test_card_check_main_exit_code(tmp_path, capsys):
    check_vault(tmp_path, node="甲-无")
    sys.argv = ["card_check.py", "raw/digest/_inbox/新.md", "--root", str(tmp_path)]
    assert card_check.main() == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


CONCLUSIONS = "\n## 核心结论\n\n1. 第一条结论。\n2. 第二条结论。\n3. 第三条结论。\n\n---\n"
WHERE = "\n**结论去向**\n\n| 结论 | 去向 | 说明 |\n|---|---|---|\n{rows}"


def conclusion_vault(tmp_path, rows=None):
    graph = GRAPH.format(node="甲-卡") + (WHERE.format(rows=rows) if rows is not None else "")
    write(tmp_path, "raw/digest/_inbox/新.md", DIGEST_HEAD + CONCLUSIONS + graph)
    write(tmp_path, "wiki/assertions/_inbox/甲-卡.md", card(source="新.md"))
    write(tmp_path, "wiki/assertions/_inbox/乙-旧.md", CLASSIC.format(name="乙-旧", source="b.md", claim="农村包围城市是武装割据的延伸"))
    return card_check.check_digest(tmp_path, lint.Vault(tmp_path / "wiki"), "raw/digest/_inbox/新.md")["problems"]


def test_card_check_wants_every_core_conclusion_placed(tmp_path):
    ok = "| 1 | A1 | |\n| 2 | 并入 A1 依据 | 只是数字 |\n| 3 | 不建 | 价值表态，驳不倒 |\n"
    assert conclusion_vault(tmp_path / "ok", ok) == []
    assert conclusion_vault(tmp_path / "shared", "| 1、2 | A1 | |\n| 3 | [[乙-旧]] | 已有页覆盖 |\n") == []
    assert any("没有「结论去向」表" in p for p in conclusion_vault(tmp_path / "none"))
    assert any("第 3 条" in p for p in conclusion_vault(tmp_path / "gap", "| 1 | A1 | |\n| 2 | A1 | |\n"))


def test_card_check_rejects_bad_conclusion_targets(tmp_path):
    bad = "| 1 | A9 | |\n| 2 | 不建 | |\n| 3 | 见正文 | |\n| 4 | A1 | |\n"
    problems = conclusion_vault(tmp_path, bad)
    assert any("节点索引里没有 A9" in p for p in problems)
    assert any("不建要写理由" in p for p in problems)
    assert any("结论 3" in p and "去向要写" in p for p in problems)
    assert any("结论 4" in p and "1–3" in p for p in problems)


def test_card_check_skips_conclusions_when_digest_has_none(tmp_path):
    assert check_vault(tmp_path, sheet=False)["problems"] == []
    assert card_check.conclusion_count("## 核心结论\n\n- 甲\n- 乙\n\n## Ingest 关系图 (2026-11-27)\n\n1. 不算\n") == 2
