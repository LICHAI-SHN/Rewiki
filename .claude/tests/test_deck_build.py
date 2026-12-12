"""deck_build.py：按选卡计划把断言卡面抄成 Deck 卡片。"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import deck_build  # noqa: E402
import deck_check  # noqa: E402
import deck_export  # noqa: E402

CARD = """---
title: "甲-房产税看转嫁"
type: assertion
sources: []
belongs_to: []
---

# 甲-房产税看转嫁

## 问题

开征房产税后房租涨了，算不算政策失败？

## 论断

评价房产税的关键是税负能否不被转嫁给普通人。

## 条件

- 前提：目的是二次分配。
- 不代表：房产税一定不会推高房租。
- 没讲：转嫁的渠道。

## 对手

用房价涨跌判断房产税好坏的看法。

## 反证

- 如果税负主要由租户承担且无人纠正，改成：达不到二次分配目的。

## 依据

很长的论证。
"""

CLASSIC = """---
title: "乙-旧六节"
type: assertion
---

# 乙-旧六节

## 论断

旧结构的论断，
分了两行。

## 对手

某看法。

## 依据

论证。

## 条件

- 不代表：旧的不代表。

## 反证

- 如果出现反例，改成：另一个说法。

## 来源说明

旧来源。
"""

LEGACY = """---
title: "丙-三节"
type: assertion
---

# 丙-三节

## 核心论断

最老的论断。

## 逻辑推导

推导。

## 适用边界

- 只在某条件下。
"""


def vault(tmp_path):
    folder = tmp_path / "wiki" / "assertions" / "子目录"
    folder.mkdir(parents=True)
    for name, text in (("甲-房产税看转嫁", CARD), ("乙-旧六节", CLASSIC), ("丙-三节", LEGACY)):
        (folder / f"{name}.md").write_text(text, encoding="utf-8")
    (tmp_path / "wiki" / "overviews").mkdir()
    (tmp_path / "wiki" / "overviews" / "领域.md").write_text("# 领域\n", encoding="utf-8")
    return tmp_path


def plan(*cards, chain="链一"):
    return {"deck": "领域", "overview": "领域", "note": "先覆盖主干。",
            "chains": [{"name": chain, "cards": list(cards)}]}


def test_card_face_fields_become_the_card(tmp_path):
    result = deck_build.build(plan({"assertion": "甲-房产税看转嫁"}), vault(tmp_path))
    assert result["added"][0]["title"] == "开征房产税后房租涨了，算不算政策失败？"
    text = result["text"]
    assert """### 开征房产税后房租涨了，算不算政策失败？

评价房产税的关键是税负能否不被转嫁给普通人。

- 不代表：房产税一定不会推高房租。
- 反证：如果税负主要由租户承担且无人纠正，改成：达不到二次分配目的。

相关: [[甲-房产税看转嫁]]、[[领域]]
""" in text
    assert "前提" not in text and "对手" not in text and "很长的论证" not in text
    assert text.startswith("---\ndeckType: head\ndeckName: 领域\n")
    assert "# 领域\n\n先覆盖主干。\n\n## 链一\n" in text


def test_built_deck_passes_check_and_exports(tmp_path):
    root = vault(tmp_path)
    result = deck_build.build(
        plan({"assertion": "甲-房产税看转嫁"}, {"assertion": "乙-旧六节", "question": "旧断言的问题由谁写？"},
             {"assertion": "丙-三节", "question": "最老的结构能不能出卡？"}), root)
    deck = root / "wiki" / "decks" / "领域.md"
    deck.parent.mkdir(parents=True)
    deck.write_text(result["text"], encoding="utf-8")
    checked = deck_check.check_deck(deck, root / "wiki", strict=True)
    assert checked["status"] == "valid", checked["errors"]
    assert checked["card_count"] == 3
    parsed = deck_export.parse_deck(deck)
    assert [c.deck for c in parsed.cards] == ["领域::链一"] * 3
    assert "旧结构的论断，分了两行。" in parsed.cards[1].back
    assert "- 适用边界：只在某条件下。" in parsed.cards[2].back


def test_old_assertion_needs_a_question(tmp_path):
    with pytest.raises(deck_build.DeckBuildError, match="question"):
        deck_build.build(plan({"assertion": "乙-旧六节"}), vault(tmp_path))


def test_face_question_wins_over_plan_question(tmp_path):
    result = deck_build.build(plan({"assertion": "甲-房产税看转嫁", "question": "别的问法？"}), vault(tmp_path))
    assert "### 开征房产税后房租涨了，算不算政策失败？" in result["text"]
    assert result["notes"]


def test_assertion_without_negatives_is_refused(tmp_path):
    root = vault(tmp_path)
    bare = CARD.replace("- 不代表：房产税一定不会推高房租。\n", "").replace(
        "- 如果税负主要由租户承担且无人纠正，改成：达不到二次分配目的。\n", "")
    (root / "wiki" / "assertions" / "子目录" / "甲-房产税看转嫁.md").write_text(bare, encoding="utf-8")
    with pytest.raises(deck_build.DeckBuildError, match="不出卡"):
        deck_build.build(plan({"assertion": "甲-房产税看转嫁"}), root)


def test_missing_assertion(tmp_path):
    with pytest.raises(deck_build.DeckBuildError, match="找不到论断"):
        deck_build.build(plan({"assertion": "不存在"}), vault(tmp_path))


EXISTING = """---
deckType: head
deckName: 领域
deckLevel: 3
deckStatus: false
deckTemplate: ob-deck-basic++
---

