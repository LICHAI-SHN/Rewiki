"""concept_backlink.py：--cards 列卡；只在依据里找、跳过已有链接和代码、每页一个候选、确认过的编号才写、原样保留文件。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import concept_backlink  # noqa: E402

CARD = """---
title: "认知算力"
type: concept
sources:
  - "[[深度工作.md]]"
belongs_to:
  - "[[注意力]]"
aliases:
  - "注意力资源"
last_updated: 2026-12-01
---

# 认知算力
"""


def page(claim, basis, see_also=""):
    return f"""---
title: "x"
type: assertion
sources:
  - "[[深度工作.md]]"
belongs_to: []
last_updated: 2026-11-01
---

## 论断

{claim}

## 依据

{basis}

## 另见

{see_also}
"""


def write(root, rel, text, newline="\n"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text.replace("\n", newline))
    return path


def vault(tmp_path):
    write(tmp_path, "wiki/concepts/注意力/认知算力.md", CARD)
    return tmp_path


def run(root, *args, capsys):
    code = concept_backlink.main(["wiki/concepts/注意力/认知算力.md", "--root", str(root), *args])
    return code, json.loads(capsys.readouterr().out)


def test_lists_first_hit_in_basis_only(tmp_path, capsys):
    root = vault(tmp_path)
    write(root, "wiki/assertions/_inbox/a.md",
          page("认知算力有限。", "切换任务会消耗认知算力。后面又提到认知算力。", "认知算力也在这里"))
    code, out = run(root, capsys=capsys)
    assert code == 0
    assert out["terms"] == ["认知算力", "注意力资源"]
    [item] = out["candidates"]
    assert item["id"] == 1 and item["section"] == "依据" and item["term"] == "认知算力"
    assert item["line"] == 16
    assert "消耗【认知算力】。后面" in item["context"]
    assert item["link"] == "[[认知算力]]"


def test_alias_and_cli_alias_use_display_text(tmp_path, capsys):
    root = vault(tmp_path)
    write(root, "wiki/assertions/_inbox/a.md", page("x", "深度工作靠注意力资源。"))
    write(root, "wiki/assertions/_inbox/b.md", page("x", "这需要 cognitive load 的管理，而不是 overload。"))
    code, out = run(root, "--alias", "cognitive load", capsys=capsys)
    assert [c["link"] for c in out["candidates"]] == ["[[认知算力|注意力资源]]", "[[认知算力|cognitive load]]"]


def test_skips_links_code_headings_and_partial_english_words(tmp_path, capsys):
    root = vault(tmp_path)
    basis = "\n".join([
        "### 认知算力的来源",
        "见 [[别的页|认知算力]] 和 [认知算力](http://x/认知算力)。",
        "代码 `认知算力` 不算。",
        "```",
        "认知算力",
        "```",
        "gpu 不算 gpus。",
    ])
    write(root, "wiki/assertions/_inbox/a.md", page("x", basis))
    code, out = run(root, "--alias", "gpu", capsys=capsys)
    [item] = out["candidates"]
    assert item["term"] == "gpu" and "【gpu】 不算 gpus" in item["context"]


def test_page_already_linking_the_card_is_reported_not_listed(tmp_path, capsys):
    root = vault(tmp_path)
    write(root, "wiki/assertions/_inbox/a.md", page("x", "已经链过 [[认知算力]]，这里的认知算力不再列。"))
    code, out = run(root, capsys=capsys)
    assert out["candidates"] == []
    assert out["linked"] == ["wiki/assertions/_inbox/a.md"]


def test_longest_term_wins_at_same_position(tmp_path, capsys):
    root = vault(tmp_path)
    write(root, "wiki/assertions/_inbox/a.md", page("x", "认知算力有上限。"))
    code, out = run(root, "--alias", "认知", capsys=capsys)
    assert out["candidates"][0]["term"] == "认知算力"


def test_legacy_reasoning_section_is_searched(tmp_path, capsys):
    root = vault(tmp_path)
    text = page("x", "无关").replace("## 依据\n\n无关", "## 逻辑推导\n\n切换消耗认知算力。")
    write(root, "wiki/assertions/旧/a.md", text)
    code, out = run(root, capsys=capsys)
    assert out["candidates"][0]["section"] == "逻辑推导"


def test_read_only_without_apply(tmp_path, capsys):
    root = vault(tmp_path)
    path = write(root, "wiki/assertions/_inbox/a.md", page("x", "消耗认知算力。"))
    before = path.read_bytes()
    run(root, capsys=capsys)
    assert path.read_bytes() == before


def test_apply_writes_only_chosen_and_keeps_crlf_and_bom(tmp_path, capsys):
    root = vault(tmp_path)
    a = write(root, "wiki/assertions/_inbox/a.md", "﻿" + page("x", "消耗认知算力。"), newline="\r\n")
    b = write(root, "wiki/assertions/_inbox/b.md", page("x", "依靠注意力资源。"))
    b_before = b.read_bytes()
    code, out = run(root, "--apply", "1", capsys=capsys)
    assert code == 0
    assert out["applied"] == [{"id": 1, "page": "wiki/assertions/_inbox/a.md", "link": "[[认知算力]]"}]
    raw = a.read_bytes()
    assert raw.startswith("﻿".encode("utf-8"))
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")
    assert "消耗[[认知算力]]。" in raw.decode("utf-8")
    assert "last_updated: 2026-11-01" in raw.decode("utf-8")
    assert b.read_bytes() == b_before


def test_apply_unknown_id_writes_nothing(tmp_path, capsys):
    root = vault(tmp_path)
    path = write(root, "wiki/assertions/_inbox/a.md", page("x", "消耗认知算力。"))
    before = path.read_bytes()
    code, out = run(root, "--apply", "1", "9", capsys=capsys)
    assert code == 1
    assert out["problems"] == ["编号 9 不在这次的候选里"]
    assert path.read_bytes() == before


def test_missing_card_is_a_problem(tmp_path, capsys):
    code = concept_backlink.main(["wiki/concepts/没有.md", "--root", str(tmp_path)])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and out["problems"]


def test_cards_lists_every_concept_with_aliases(tmp_path, capsys):
    root = vault(tmp_path)
    write(root, "wiki/concepts/_shared/中间势力.md", '---\ntitle: "中间势力"\ntype: concept\n---\n')
    write(root, "wiki/concepts/_shared/index.md", "# 目录\n")
    code = concept_backlink.main(["--cards", "--root", str(root)])
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    assert out["cards"] == [
        {"name": "中间势力", "path": "wiki/concepts/_shared/中间势力.md", "aliases": []},
        {"name": "认知算力", "path": "wiki/concepts/注意力/认知算力.md", "aliases": ["注意力资源"]},
    ]


def grouped_vault(tmp_path):
    root = vault(tmp_path)
    for name, owner in (("a", "统一战线"), ("b", "统一战线"), ("c", "土地革命"), ("d", "统一战线"), ("e", "")):
        text = page("x", "消耗认知算力。")
        write(root, f"wiki/assertions/{name}.md",
              text.replace("belongs_to: []", f'belongs_to:\n  - "[[{owner}-v2]]"\n  - "[[别的图]]"') if owner else text)
    return root


def test_groups_follow_first_map(tmp_path, capsys):
    code, out = run(grouped_vault(tmp_path), capsys=capsys)
    assert out["groups"] == [
        {"group": "土地革命", "count": 1, "first": 1, "last": 1},
        {"group": "统一战线", "count": 3, "first": 2, "last": 4},
        {"group": "还没进图", "count": 1, "first": 5, "last": 5},
    ]
    assert [c["page"][-4] for c in out["candidates"]] == ["c", "a", "b", "d", "e"]


def test_apply_all_with_exclude_and_range(tmp_path, capsys):
    root = grouped_vault(tmp_path)
    code, out = run(root, "--apply", "all", "--exclude", "2-3", capsys=capsys)
    assert code == 0
    assert [a["id"] for a in out["applied"]] == [1, 4, 5]
    assert "[[认知算力]]" in (root / "wiki/assertions/d.md").read_text(encoding="utf-8")
    assert "[[认知算力]]" not in (root / "wiki/assertions/a.md").read_text(encoding="utf-8")


def test_apply_range_and_bad_token(tmp_path, capsys):
    root = grouped_vault(tmp_path)
    code, out = run(root, "--apply", "2-3", "x", capsys=capsys)
    assert code == 1 and out["problems"] == ["看不懂的编号写法：x"] and out["applied"] == []
    code, out = run(root, "--apply", "2-3", capsys=capsys)
    assert [a["id"] for a in out["applied"]] == [2, 3]
