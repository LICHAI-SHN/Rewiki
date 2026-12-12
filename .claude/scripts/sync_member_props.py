#!/usr/bin/env python3
"""论断页的两个派生属性 chain_role（链与角色）、attribution（归因依据），和指针表的“图”列。规则见 .claude/contract.md「论断」「指针表」。

两个属性都是列表，项数和顺序与该论断的 belongs_to 一致：第 i 项是 belongs_to 第 i 个领域当前有效的那张图
在成员表 CSV 里的值，不加前缀。读一条论断时，从这两个属性就能看到它在哪条链、起什么作用、凭什么归进来。
那张图的 CSV 里没有这条论断（或这个领域没有当前有效的图）时，这一项写空字符串占位，并报在 missing 里。
只写 belongs_to 非空的论断（已落位的）；belongs_to 为空的不动。被取代的旧版图不参与。
改属性时 frontmatter 其余各行和正文一个字节都不动；跑两遍没有差异。
总库里 增量库/{脉络}/assertions/指针表.csv 的“图”列照论断的 belongs_to 填，用 `；` 隔开；表格本身读不了的不碰。

用法:
  python -X utf8 sync_member_props.py                # 同步
  python -X utf8 sync_member_props.py --check        # 只报告不写
  python -X utf8 sync_member_props.py --root 库根目录  # 默认本仓库根目录
输出 JSON，固定字段：pages（要改或改了属性的论断页）、missing（[{assertion, domain}]，占了空位的项）、
pointers（要改或改了的指针表）、problems、applied。--check 时有要改的、有 missing 或 problems，退出码为 1。
"""

import argparse
import json
import re
import sys
from pathlib import Path

from wikilib import MEMBER_COLUMNS, POINTER_COLUMNS, as_list, domain_of, load_pages, member_name, members_csv, owners_of, \
    page_name, pages_root, pointer_tables, read_csv_table, ref, shown, write_csv_table

ROOT = Path(__file__).resolve().parents[2]
PROPS = {"chain_role": "链与角色", "attribution": "归因依据"}      # 属性 → 成员表 CSV 的列
KEY_LINE_RE = re.compile(r"^([A-Za-z_][\w-]*):")


# ───────── 论断页的属性 ─────────

def _quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def set_props(text, values):
    """把 values（{属性: 列表}）写进 frontmatter，返回新全文；没有 frontmatter 时返回 None。

    已有的这几个属性在原位置替换；都没有时插在 belongs_to 那一块之后，没有 belongs_to 就插在 frontmatter 末尾。
    其余各行原样保留，换行符跟着文件走。
    """
    bom = "﻿" if text.startswith("﻿") else ""
    lines = text[len(bom):].splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return None
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return None
    nl = "\r\n" if lines[0].endswith("\r\n") else "\n"

    def block_end(i):
        """第 i 行的键连同它的列表项、缩进续行一直到哪一行（不含）。"""
        j = i + 1
        while j < end and lines[j].strip() and (lines[j][:1] in " \t" or lines[j].startswith("-")):
            j += 1
        return j

    keep, insert_at, after_belongs = [], None, None
    i = 1
    while i < end:
        match = KEY_LINE_RE.match(lines[i])
        if match and match.group(1) in values:
            if insert_at is None:
                insert_at = len(keep)
            i = block_end(i)
            continue
        if match:
            j = block_end(i)
            keep += lines[i:j]
            if match.group(1) == "belongs_to":
                after_belongs = len(keep)
            i = j
            continue
        keep.append(lines[i])
        i += 1
    if insert_at is None:
        insert_at = after_belongs if after_belongs is not None else len(keep)
    new = []
    for key in PROPS:
        new.append(f"{key}:{nl}")
        new += [f"  - {_quote(v)}{nl}" for v in values[key]]
    return bom + "".join([lines[0]] + keep[:insert_at] + new + keep[insert_at:] + lines[end:])


def plan(root, pages=None):
    """只算不写。pages 是 load_pages 的结果，lint 传进来省得再读一遍。
    返回 {changes: {相对 wiki 的路径: (原文, 新文, belongs_to 的领域)}, missing: [{assertion, domain}],
    pointers: {指针表路径: 改好的行}, problems}。"""
    wiki = pages_root(Path(root) / "wiki")
    pages = load_pages(wiki) if pages is None else pages
    current = {}                                        # 领域 → {论断名: CSV 行}，只取当前有效的图
    for rel, p in sorted(pages.items()):
        if p.fields.get("type") == "overview" and not p.fields.get("superseded_by"):
            rows, _ = read_csv_table(members_csv(wiki, rel), MEMBER_COLUMNS)
            table = current.setdefault(domain_of(page_name(rel)), {})
            for row in rows:
                table.setdefault(member_name(row), row)

    changes, missing, problems = {}, [], []
    for rel, p in sorted(pages.items()):
        if p.fields.get("type") != "assertion":
            continue
        owners = [domain_of(page_name(ref(v))) for v in as_list(p.fields.get("belongs_to"))]
        if not owners:
            continue
        name = page_name(rel)
        values = {key: [] for key in PROPS}
        for domain in owners:
            row = current.get(domain, {}).get(name)
            if row is None:
                missing.append({"assertion": name, "domain": domain})
            for key, column in PROPS.items():
                values[key].append(row[column] if row else "")
        text = (wiki / rel).read_bytes().decode("utf-8")
        new = set_props(text, values)
        if new is None:
            problems.append(f"{shown(wiki, rel)} 没有 frontmatter，没写属性")
        elif new != text:
            changes[rel] = (text, new, owners)

    maps = {page_name(rel): "；".join(owners_of(p)) for rel, p in pages.items() if p.fields.get("type") == "assertion"}
    pointers = {}
    for path in pointer_tables(wiki):
        rows, bad = read_csv_table(path, POINTER_COLUMNS)
        filled = [{**row, "图": maps.get(member_name(row), "")} for row in rows]
        if not bad and filled != rows:
            pointers[path] = filled
    return {"changes": changes, "missing": missing, "pointers": pointers, "problems": problems}


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--check", action="store_true", help="只报告不写")
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        parser.error(f"库根目录不存在: {args.root}")
    wiki = pages_root(args.root / "wiki")
    result = plan(args.root)
    if not args.check:
        for rel, (_, new, _) in result["changes"].items():
            (wiki / rel).write_bytes(new.encode("utf-8"))
        for path, rows in result["pointers"].items():
            write_csv_table(path, POINTER_COLUMNS, rows)
    print(json.dumps({"pages": [shown(wiki, r) for r in sorted(result["changes"])],
                      "missing": result["missing"], "pointers": [p.relative_to(args.root).as_posix() for p in result["pointers"]],
                      "problems": result["problems"], "applied": not args.check},
                     ensure_ascii=False, indent=2))
    if args.check:
        off = result["changes"] or result["missing"] or result["pointers"] \
            or result["problems"]
        return 1 if off else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