# 领域

旧说明。

## 链一

### 手写的旧卡为什么留着？

手改过的内容。

- 要点。

相关: [[乙-旧六节]]

<!--ID: 1700000000000-->

## 链二

### 另一条链的卡是什么？

内容。

- 要点。

相关: [[领域]]
"""


def test_appends_into_existing_deck_and_keeps_old_cards(tmp_path):
    root = vault(tmp_path)
    deck = root / "wiki" / "decks" / "领域.md"
    deck.parent.mkdir(parents=True)
    deck.write_text(EXISTING, encoding="utf-8")
    result = deck_build.build(
        {"deck": "领域", "overview": "领域", "note": "不该写进去",
         "chains": [{"name": "链一", "cards": [{"assertion": "乙-旧六节", "question": "不会用到？"},
                                              {"assertion": "甲-房产税看转嫁"}]},
                    {"name": "链三", "cards": [{"assertion": "丙-三节", "question": "新链放哪？"}]}]},
        root)
    assert result["skipped"] == ["乙-旧六节"]
    assert [a["assertion"] for a in result["added"]] == ["甲-房产税看转嫁", "丙-三节"]
    text = result["text"]
    assert text.startswith(EXISTING.split("## 链二")[0].rstrip("\n"))
    assert "不该写进去" not in text
    chain1 = text.split("## 链一")[1].split("## 链二")[0]
    assert "<!--ID: 1700000000000-->\n\n### 开征房产税后房租涨了" in chain1
    assert chain1.endswith("相关: [[甲-房产税看转嫁]]、[[领域]]\n\n")
    assert text.index("## 链二") < text.index("## 链三")
    assert text.endswith("相关: [[丙-三节]]、[[领域]]\n")
    assert deck.read_text(encoding="utf-8") == EXISTING          # build 只算不写


def test_cli_preview_and_apply(tmp_path, capsys):
    root = vault(tmp_path)
    plan_path = root / "plan.json"
    plan_path.write_text(json.dumps(plan({"assertion": "甲-房产税看转嫁"}), ensure_ascii=False), encoding="utf-8")
    deck = root / "wiki" / "decks" / "领域.md"
    assert deck_build.main([str(plan_path), "--vault", str(root)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "preview"
    assert not deck.exists()
    assert deck_build.main([str(plan_path), "--vault", str(root), "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "applied"
    assert "### 开征房产税后房租涨了" in deck.read_text(encoding="utf-8")
    assert b"\r\n" not in deck.read_bytes()
    assert deck_build.main([str(plan_path), "--vault", str(root), "--apply"]) == 0
    assert json.loads(capsys.readouterr().out)["skipped"] == ["甲-房产税看转嫁"]


def test_deck_goes_into_the_library_of_its_map(tmp_path):
    root = vault(tmp_path)
    assert Path(deck_build.build(plan({"assertion": "甲-房产税看转嫁"}), root)["path"]) == root / "wiki/decks/领域.md"
    (root / "论断库").mkdir()
    (root / "wiki" / "assertions").rename(root / "论断库" / "assertions")
    (root / "增量库" / "投资").mkdir(parents=True)
    (root / "wiki" / "overviews").rename(root / "增量库" / "投资" / "overviews")
    assert Path(deck_build.build(plan({"assertion": "甲-房产税看转嫁"}), root)["path"]) == root / "增量库/投资/decks/领域.md"
