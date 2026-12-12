"""/query 用的三个只读工具，只用标准库。在库根目录运行。

  python -X utf8 .claude/scripts/query_neighbors.py concepts "用户的问题原文"
      拿每张概念卡的卡名和 `aliases` 对问题原文，列出对上的卡、问题里用的是哪种写法、和这张卡互相链接的论断
      （卡上链到的，和正文链到这张卡的）。不分大小写，英文写法要整词。一张都没对上就说明照常按 index 定位。

  python -X utf8 .claude/scripts/query_neighbors.py cards 论断A 论断B ...
      按读取层打印论断：默认 L2（卡面），--level 1 只给「论断」「问题」两节，--level 3 给全页。层的定义见
      .claude/contract.md「读取层」。名字对不上的列在最后。

  python -X utf8 .claude/scripts/query_neighbors.py neighbors 论断A 论断B ...
      传入回答里引用了的论断，列出沿关系网还值得看的候选，只取库里真实写下的结构：
        - 这些论断 `## 关联断言` 里还没被引用的 前提；
        - 涉及它们的 分歧（双向），对方还没被引用的；
        - 它们的多归属：除所在图以外，还在哪张图里、扮演什么角色；
        - 它们所在逻辑链在「逻辑总览图」里的跨链连接（两端在不同 subgraph 的边，连到图外节点的也算）；
        - 它们所在 Overview 的「未关闭问题」。
      每条带出处，模型只从这份清单里挑。清单为空就说明没有可延伸的结构。
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import concept_backlink  # noqa: E402
import wikilib  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

REL_RE = re.compile(r"^- `(前提|佐证|据证|分歧)` — \[\[([^\]|#]+)[^\]]*\]\](?:，因为：(.*))?$", re.M)
SUBGRAPH_RE = re.compile(r"^\s*subgraph\s+(\S+?)\s*\[\s*[\"“”']?(.+?)[\"“”']?\s*\]\s*$")
NODE_RE = re.compile(r"\b([A-Za-z]\w*)\s*[\[\(\{]")
# 一条边：起点 ID（可带 [文字]，直双引号里的文字可以有括号），箭头（实线、虚线、无向、粗线），可选 |说明|，终点 ID（可带 [文字]）
EDGE_RE = re.compile(r"\b([A-Za-z]\w*)(?:\s*[\[\(\{](?:\"[^\"]*\"|[^\]\)\}\"])*[\]\)\}])?\s*(?:-->|-\.->|---|==>|-\.-)\s*(?:\|([^|]*)\|\s*)?"
                     r"(?=([A-Za-z]\w*)(?:\s*[\[\(\{]((?:\"[^\"]*\"|[^\]\)\}\"])*)[\]\)\}])?)")


def load(wiki):
    """返回 (论断 {名: (相对路径, Parsed)}, Overview {名: (相对路径, Parsed)})。"""
    assertions, overviews = {}, {}
    for rel, page in wikilib.load_pages(wiki).items():
        name = wikilib.page_name(rel)
        if wikilib.is_assertion_path(rel):
            assertions[name] = (rel, page)
        elif wikilib.in_dir(rel, "overviews"):
            overviews[name] = (rel, page)
    return assertions, overviews


def relations(page):
    """论断 `## 关联断言` 里的 [(标签, 目标, 理由)]。"""
    text = wikilib.section(page.body, "关联断言")
    return [(m.group(1), wikilib.page_name(m.group(2)), (m.group(3) or "").strip()) for m in REL_RE.finditer(text)]


def belongs(page):
    return [wikilib.page_name(wikilib.ref(v)) for v in wikilib.as_list(page.fields.get("belongs_to"))]


def chain_of(role):
    """成员表“链与角色”一格（`链A／核心`）里的链名。"""
    return re.split(r"[／/]", role, maxsplit=1)[0].strip()


def bigram_overlap(a, b):
    grams = lambda s: {s[i:i + 2] for i in range(len(s) - 1)} or {s}
    x, y = grams(wikilib.compact(a)), grams(wikilib.compact(b))
    return len(x & y) / min(len(x), len(y)) if x and y else 0.0


def mermaid_cross_links(body):
    """「逻辑总览图」里跨 subgraph 的边，不论线型：[(起点链, 连接说明, 终点)]。
    终点不在任何 subgraph 里时，是连到别的图的节点，终点写成“图外：节点文字”。解析不出来就返回空。"""
    text = wikilib.section(body, "逻辑总览图")
    owner, current, outside = {}, None, {}
    for line in text.splitlines():
        sub = SUBGRAPH_RE.match(line)
        if sub:
            current = sub.group(2).strip("“”\"' ")
            continue
        if line.strip() == "end":
            current = None
            continue
        if current:
            for node in NODE_RE.findall(line):
                owner.setdefault(node, current)
    links = []
    for m in EDGE_RE.finditer(text):
        a, label, b, b_text = m.group(1), (m.group(2) or "").strip(), m.group(3), m.group(4)
        if a not in owner:
            continue
        if b in owner:
            if owner[a] != owner[b]:
                links.append((owner[a], label, owner[b]))
        else:
            if b_text:
                outside[b] = b_text.strip("“”\"' ")
            if b in outside:
                links.append((owner[a], label, "图外：" + outside[b]))
    return links


def open_questions(body):
    text = wikilib.section(body, "未关闭问题")
    items = [re.sub(r"\s+", " ", l.strip()[2:]) for l in text.splitlines() if l.strip().startswith(("- ", "* "))]
    if not items:
        items = [re.sub(r"\s+", " ", l.strip()) for l in text.splitlines() if re.match(r"^\s*\d+[.、]", l)]
    return items


def members(wiki, overview_rel):
    path = wikilib.members_csv(wiki, overview_rel)
    if not path.exists():
        return {}
    rows, _ = wikilib.read_csv_table(path, wikilib.MEMBER_COLUMNS)
    return {wikilib.member_name(r): r for r in rows}


def terms_in(question, terms):
    """terms 里在问题原文中出现的写法，保持原来的顺序。不分大小写；英文写法要整词，和回链用同一条规则。"""
    low = question.casefold()
    found = []
    for term in terms:
        key = term.casefold()
        if any(concept_backlink._word_ok(low, m.start(), m.end(), key) for m in re.finditer(re.escape(key), low)):
            found.append(term)
    return found


def cmd_concepts(args, wiki):
    question = " ".join(args.question)
    pages = wikilib.load_pages(wiki)
    assertions = {wikilib.page_name(rel): page for rel, page in pages.items() if wikilib.is_assertion_path(rel)}
    cards = sorted(rel for rel in pages if wikilib.in_dir(rel, "concepts"))
    linking = {}    # 概念卡名 -> 正文链到它的论断
    for name, page in assertions.items():
        for target in dict.fromkeys(n for n, _, embed in wikilib.wikilinks(page.body) if not embed):
            linking.setdefault(target, []).append(name)

    blocks = []
    for rel in cards:
        card = wikilib.page_name(rel)
        # 卡名在前，后面是 aliases；读法和回链一致
        hits = terms_in(question, concept_backlink.terms_of(wikilib.pages_root(wiki) / rel, []))
        if not hits:
            continue
        written = "、".join(f"{t}（{'卡名' if t == card else '别名'}）" for t in hits)
        out = list(dict.fromkeys(n for n, _, _ in wikilib.wikilinks(pages[rel].body) if n in assertions))
        back = [n for n in sorted(linking.get(card, [])) if n not in out]
        block = [f"## [[{card}]]（{wikilib.shown(wiki, rel)}）\n", f"- 问题里的写法：{written}"]
        if out:
            block.append(f"- 卡上链到的论断（{len(out)}）：" + "、".join(f"[[{n}]]" for n in out))
        if back:
            block.append(f"- 另有正文链到这张卡的论断（{len(back)}）：" + "、".join(f"[[{n}]]" for n in back))
        if not out and not back:
            block.append("- 还没有论断和这张卡互相链接")
        blocks.append("\n".join(block))

    print(f"# 问题里点到的概念卡（{len(blocks)} 张，库里共 {len(cards)} 张）\n")
    if blocks:
        print("\n\n".join(blocks))
    else:
        print("问题里没有出现概念卡的卡名或别名，照常按 index 定位。")
    return 0


def cmd_cards(args, wiki):
    assertions, _ = load(wiki)
    missing = []
    for name in args.names:
        name = wikilib.page_name(wikilib.ref(name))
        hit = assertions.get(name)
        if not hit:
            missing.append(name)
            continue
        rel, page = hit
        print(f"### [[{name}]]（L{args.level}，{wikilib.shown(wiki, rel)}）\n")
        print(wikilib.layer(page, args.level, name))
        print()
    if missing:
        print("对不上的名字：" + "、".join(missing))
    return 0


def cmd_neighbors(args, wiki):
    assertions, overviews = load(wiki)
    cited = [wikilib.page_name(wikilib.ref(n)) for n in args.names]
    unknown = [n for n in cited if n not in assertions]
    cited_set = set(cited)
    lines = {"前提": [], "分歧": [], "多归属": [], "跨链": [], "未关闭": []}
    seen = set()

    def add(kind, key, text):
        if key not in seen:
            seen.add(key)
            lines[kind].append(text)

    for name in cited:
        if name not in assertions:
            continue
        for label, target, reason in relations(assertions[name][1]):
            if target in cited_set:
                continue
            if label == "前提":
                add("前提", ("前提", name, target), f"- [[{name}]] 以 [[{target}]] 为前提：{reason}（出处：[[{name}]]「关联断言」）")
            elif label == "分歧":
                add("分歧", ("分歧",) + tuple(sorted((name, target))), f"- [[{name}]] 与 [[{target}]] 分歧：{reason}（出处：[[{name}]]「关联断言」）")
    # 别的页指向被引论断的分歧
    for other, (rel, page) in assertions.items():
        if other in cited_set:
            continue
        for label, target, reason in relations(page):
            if label == "分歧" and target in cited_set:
                add("分歧", ("分歧",) + tuple(sorted((other, target))), f"- [[{other}]] 与 [[{target}]] 分歧：{reason}（出处：[[{other}]]「关联断言」）")

    touched = {}  # Overview 名 -> 被引成员所在的链
    for name in cited:
        if name not in assertions:
            continue
        homes = [b for b in belongs(assertions[name][1]) if b in overviews]
        for ov in homes:
            row = members(wiki, overviews[ov][0]).get(name)
            if row:
                touched.setdefault(ov, set()).add(chain_of(row.get("链与角色", "")))
        if len(homes) > 1:
            for ov in homes[1:]:
                row = members(wiki, overviews[ov][0]).get(name)
                role = row.get("链与角色", "") if row else ""
                why = row.get("归因依据", "") if row else ""
                add("多归属", ("多归属", name, ov), f"- [[{name}]] 也在 [[{ov}]]（{role}）：{why}（出处：[[{ov}]] 成员表）")

    for ov, chains in touched.items():
        body = overviews[ov][1].body
        for a, label, b in mermaid_cross_links(body):
            near = lambda t: any(bigram_overlap(t, c) >= 0.6 for c in chains if c)
            if near(a) or near(b):
                add("跨链", ("跨链", ov, a, label, b), f"- [[{ov}]]：“{a}” →（{label or '无说明'}）→ “{b}”（出处：[[{ov}]]「逻辑总览图」）")
        for q in open_questions(body):
            add("未关闭", ("未关闭", ov, q), f"- [[{ov}]]：{q}（出处：[[{ov}]]「未关闭问题」）")

    titles = {"前提": "还没引用的前提", "分歧": "分歧", "多归属": "多归属", "跨链": "所在链的跨链连接", "未关闭": "所在图的未关闭问题"}
    total = sum(len(v) for v in lines.values())
    print(f"# 延伸候选（被引论断 {len(cited) - len(unknown)} 条，候选 {total} 条）\n")
    for kind, items in lines.items():
        if items:
            print(f"## {titles[kind]}\n")
            print("\n".join(items))
            print()
    if not total:
        print("没有可延伸的结构，回答末尾不写延伸。")
    if unknown:
        print("对不上的名字：" + "、".join(unknown))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wiki", default=str(ROOT / "wiki"), help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="cmd", required=True)
    q = sub.add_parser("concepts", help="按卡名和别名找问题里点到的概念卡")
    q.add_argument("question", nargs="+", help="用户的问题原文，整句加引号")
    c = sub.add_parser("cards", help="按读取层打印论断")
    c.add_argument("--level", type=int, choices=(1, 2, 3), default=2)
    c.add_argument("names", nargs="+")
    n = sub.add_parser("neighbors", help="列出延伸候选")
    n.add_argument("names", nargs="+")
    args = parser.parse_args(argv)
    wiki = Path(args.wiki)
    return {"concepts": cmd_concepts, "cards": cmd_cards, "neighbors": cmd_neighbors}[args.cmd](args, wiki)


if __name__ == "__main__":
    sys.exit(main())
