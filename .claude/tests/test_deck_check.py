"""Deck Core 结构检查器的确定性测试。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import deck_check  # noqa: E402


VALID_FRONTMATTER = """---
deckType: head
deckName: 领域
deckLevel: 3
deckStatus: false
deckTemplate: ob-deck-basic++
---
"""


def card(title: str, target: str = "断言") -> str:
    return f"""### {title}

核心结论：这是一个带边界的结论。

机制/关系：
- 支撑要点。

适用边界：只在当前情境下使用。

相关: [[{target}]]
"""


def valid_deck() -> str:
    return VALID_FRONTMATTER + """
# 领域

## 链一

""" + card("为什么要先识别机制？") + """
## 链二

""" + card("如何在新情境中调用？") + """

## 链三

""" + card("什么情况下需要设边界？") + """

## 链四

""" + card("为何要通过输出验证？")


def write_deck(tmp_path, text: str, wiki: str = "断言"):
    deck = tmp_path / "decks" / "领域.md"
    deck.parent.mkdir(parents=True)
    (tmp_path / "wiki" / "assertions").mkdir(parents=True)
    (tmp_path / "wiki" / "assertions" / f"{wiki}.md").write_text("# 回源\n", encoding="utf-8")
    deck.write_text(text, encoding="utf-8")
    return deck, tmp_path / "wiki"


def test_valid_core_deck_passes(tmp_path):
    deck, wiki = write_deck(tmp_path, valid_deck())
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"
    assert result["card_count"] == 4
    assert result["chain_count"] == 4


def test_path_qualified_wikilink_target_passes(tmp_path):
    text = valid_deck().replace("[[断言]]", "[[wiki/assertions/断言|断言]]")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"


def test_small_core_deck_passes_without_card_quota(tmp_path):
    text = VALID_FRONTMATTER + "\n# 领域\n\n## 链一\n\n" + card("为什么要识别机制？")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"
    assert result["card_count"] == 1


def test_large_core_deck_passes_without_card_quota(tmp_path):
    text = valid_deck() + "".join(card(f"如何识别关系{i}？") for i in range(5))
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"
    assert result["card_count"] == 9


def test_deck_without_real_cards_fails(tmp_path):
    text = VALID_FRONTMATTER + "\n# 领域\n\n## 链一\n"
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "invalid"
    assert "至少需要一张真实卡片" in result["errors"]


def test_chain_without_card_is_not_a_coverage_gate(tmp_path):
    text = valid_deck() + "\n## 尚未制卡的链\n"
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"
    assert result["chain_count"] == 5
    assert result["card_count"] == 4


def test_missing_bullets_and_related_link_fail(tmp_path):
    text = VALID_FRONTMATTER + """
# 领域

## 链一

### 为什么要识别机制？

只有结论，没有支撑和回源。

## 链二

""" + card("如何调用机制？") + """
## 链三

""" + card("什么情况下设边界？") + """
## 链四

