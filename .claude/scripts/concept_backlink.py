#!/usr/bin/env python3
"""概念卡回链：在论断的 `## 依据` 里找概念名和它的同义写法，列出候选；用户确认过的才写成链接。

用法:
  python -X utf8 concept_backlink.py 概念卡路径 [--alias 写法 ...] [--root 库根目录]
  python -X utf8 concept_backlink.py 概念卡路径 [--alias 写法 ...] --apply 编号|起-止|all ... [--exclude 编号|起-止 ...]
  python -X utf8 concept_backlink.py --cards [--root 库根目录]

流程见 .claude/skills/concept/SKILL.md「5. 回链」；`--cards` 给 ingest 用，见 ingest SKILL「双链」。

- `--cards` 只读：列出 库里全部概念卡的卡名、路径和 `aliases`，按路径排序，
  JSON 打到 stdout：{cards: [{name, path, aliases}]}。下面几条讲的是找某一张卡的回链候选。

- 找的词：概念卡的文件名、卡上 `aliases` 里的写法、命令行 `--alias` 给的写法。
- 找的地方：库里每条论断的 `## 依据`（更早的三节结构是 `## 逻辑推导`）。
  双链、Markdown 链接、行内代码、代码块、网址和小标题里的字不算；英文写法要整词匹配。
- 每条论断最多一个候选：这几节里第一次出现的地方。正文里已经链到这张卡的论断不再列，记在 linked。
- 候选按论断归属的图分组，group 是 `belongs_to` 的第一张图，没进图的写“还没进图”；组内按路径排序编号，
  同一组的编号连在一起，groups 给出每组的条数和起止编号。不加 `--apply` 只读，结果 JSON 打到 stdout：
  {concept, card, terms, groups: [{group, count, first, last}],
   candidates: [{id, group, page, section, line, term, context, link}], linked, problems}
- `--apply` 只写选中的编号：可以写单个编号、`起-止` 范围或 `all`，`--exclude` 从中去掉几号。
  选中的编号：把那一处原文换成 `[[卡名]]`，写法不同时换成 `[[卡名|原文]]`。
  写之前重新找一遍，编号对应的原文要还在原处；对不上的编号进 problems，整批不写。
  文件的编码、BOM 和换行符保持原样，不改 last_updated。有 problems 时退出码为 1。
"""

import argparse
import json
import re
import sys
from pathlib import Path

from wikilib import as_list, assertions_dir, libraries, owners_of, page_name, pages_root, parse_frontmatter, read, wikilinks

ROOT = Path(__file__).resolve().parents[2]
SECTIONS = ("依据", "逻辑推导")
SKIP_RE = re.compile(
    r"```.*?```"                    # 代码块
    r"|`[^`\n]*`"                   # 行内代码
    r"|!?\[\[[^\]]*\]\]"            # 双链和嵌入
    r"|\[[^\]\n]*\]\([^)\n]*\)"     # Markdown 链接
    r"|https?://\S+"                # 网址
    r"|^#+ [^\n]*",                 # 小标题
    re.DOTALL | re.MULTILINE,
)
CONTEXT = 25


def terms_of(card_path, extra):
    """卡名在前，再是 aliases 和 --alias；去重、去空。"""
    parsed = parse_frontmatter(read(card_path))
    found = [card_path.stem] + [str(a).strip().strip("\"'") for a in as_list(parsed.fields.get("aliases"))] + list(extra)
    terms = []
    for term in found:
        term = term.strip()
        if term and term not in terms:
            terms.append(term)
    return terms


def section_spans(text):
    """[(节名, 起, 止)]：要找的几节在全文里的位置，不含标题行。"""
    spans = []
    for match in re.finditer(r"^## (.+?)\s*$", text, re.MULTILINE):
        name = match.group(1).strip()
        if name not in SECTIONS:
            continue
        rest = re.search(r"^## ", text[match.end():], re.MULTILINE)
        end = match.end() + rest.start() if rest else len(text)
        spans.append((name, match.end(), end))
    return spans


def _word_ok(text, start, end, term):
    """英文写法要整词：前后不能紧挨字母、数字或下划线。"""
    if re.match(r"\w", term[0], re.ASCII) and start > 0 and re.match(r"\w", text[start - 1], re.ASCII):
        return False
    if re.match(r"\w", term[-1], re.ASCII) and end < len(text) and re.match(r"\w", text[end], re.ASCII):
        return False
    return True


def first_hit(text, terms):
    """在要找的几节里找第一次出现，返回 (节名, 起, 止, 写法)；同一位置取最长的写法。"""
    for name, lo, hi in section_spans(text):
        part = text[lo:hi]
        blocked = [(m.start(), m.end()) for m in SKIP_RE.finditer(part)]
        hits = []
        for term in terms:
            for m in re.finditer(re.escape(term), part):
                s, e = m.start(), m.end()
                if any(bs < e and s < be for bs, be in blocked):
                    continue
                if not _word_ok(part, s, e, term):
                    continue
                hits.append((s, -(e - s), e, term))
                break
        if hits:
            s, _, e, term = min(hits)
            return name, lo + s, lo + e, term
    return None


def link_text(concept, matched):
    return f"[[{concept}]]" if matched == concept else f"[[{concept}|{matched}]]"


