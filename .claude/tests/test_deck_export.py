"""deck_export.py：Deck 文件 → .apkg 牌组包。不连 Anki，只核对文件和包的内容。"""

import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import deck_export  # noqa: E402

DECK = """---
deckType: head
deckName: 领域
deckLevel: 3
deckStatus: false
deckTemplate: ob-deck-basic++
---

# 领域

说明文字，不是卡。

## 链一

### 为什么先看机制？

结论一句。

- **机制**：A 导致 B。
- 适用边界：只在 C 时。

相关: [[断言甲]]、[[wiki/overviews/领域|领域图]]

### 已经推过的卡是什么？

旧结论。

- 旧要点。

<!--ID: 1700000000000-->

## 链二

### 正面带补充时怎么分？

补充在正面。

---

背面这里。

- 要点。

```
### 代码块里的标题不算卡
```

### 空卡为什么不导出？

"""


def write(tmp_path, text=DECK, name="领域.md", newline="\n"):
    path = tmp_path / "wiki" / "decks" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


def test_parse_reads_chains_ids_and_split(tmp_path):
    deck = deck_export.parse_deck(write(tmp_path))
    assert deck.name == "领域"
    titles = [c.title for c in deck.cards]
    assert titles == ["为什么先看机制？", "已经推过的卡是什么？", "正面带补充时怎么分？"]
    first, pushed, split = deck.cards
    assert first.deck == "领域::链一" and first.note_id is None and first.status == "新增"
    assert pushed.note_id == 1700000000000 and pushed.status == "更新"
    assert "<!--ID" not in pushed.back
    assert split.deck == "领域::链二"
    assert split.front_extra == "补充在正面。"
    assert split.back.startswith("背面这里。")
    assert "代码块里的标题不算卡" in split.back
    assert any("背面为空" in w and "空卡" in w for w in deck.warnings)


def test_deck_name_falls_back_to_h1_then_filename(tmp_path):
    no_yaml = DECK.split("---\n", 2)[2]
    assert deck_export.parse_deck(write(tmp_path, no_yaml, "a.md")).name == "领域"
    no_h1 = no_yaml.replace("# 领域\n", "")
    assert deck_export.parse_deck(write(tmp_path, no_h1, "文件名.md")).name == "文件名"


def test_duplicate_id_is_an_error(tmp_path):
    text = DECK.replace("- 适用边界：只在 C 时。", "- 适用边界：只在 C 时。\n\n<!--ID: 1700000000000-->")
    with pytest.raises(deck_export.DeckExportError, match="同一个 ID"):
        deck_export.parse_deck(write(tmp_path, text))


def test_markdown_to_html():
    out = deck_export.markdown_to_html(
        "结论 **加粗** 和 `代码` <script>\n\n- 一\n  - 一点一\n- 二 [[页|别名]]\n\n相关: [[a/断言甲]]、[[乙#节]]"
    )
    assert "<p>结论 <b>加粗</b> 和 <code>代码</code> &lt;script&gt;</p>" in out
    assert out.count("<ul>") == 2 and out.count("</ul>") == 2
    assert "<li>二 别名" in out
    assert '<div class="related">相关：断言甲、乙</div>' in out
    assert "[[" not in out


def test_assign_ids_writes_markers_like_the_plugin(tmp_path):
    path = write(tmp_path)
    deck = deck_export.parse_deck(path)
    assert deck_export.assign_ids([deck], now_ms=1800000000000) == 2
    text = path.read_text(encoding="utf-8")
    assert "相关: [[断言甲]]、[[wiki/overviews/领域|领域图]]\n\n<!--ID: 1800000000000-->\n\n### 已经推过的卡是什么？" in text
    assert "<!--ID: 1700000000000-->" in text                      # 已有的不动
    assert "\n<!--ID: 1800000000001-->\n" in text
    again = deck_export.parse_deck(path)
    assert [c.note_id for c in again.cards] == [1800000000000, 1700000000000, 1800000000001]
    assert [c.back for c in again.cards] == [c.back for c in deck_export.parse_deck(path).cards]
    assert deck_export.assign_ids([again]) == 0                    # 第二次没有新卡
    assert path.read_text(encoding="utf-8") == text


def test_assign_ids_keeps_crlf(tmp_path):
    path = write(tmp_path, newline="\r\n")
    deck_export.assign_ids([deck_export.parse_deck(path)], now_ms=1800000000000)
    raw = path.read_bytes()
    assert b"\r\n<!--ID: 1800000000000-->\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")


