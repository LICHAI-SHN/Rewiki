"""sync_member_props.py：与 belongs_to 对位的 chain_role、attribution 两个列表属性。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import sync_member_props as smp  # noqa: E402
from wikilib import MEMBER_COLUMNS, parse_frontmatter, write_csv_table  # noqa: E402

PAGE = """---
title: "{name}"
type: assertion
sources:
  - "[[src.md]]"
belongs_to:{owners}
last_updated: 2026-12-03
tags: [甲]
---

## 论断

论断：带“引号”和 [[双链]]。
"""
OVERVIEW = """---
title: "{name}"
type: overview
last_updated: 2026-12-03{extra}
---

## 核心追问

问？
"""


def write(root, rel, text, newline="\n"):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


def assertion(root, folder, name, owners, newline="\n"):
    block = "".join(f'\n  - "{o}"' for o in owners) if owners else " []"
    return write(root, f"wiki/assertions/{folder}/{name}.md", PAGE.format(name=name, owners=block), newline)


def overview(root, name, rows, extra=""):
    write(root, f"wiki/overviews/{name}.md", OVERVIEW.format(name=name, extra=extra))
    write_csv_table(root / f"wiki/overviews/{name}.csv", MEMBER_COLUMNS,
                    [dict(zip(MEMBER_COLUMNS, (n, role, "raw/digest/a.md", why))) for n, role, why in rows])


def run(root, *args):
    return smp.main(["--root", str(root), *args])


def output(capsys):
    return json.loads(capsys.readouterr().out)


def fields(path):
    return parse_frontmatter(path.read_text(encoding="utf-8")).fields


# ───────── 属性 ─────────

def test_single_owner_gets_one_item_lists_and_nothing_else_changes(tmp_path, capsys):
    page = assertion(tmp_path, "领域A", "甲", ["[[领域A]]"])
    before = page.read_text(encoding="utf-8")
    overview(tmp_path, "领域A", [("甲", "链A／核心", '支持“X”, 含 "英文引号" 和 \\ 反斜杠')])

    assert run(tmp_path) == 0

    f = fields(page)
    assert f["chain_role"] == ["链A／核心"] and len(f["attribution"]) == 1
    after = page.read_text(encoding="utf-8")
    added = after[after.index("chain_role:"):after.index("last_updated:")]
    assert after.replace(added, "") == before                   # 只多了两个属性，插在 belongs_to 之后
    assert output(capsys)["pages"] == ["wiki/assertions/领域A/甲.md"]


def test_multi_owner_lists_line_up_with_belongs_to(tmp_path):
    page = assertion(tmp_path, "_shared", "甲", ["[[领域B]]", "[[领域A]]"])
    overview(tmp_path, "领域A", [("甲", "链A／扩展", "限定 A")])
    overview(tmp_path, "领域B", [("甲", "链一／核心", "支持 B")])

    run(tmp_path)

    f = fields(page)
    assert f["belongs_to"] == ["[[领域B]]", "[[领域A]]"]
    assert f["chain_role"] == ["链一／核心", "链A／扩展"]
    assert f["attribution"] == ["支持 B", "限定 A"]


def test_member_missing_from_csv_gets_an_empty_slot_and_is_reported(tmp_path, capsys):
    page = assertion(tmp_path, "_shared", "甲", ["领域A", "领域B"])
    overview(tmp_path, "领域A", [("甲", "链A／核心", "依据")])
    overview(tmp_path, "领域B", [])

    run(tmp_path)

    assert fields(page)["chain_role"] == ["链A／核心", ""]
    assert output(capsys)["missing"] == [{"assertion": "甲", "domain": "领域B"}]
    assert run(tmp_path, "--check") == 1                       # 占位的项一直算问题


def test_unplaced_assertions_are_not_touched(tmp_path):
    page = assertion(tmp_path, "_inbox", "乙", [])
    before = page.read_bytes()
    assertion(tmp_path, "领域A", "甲", ["领域A"])
    overview(tmp_path, "领域A", [("甲", "链A／核心", "依据"), ("乙", "链A／扩展", "依据")])

    run(tmp_path)

    assert page.read_bytes() == before


def test_superseded_map_does_not_take_part(tmp_path):
    page = assertion(tmp_path, "领域A", "甲", ["领域A"])
    overview(tmp_path, "领域A", [("甲", "旧链／核心", "旧依据")], extra='\nsuperseded_by: "[[领域A-v2]]"')
    overview(tmp_path, "领域A-v2", [("甲", "新链／核心", "新依据")], extra='\nrevises: "[[领域A]]"')

    run(tmp_path)

    assert fields(page)["chain_role"] == ["新链／核心"] and fields(page)["attribution"] == ["新依据"]


def test_second_run_changes_nothing_and_check_passes(tmp_path, capsys):
    page = assertion(tmp_path, "领域A", "甲", ["领域A"], newline="\r\n")
    overview(tmp_path, "领域A", [("甲", "链A／核心", "依据")])
    run(tmp_path)
    first = page.read_bytes()
    capsys.readouterr()

    assert run(tmp_path) == 0 and output(capsys)["pages"] == []
    assert page.read_bytes() == first
    assert '\r\nchain_role:\r\n  - "链A／核心"\r\n'.encode("utf-8") in first
    assert run(tmp_path, "--check") == 0


def test_check_reports_without_writing(tmp_path, capsys):
    page = assertion(tmp_path, "领域A", "甲", ["领域A"])
    before = page.read_bytes()
    overview(tmp_path, "领域A", [("甲", "链A／核心", "依据")])

    assert run(tmp_path, "--check") == 1

    out = output(capsys)
    assert out["pages"] == ["wiki/assertions/领域A/甲.md"] and not out["applied"]
    assert page.read_bytes() == before
