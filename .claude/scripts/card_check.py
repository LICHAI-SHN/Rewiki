#!/usr/bin/env python3
"""ingest 收尾前的机械核对：关系图写了没有、点名的论断在不在，核心结论是否逐条有去向，核对单是否逐条处理。

用法: python -X utf8 card_check.py 整理稿... [--root 库根目录]

格式见 .claude/skills/ingest/references/assertion.md「整理稿关系图」和「核对单」。每份整理稿查这几件事：
1. 末尾有「## Ingest 关系图」，最新一次里有「节点索引」表；
2. 节点索引里链接的论断页都存在；
3. 整理稿有「## 核心结论」时，最新一次关系图里有「结论去向」表，核心结论的每一条都有一行；
   去向写节点索引里的编号、存在的论断双链，或以 不建 开头并在说明里写理由；
4. 有核对单时（用户要求核对才有），每行的“处理”以 已改 或 不改 开头。没有核对单不算问题。
结果 JSON 打到 stdout：{digests: [{digest, rows, problems}], ok}。有问题时退出码为 1。
"""

import argparse
import json
import re
import sys
from pathlib import Path

import lint
from wikilib import read, wikilinks

ROOT = Path(__file__).resolve().parents[2]
CHECK_DIR = ".claude/staging/ingest"


def table_rows(text, title):
    """取 **title** 下面第一张 Markdown 表的数据行，返回 [[格, ...]]。"""
    match = re.search(rf"^\*\*{re.escape(title)}\*\*\s*$", text, re.MULTILINE)
    if not match:
        return None
    rows, started = [], False
    for line in text[match.end():].splitlines():
        line = line.strip()
        if not line.startswith("|"):
            if started:
                break
            continue
        started = True
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c) or cells[0] in ("编号", "结论", ""):
            continue
        rows.append(cells)
    return rows


def latest_graph(text):
    parts = re.split(r"^## Ingest 关系图", text, flags=re.MULTILINE)
    return parts[-1] if len(parts) > 1 else None


def conclusion_count(text):
    """整理稿「## 核心结论」一节里分点的条数。没有这一节返回 0。只看第一次关系图之前的部分。"""
    body = re.split(r"^## Ingest 关系图", text, flags=re.MULTILINE)[0]
    match = re.search(r"^## 核心结论\s*$", body, re.MULTILINE)
    if not match:
        return 0
    section = re.split(r"^(?:## |---\s*$)", body[match.end():], flags=re.MULTILINE)[0]
    return len(re.findall(r"^(?:\d+[.、]|[-*])\s+\S", section, re.MULTILINE))


def check_conclusions(vault, text, graph, node_ids):
    total = conclusion_count(text)
    if not total:
        return []
    rows = table_rows(graph, "结论去向")
    if rows is None:
        return [f"整理稿有 {total} 条核心结论，关系图里没有「结论去向」表"]
    problems, covered = [], set()
    for cells in rows:
        numbers = [int(n) for n in re.findall(r"\d+", cells[0])]
        where = cells[1] if len(cells) > 1 else ""
        why = cells[2] if len(cells) > 2 else ""
        label = f"结论 {cells[0]}"
        if not numbers or any(n < 1 or n > total for n in numbers):
            problems.append(f"{label}：编号要在 1–{total} 之间")
            continue
        covered.update(numbers)
        ids = re.findall(r"\b[A-Z]\d+\b", where)
        links = [link for link, _, _ in wikilinks(where)]
        if where.startswith("不建"):
            if not (why or where[2:].strip("：: ")):
                problems.append(f"{label}：不建要写理由")
        elif not ids and not links:
            problems.append(f"{label}：去向要写节点编号、已有论断的双链，或 不建")
        for node in ids:
            if node not in node_ids:
                problems.append(f"{label}：节点索引里没有 {node}")
        for link in links:
            if link not in vault.by_name:
                problems.append(f"{label}：[[{link}]] 不存在")
    missing = sorted(set(range(1, total + 1)) - covered)
    if missing:
        problems.append("核心结论没有去向：第 " + "、".join(str(n) for n in missing) + " 条")
    return problems


def check_digest(root, vault, digest):
    path = root / digest
    text = read(path) if path.is_file() else None
    graph = latest_graph(text) if text is not None else None
    if graph is None:
        return {"digest": digest, "rows": 0, "problems": ["找不到整理稿或它没有「## Ingest 关系图」"]}
    rows = table_rows(graph, "节点索引")
    if rows is None:
        return {"digest": digest, "rows": 0, "problems": ["关系图里没有「节点索引」表"]}
    problems = []
    for cells in rows:
        for link, _, _ in wikilinks(" ".join(cells[1:2])):
            if link not in vault.by_name:
                problems.append(f"{cells[0]}：[[{link}]] 不存在")
    problems += check_conclusions(vault, text, graph, {cells[0] for cells in rows})
    problems += check_list(root, path)
    return {"digest": digest, "rows": len(rows), "problems": problems}


def check_list(root, digest_path):
    sheet = root / CHECK_DIR / f"核对-{digest_path.stem}.md"
    if not sheet.is_file():
        return []  # 核对是按需的，没做就没有核对单
    rows = table_rows(read(sheet), "核对结果")
    if rows is None:
        return [f"核对单 {sheet.name} 里没有「核对结果」表"]
    problems = []
    for cells in rows:
        handled = cells[-1] if cells else ""
        if not handled.startswith(("已改", "不改")):
            problems.append(f"核对单 {cells[0] if cells else '?'}：处理一格要以 已改 或 不改 开头")
    return problems


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("digests", nargs="+")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    vault = lint.Vault(root / "wiki")
    results = [check_digest(root, vault, a.replace("\\", "/")) for a in args.digests]
    ok = not any(r["problems"] for r in results)
    print(json.dumps({"digests": results, "ok": ok}, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