def load_text(path):
    """按原样读：保留 BOM 和换行符，写回时不改动别处。"""
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def scan(root, card_path, terms):
    concept = card_path.stem
    candidates, linked = [], []
    for path in sorted(assertions_dir(root / "wiki").rglob("*.md")):
        if path.name == "index.md":
            continue
        text = load_text(path)
        rel = path.relative_to(root).as_posix()
        parsed = parse_frontmatter(text.lstrip("﻿"))
        body = parsed.body
        if any(name == concept and not embed for name, _, embed in wikilinks(body)):
            linked.append(rel)
            continue
        hit = first_hit(text, terms)
        if not hit:
            continue
        name, start, end, term = hit
        flat = lambda s: re.sub(r"\s+", " ", s)
        candidates.append({
            "group": next(iter(owners_of(parsed)), "还没进图"),
            "page": rel,
            "section": name,
            "line": text.count("\n", 0, start) + 1,
            "term": term,
            "context": flat(text[max(0, start - CONTEXT):start]) + "【" + term + "】" + flat(text[end:end + CONTEXT]),
            "link": link_text(concept, term),
            "_start": start,
            "_end": end,
        })
    candidates.sort(key=lambda c: (c["group"], c["page"]))
    for i, item in enumerate(candidates, 1):
        item["id"] = i
    return candidates, linked


def groups_of(candidates):
    groups = []
    for item in candidates:
        if groups and groups[-1]["group"] == item["group"]:
            groups[-1]["count"] += 1
            groups[-1]["last"] = item["id"]
        else:
            groups.append({"group": item["group"], "count": 1, "first": item["id"], "last": item["id"]})
    return groups


def parse_ids(tokens, total):
    """把 ["all"]、["3", "5-9"] 这样的写法展开成编号列表；写法不对的进 problems。"""
    ids, problems = [], []
    for token in tokens:
        token = token.strip()
        if token.lower() == "all":
            ids += range(1, total + 1)
            continue
        match = re.fullmatch(r"(\d+)(?:[-–](\d+))?", token)
        if not match:
            problems.append(f"看不懂的编号写法：{token}")
            continue
        lo, hi = int(match.group(1)), int(match.group(2) or match.group(1))
        if lo > hi:
            problems.append(f"范围起点大于终点：{token}")
            continue
        ids += range(lo, hi + 1)
    return list(dict.fromkeys(ids)), problems


def apply(root, candidates, ids):
    by_id = {c["id"]: c for c in candidates}
    problems = [f"编号 {i} 不在这次的候选里" for i in ids if i not in by_id]
    if problems:
        return [], problems
    chosen = [by_id[i] for i in ids]
    edits = []
    for item in chosen:
        path = root / item["page"]
        text = load_text(path)
        if text[item["_start"]:item["_end"]] != item["term"]:
            problems.append(f"编号 {item['id']}：{item['page']} 第 {item['line']} 行的原文变了")
            continue
        edits.append((path, text[:item["_start"]] + item["link"] + text[item["_end"]:], item))
    if problems:
        return [], problems
    for path, new_text, _ in edits:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_text)
    return [{"id": item["id"], "page": item["page"], "link": item["link"]} for _, _, item in edits], []


def list_cards(root):
    cards = []
    wiki = pages_root(root / "wiki")
    for path in sorted(p for folder in (wiki, *(wiki / lib for lib in libraries(wiki)))
                       for p in (folder / "concepts").rglob("*.md")):
        if path.name == "index.md":
            continue
        terms = terms_of(path, [])
        cards.append({"name": path.stem, "path": path.relative_to(root).as_posix(), "aliases": terms[1:]})
    return cards


def main(argv=None):
    parser = argparse.ArgumentParser(description="概念卡回链：列出论断里可以链到这张卡的地方，确认后再写")
    parser.add_argument("card", nargs="?", help="概念卡路径，相对库根目录或绝对路径")
    parser.add_argument("--cards", action="store_true", help="只列出全部概念卡的卡名和 aliases")
    parser.add_argument("--alias", action="append", default=[], help="同义写法，可以给多次")
    parser.add_argument("--root", default=str(ROOT), help="库根目录，默认是脚本所在的库")
    parser.add_argument("--apply", nargs="+", metavar="编号", help="只把这些编号写成链接：单个编号、起-止 范围或 all")
    parser.add_argument("--exclude", nargs="+", default=[], metavar="编号", help="从 --apply 选中的编号里去掉这些")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    if args.cards:
        print(json.dumps({"cards": list_cards(root)}, ensure_ascii=False, indent=2))
        return 0
    if not args.card:
        parser.error("要给概念卡路径，或者用 --cards")
    card_path = Path(args.card)
    if not card_path.is_absolute():
        card_path = root / card_path
    if not card_path.is_file():
        print(json.dumps({"problems": [f"找不到概念卡：{args.card}"]}, ensure_ascii=False, indent=2))
        return 1

    terms = terms_of(card_path, args.alias)
    candidates, linked = scan(root, card_path, terms)
    result = {
        "concept": card_path.stem,
        "card": card_path.relative_to(root).as_posix() if card_path.is_relative_to(root) else str(card_path),
        "terms": terms,
        "groups": groups_of(candidates),
        "candidates": [{k: v for k, v in c.items() if not k.startswith("_")} for c in candidates],
        "linked": linked,
        "problems": [],
    }
    if args.apply:
        chosen, problems = parse_ids(args.apply, len(candidates))
        dropped, more = parse_ids(args.exclude, len(candidates))
        problems += more
        chosen = [i for i in chosen if i not in set(dropped)]
        if not problems and not chosen:
            problems.append("没有选中任何编号")
        if problems:
            applied = []
        else:
            applied, problems = apply(root, candidates, chosen)
        result["applied"] = applied
        result["problems"] = problems
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