""" + card("为何需要变式？")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert any("支撑要点" in error for error in result["errors"])
    assert any("相关回源" in error for error in result["errors"])


def test_template_comments_fail(tmp_path):
    deck, wiki = write_deck(tmp_path, valid_deck() + "\n%% 不应出现在正式 Deck %%\n")
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert any("模板注释" in error for error in result["errors"])


def test_duplicate_h3_fails(tmp_path):
    text = valid_deck().replace("## 链二\n\n" + card("如何在新情境中调用？"), "## 链二\n\n" + card("为什么要先识别机制？"))
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert any("标题重复" in error for error in result["errors"])


def test_anki_id_marker_is_allowed(tmp_path):
    deck, wiki = write_deck(tmp_path, valid_deck().replace("# 领域", "# 领域\n<!--ID: 42-->"))
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "valid"


def test_missing_wikilink_target_fails(tmp_path):
    deck, wiki = write_deck(tmp_path, valid_deck(), wiki="存在")
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert any("目标不存在" in error for error in result["errors"])


# ---- 相关回源字段必须是含 wikilink 的明确字段行 -------------------------------

def test_related_field_without_wikilink_fails(tmp_path):
    """`相关: 无` 不是回源，不能通过。"""
    text = valid_deck().replace("相关: [[断言]]", "相关: 无")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "invalid"
    assert any("相关回源" in error for error in result["errors"])


def test_negated_related_field_fails(tmp_path):
    """`不相关: 无` 不是 `相关:` 字段，不能冒充回源。"""
    text = valid_deck().replace("相关: [[断言]]", "不相关: 无")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "invalid"
    assert any("相关回源" in error for error in result["errors"])


def test_related_field_inside_prose_does_not_count(tmp_path):
    """正文里顺带提到"相关:"不算字段行，必须能解析出 wikilink。"""
    text = valid_deck().replace("相关: [[断言]]", "这里讨论相关: 但没给链接")
    deck, wiki = write_deck(tmp_path, text)
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "invalid"


# ---- strict 模式下 Wiki 缺失/为空同样 invalid --------------------------------

def test_missing_wiki_root_fails_in_strict(tmp_path):
    deck, _ = write_deck(tmp_path, valid_deck())
    result = deck_check.check_deck(deck, tmp_path / "不存在的wiki", strict=True)
    assert result["status"] == "invalid"
    assert any("Wiki" in error for error in result["errors"])


def test_empty_wiki_root_fails_in_strict(tmp_path):
    """Wiki 存在但没有内容页 → 无法回源，strict 下 invalid 而不是 warning。"""
    deck, wiki = write_deck(tmp_path, valid_deck())
    for path in wiki.rglob("*.md"):
        path.unlink()
    result = deck_check.check_deck(deck, wiki, strict=True)
    assert result["status"] == "invalid"


def test_missing_wiki_root_is_warning_in_non_strict(tmp_path):
    deck, _ = write_deck(tmp_path, valid_deck())
    result = deck_check.check_deck(deck, tmp_path / "不存在的wiki", strict=False)
    assert result["warnings"]
    assert not any("Wiki" in error for error in result["errors"])


# ---- CLI 默认执行结构与回源门，不以卡数验收 ----------------------------------

def _run_cli(monkeypatch, capsys, argv):
    monkeypatch.setattr("sys.argv", ["deck_check.py"] + argv)
    code = deck_check.main()
    return code, capsys.readouterr().out


def test_cli_default_does_not_enforce_card_quota(tmp_path, monkeypatch, capsys):
    """CLI 默认严格检查回源，但不把首次提案软预算变成卡数门。"""
    text = VALID_FRONTMATTER + """
# 领域

## 链一

""" + card("为什么要先识别机制？")
    deck, _ = write_deck(tmp_path, text)
    code, out = _run_cli(monkeypatch, capsys, [str(deck), "--wiki-root", str(tmp_path / "wiki")])
    assert code == 0
    assert "4—8" not in out


def test_cli_default_requires_available_wiki(tmp_path, monkeypatch, capsys):
    deck, _ = write_deck(tmp_path, valid_deck())
    code, out = _run_cli(monkeypatch, capsys, [str(deck), "--wiki-root", str(tmp_path / "缺失")])
    assert code == 1
    assert "无法校验回源双链" in out


def test_cli_diagnostic_flag_warns_on_missing_wiki(tmp_path, monkeypatch, capsys):
    """非严格诊断保留结构门，Wiki 缺失仅告警。"""
    text = VALID_FRONTMATTER + """
# 领域

## 链一

""" + card("为什么要先识别机制？")
    deck, _ = write_deck(tmp_path, text)
    code, out = _run_cli(
        monkeypatch, capsys,
        [str(deck), "--wiki-root", str(tmp_path / "缺失"), "--no-strict"],
    )
    assert code == 0
    assert "无法校验回源双链" in out


def test_cli_strict_flag_still_accepted(tmp_path, monkeypatch, capsys):
    """原有 --strict 调用继续兼容。"""
    deck, _ = write_deck(tmp_path, valid_deck())
    code, _ = _run_cli(monkeypatch, capsys, [str(deck), "--wiki-root", str(tmp_path / "wiki"), "--strict"])
    assert code == 0


def test_question_mark_title_passes_without_question_word(tmp_path):
    """卡面的「问题」是问句，不一定带“为什么”这类词，以问号结尾也算。"""
    text = VALID_FRONTMATTER + "\n# 领域\n\n## 链一\n\n" + card("房租涨了，算不算政策失败？")
    deck, wiki = write_deck(tmp_path, text)
    assert deck_check.check_deck(deck, wiki, strict=True)["status"] == "valid"
    text = VALID_FRONTMATTER + "\n# 领域\n\n## 链一\n\n" + card("房租涨了算政策失败")
    deck2 = tmp_path / "decks" / "领域.md"
    deck2.write_text(text, encoding="utf-8")
    assert deck_check.check_deck(deck2, wiki, strict=True)["status"] == "invalid"
