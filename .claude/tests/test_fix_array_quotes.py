#!/usr/bin/env python3
"""fix_array_quotes.py 的保真测试：只改目标数组项，不动 BOM / 换行 / 末尾换行。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import fix_array_quotes as fixer  # noqa: E402

BOM = "﻿"

FM_UNQUOTED = (
    "---\n"
    'title: "页面"\n'
    "type: assertion\n"
    "sources:\n"
    "  - [[来源.md]]\n"
    "last_updated: 2026-09-19\n"
    "---\n"
    "正文\n"
)


def _write_wiki(tmp_path, name, raw_bytes):
    wiki = tmp_path / "wiki"
    wiki.mkdir(exist_ok=True)
    path = wiki / name
    path.write_bytes(raw_bytes)
    return wiki, path


# ---- helper 级：字节保真 ------------------------------------------------------

def test_quotes_are_added_to_wikilink_item():
    fixed, changes = fixer.fix_frontmatter_quotes(FM_UNQUOTED)

    assert len(changes) == 1
    assert '  - "[[来源.md]]"\n' in fixed


def test_crlf_is_preserved():
    fixed, changes = fixer.fix_frontmatter_quotes(FM_UNQUOTED.replace("\n", "\r\n"))

    assert len(changes) == 1
    assert "\r\n" in fixed
    assert fixed.count("\n") == fixed.count("\r\n")


def test_bom_is_preserved():
    fixed, _ = fixer.fix_frontmatter_quotes(BOM + FM_UNQUOTED)

    assert fixed.startswith(BOM)


def test_trailing_newline_presence_is_preserved():
    with_trailing, _ = fixer.fix_frontmatter_quotes(FM_UNQUOTED)
    without_trailing, _ = fixer.fix_frontmatter_quotes(FM_UNQUOTED.rstrip("\n"))

    assert with_trailing.endswith("\n")
    assert not without_trailing.endswith("\n")


def test_already_correct_file_is_returned_unchanged():
    """无修改时也必须原样返回——不能顺手把 CRLF 归一化成 LF。"""
    source = BOM + FM_UNQUOTED.replace("[[来源.md]]", '"[[来源.md]]"').replace("\n", "\r\n")

    fixed, changes = fixer.fix_frontmatter_quotes(source)

    assert changes == []
    assert fixed == source


def test_mixed_line_endings_are_preserved_when_fixing():
    source = "---\r\ntitle: \"页面\"\ntype: assertion\r\nsources:\r\n  - [[来源.md]]\r\n---\n正文\r"
    fixed, changes = fixer.fix_frontmatter_quotes(source)
    assert len(changes) == 1
    assert fixed == source.replace("  - [[来源.md]]", '  - "[[来源.md]]"')


def test_lone_cr_and_missing_final_newline_are_preserved():
    source = "---\rtitle: \"页面\"\rtype: assertion\rsources:\r  - [[来源.md]]\r---"
    fixed, changes = fixer.fix_frontmatter_quotes(source)
    assert len(changes) == 1
    assert fixed.endswith("---")
    assert "\r  - \"[[来源.md]]\"\r" in fixed


def test_plain_path_item_is_quoted_too():
    text = FM_UNQUOTED.replace("  - [[来源.md]]\n", "  - raw/digest/来源.md\n")
    fixed, changes = fixer.fix_frontmatter_quotes(text)
    assert len(changes) == 1
    assert '  - "raw/digest/来源.md"\n' in fixed


def test_trailing_comment_is_kept_outside_quotes():
    text = FM_UNQUOTED.replace("  - [[来源.md]]\n", "  - [[来源.md]] # 备注\n")

    fixed, changes = fixer.fix_frontmatter_quotes(text)

    assert len(changes) == 1
    assert '  - "[[来源.md]]" # 备注\n' in fixed


def test_non_target_fields_are_untouched():
    text = (
        "---\n"
        'title: "页面"\n'
        "type: assertion\n"
        "tags:\n"
        "  - 标签\n"
        "sources:\n"
        '  - "[[来源.md]]"\n'
        "last_updated: 2026-09-19\n"
        "---\n"
    )

    fixed, changes = fixer.fix_frontmatter_quotes(text)

    assert changes == []
    assert fixed == text


# ---- main 级：dry-run 与写盘 -------------------------------------------------

def _run_main(monkeypatch, argv):
    monkeypatch.setattr("sys.argv", ["fix_array_quotes.py"] + argv)
    fixer.main()


def test_dry_run_does_not_modify_files(tmp_path, monkeypatch, capsys):
    wiki, path = _write_wiki(tmp_path, "页面.md", FM_UNQUOTED.encode("utf-8"))
    before = path.read_bytes()

    _run_main(monkeypatch, [str(wiki), "--dry-run"])

    assert path.read_bytes() == before
    assert "DRY-RUN" in capsys.readouterr().out


def test_main_preserves_crlf_and_bom_when_fixing(tmp_path, monkeypatch):
    raw = (BOM + FM_UNQUOTED.replace("\n", "\r\n")).encode("utf-8")
    wiki, path = _write_wiki(tmp_path, "页面.md", raw)

    _run_main(monkeypatch, [str(wiki)])

    data = path.read_bytes()
    assert data.startswith(BOM.encode("utf-8"))
    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n")
    assert '  - "[[来源.md]]"'.encode("utf-8") in data


def test_main_leaves_correct_file_byte_identical(tmp_path, monkeypatch):
    raw = "﻿" + FM_UNQUOTED.replace("[[来源.md]]", '"[[来源.md]]"').replace(
        "\n", "\r\n"
    )
    wiki, path = _write_wiki(tmp_path, "页面.md", raw.encode("utf-8"))
    before = path.read_bytes()

    _run_main(monkeypatch, [str(wiki)])

    assert path.read_bytes() == before