def read_package(path):
    with zipfile.ZipFile(path) as package:
        assert sorted(package.namelist()) == ["collection.anki2", "media"]
        assert package.read("media") == b"{}"
        db = path.parent / f"{path.stem}.anki2"
        db.write_bytes(package.read("collection.anki2"))
    con = sqlite3.connect(db)
    try:
        assert con.execute("pragma integrity_check").fetchone() == ("ok",)
        col = con.execute("select ver, models, decks from col").fetchone()
        notes = con.execute("select id, guid, mid, flds, sfld from notes order by id").fetchall()
        cards = con.execute("select id, nid, did, ord, type, queue from cards order by id").fetchall()
    finally:
        con.close()
    return col, notes, cards


def test_build_apkg(tmp_path):
    path = write(tmp_path)
    deck = deck_export.parse_deck(path)
    deck_export.assign_ids([deck], now_ms=1800000000000)
    out = tmp_path / "out" / "领域.apkg"
    result = deck_export.build_apkg([deck], out, now=1800000000)
    assert result["cards"] == 3
    (ver, models, decks), notes, cards = read_package(out)
    assert ver == 11
    model = json.loads(models)[str(deck_export.MODEL_ID)]
    assert [f["name"] for f in model["flds"]] == ["正面", "背面"]
    names = {d["name"]: int(i) for i, d in json.loads(decks).items()}
    assert {"Default", "领域", "领域::链一", "领域::链二"} <= set(names)
    assert names["领域::链一"] == deck_export.deck_id("领域::链一")
    assert [n[1] for n in notes] == ["llmwiki-1700000000000", "llmwiki-1800000000000", "llmwiki-1800000000001"]
    by_id = {n[0]: n for n in notes}
    front, back = by_id[1800000000000][3].split("\x1f")
    assert front == "为什么先看机制？" and by_id[1800000000000][4] == "为什么先看机制？"
    assert "<b>机制</b>" in back and "相关：断言甲、领域图" in back
    front, back = by_id[1800000000001][3].split("\x1f")
    assert "补充在正面" in front and "背面这里" in back and "补充在正面" not in back
    assert all(c[0] == c[1] and c[3] == 0 and c[4] == 0 for c in cards)
    did = {c[1]: c[2] for c in cards}
    assert did[1700000000000] == names["领域::链一"] and did[1800000000001] == names["领域::链二"]


def test_build_apkg_refuses_cards_without_id(tmp_path):
    deck = deck_export.parse_deck(write(tmp_path))
    with pytest.raises(deck_export.DeckExportError, match="没有 ID"):
        deck_export.build_apkg([deck], tmp_path / "x.apkg")


def test_reexport_keeps_identity(tmp_path):
    path = write(tmp_path)
    deck_export.assign_ids([deck_export.parse_deck(path)], now_ms=1800000000000)
    first = tmp_path / "1.apkg"
    second = tmp_path / "2.apkg"
    deck_export.build_apkg([deck_export.parse_deck(path)], first, now=1800000000)
    path.write_text(path.read_text(encoding="utf-8").replace("结论一句。", "改过的结论。"), encoding="utf-8")
    deck_export.build_apkg([deck_export.parse_deck(path)], second, now=1800000100)
    _, notes1, cards1 = read_package(first)
    _, notes2, cards2 = read_package(second)
    assert [n[:3] for n in notes1] == [n[:3] for n in notes2]       # 同 ID、同 guid、同笔记类型
    assert [c[:3] for c in cards1] == [c[:3] for c in cards2]       # 同牌组
    assert notes1 != notes2


def test_cli_preview_writes_nothing(tmp_path, capsys):
    path = write(tmp_path)
    before = path.read_bytes()
    assert deck_export.main(["--vault", str(tmp_path), "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "preview"
    assert result["decks"][0]["new"] == 2 and result["decks"][0]["update"] == 1
    assert path.read_bytes() == before
    assert not (tmp_path / ".claude").exists()


def test_cli_apply_writes_ids_and_package(tmp_path, capsys):
    path = write(tmp_path)
    other = DECK.replace("deckName: 领域", "deckName: 另一个").replace("<!--ID: 1700000000000-->", "")
    write(tmp_path, other, "另一个.md")
    assert deck_export.main(["--vault", str(tmp_path), "--apply", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["assigned"] == 5
    out = Path(result["out"])
    assert out == tmp_path / ".claude" / "staging" / "deck" / f"{tmp_path.name}.apkg"
    _, notes, _ = read_package(out)
    assert len(notes) == 6
    assert path.read_text(encoding="utf-8").count("<!--ID:") == 3


def test_same_id_in_two_files_is_an_error(tmp_path, capsys):
    write(tmp_path)
    write(tmp_path, DECK.replace("deckName: 领域", "deckName: 另一个"), "另一个.md")
    assert deck_export.main(["--vault", str(tmp_path)]) == 1
    assert "同时出现在" in capsys.readouterr().out


def test_cli_missing_file_is_error(tmp_path, capsys):
    assert deck_export.main(["--vault", str(tmp_path), "wiki/decks/没有.md"]) == 1
    assert "文件不存在" in capsys.readouterr().out
