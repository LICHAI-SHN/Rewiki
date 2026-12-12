#!/usr/bin/env python3
"""按选卡计划，把论断卡面原样抄成 Deck 卡片，写进 decks/{领域名}.md；Overview 在文件夹库里的，写进那个库的 decks/。

用法：
  python .claude/scripts/deck_build.py .claude/staging/deck/plan.json            # 预览要追加的卡
  python .claude/scripts/deck_build.py .claude/staging/deck/plan.json --apply    # 写进 Deck 文件

选哪些论断、归到哪条链由 /deck 判断，写成计划：
  {"deck": "领域名", "overview": "Overview 页名",
   "note": "新文件 H1 下的说明：优先覆盖了什么、暂未覆盖什么（只在新建文件时写入）",
   "chains": [{"name": "链名", "cards": [{"assertion": "论断页名", "question": "可省"}]}]}

一张卡对应一条论断，内容全部抄自卡面，不改写：
- 正面（### 标题）：「问题」；论断没有这一节（旧结构）时用计划里的 question；
- 背面：「论断」（旧三节结构用「核心论断」），列表里是「条件」中的“不代表”各条和「反证」各条
  （旧三节结构用「适用边界」），最后一行 `相关:` 链回论断和 Overview。
已有的卡、手工改动和 <!--ID: n--> 都不动；一条论断已经有卡（卡里 `相关:` 的第一个链接是它）就跳过。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import wikilib

ROOT = Path(__file__).resolve().parents[2]
FRONTMATTER = """---
deckType: head
deckName: {name}
deckLevel: 3
deckStatus: false
deckTemplate: ob-deck-basic++
---
"""
RELATED_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?相关(?:\*\*)?\s*[:：]\s*(?P<value>.*)$", re.MULTILINE)


class DeckBuildError(ValueError):
    """计划或论断不能出卡。"""


def find_assertion(wiki: Path, name: str) -> Path:
    folder = wikilib.assertions_dir(wiki)
    hits = [p for p in folder.rglob(f"{name}.md")] if folder.is_dir() else []
    if not hits:
        raise DeckBuildError(f"找不到论断：{name}")
    if len(hits) > 1:
        raise DeckBuildError(f"论断重名，计划里写清是哪一份：{name}")
    return hits[0]


def _items(text: str) -> list[str]:
    """一节里的列表项，去掉列表符号；没有列表符号的非空行也算一项。"""
    items = []
    for line in text.splitlines():
        line = line.strip()
        if line:
            items.append(re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", line))
    return items


def _one_line(text: str) -> str:
    return re.sub(r"\s*\n\s*", "", text.strip()) if re.search(r"[一-鿿]", text) else " ".join(text.split())


def card_from_assertion(path: Path, question: str = "", overview: str = "") -> tuple[str, list[str]]:
    """返回 (卡片 Markdown, 提醒)。"""
    page = wikilib.parse_frontmatter(wikilib.read(path))
    body = page.body
    layout = wikilib.assertion_layout(body)
    notes: list[str] = []
    if layout == "legacy":
        claim = wikilib.section(body, "核心论断")
        bullets = [f"适用边界：{t}" for t in _items(wikilib.section(body, "适用边界"))]
    else:
        claim = wikilib.section(body, "论断")
        conditions = _items(wikilib.section(body, "条件"))
        bullets = [t for t in conditions if re.match(r"^不代表\s*[:：]", t)]
        bullets = [re.sub(r"^不代表\s*[:：]\s*", "不代表：", t) for t in bullets]
        bullets += [t if t.startswith("反证") else f"反证：{t}" for t in _items(wikilib.section(body, "反证"))]
    claim = _one_line(claim)
    if not claim:
        raise DeckBuildError(f"{path.stem}：没有「论断」一节，不能出卡")
    if not bullets:
        raise DeckBuildError(f"{path.stem}：卡面没有“不代表”也没有「反证」，背面只剩「论断」一句，不出卡")

    face_question = _one_line(wikilib.section(body, "问题")) if layout == "card" else ""
    if face_question and question and question != face_question:
        notes.append(f"{path.stem}：卡面已有「问题」，计划里的 question 不用")
    title = face_question or question.strip()
    if not title:
        raise DeckBuildError(f"{path.stem}：论断没有「问题」节，计划里要给 question")

    related = [f"[[{path.stem}]]"] + ([f"[[{overview}]]"] if overview else [])
    lines = [f"### {title}", "", claim, ""] + [f"- {b}" for b in bullets] + ["", "相关: " + "、".join(related)]
    return "\n".join(lines), notes


def covered_assertions(text: str) -> set[str]:
    """已有卡片覆盖的论断：每张卡 `相关:` 行的第一个链接。"""
    covered = set()
    for match in RELATED_RE.finditer(text):
        links = wikilib.wikilinks(match.group("value"))
        if links:
            covered.add(links[0][0])
    return covered


def _insert_into_chain(lines: list[str], chain: str, block: str) -> list[str]:
    """把卡片放到 `## 链名` 一节的末尾；没有这一节就在文件末尾新起。"""
    start = next((i for i, l in enumerate(lines) if l.strip() == f"## {chain}"), None)
    block_lines = block.split("\n")
    if start is None:
        while lines and not lines[-1].strip():
            lines.pop()
        return lines + ["", f"## {chain}", ""] + block_lines + [""]
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^#{1,2} ", lines[i])), len(lines))
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    after = lines[end:]                 # 下一条链（或 H1）起的内容；中间的空行丢掉重排
    return lines[:insert_at] + [""] + block_lines + ([""] + after if after else [])


def build(plan: dict, vault: Path) -> dict:
    deck = str(plan.get("deck") or "").strip()
    if not deck or not plan.get("chains"):
        raise DeckBuildError("计划里要有 deck 和 chains")
    wiki = wikilib.pages_root(vault / "wiki")
    library = next((lib for lib in wikilib.libraries(wiki) for name in (plan.get("overview"), deck)
                    if name and (wiki / lib / "overviews" / f"{name}.md").is_file()), "")
    target = wiki / library / "decks" / f"{deck}.md"
    existing = target.read_text(encoding="utf-8") if target.is_file() else ""
    covered = covered_assertions(existing)
    overview = str(plan.get("overview") or "").strip()

    lines = existing.replace("\r\n", "\n").rstrip("\n").split("\n") if existing else []
    if not lines:
        lines = FRONTMATTER.format(name=deck).rstrip("\n").split("\n") + ["", f"# {deck}"]
        if plan.get("note"):
            lines += ["", str(plan["note"]).strip()]
    added, skipped, notes = [], [], []
    for chain in plan["chains"]:
        name = str(chain.get("name") or "").strip()
        if not name:
            raise DeckBuildError("每条链要有 name")
        for item in chain.get("cards", []):
            assertion = str(item.get("assertion") or "").strip()
            if assertion in covered:
                skipped.append(assertion)
                continue
            block, card_notes = card_from_assertion(
                find_assertion(wiki, assertion), str(item.get("question") or ""), overview)
            notes += card_notes
            lines = _insert_into_chain(lines, name, block)
            covered.add(assertion)
            added.append({"chain": name, "assertion": assertion, "title": block.split("\n", 1)[0][4:]})
    return {"path": str(target), "added": added, "skipped": skipped, "notes": notes,
            "text": "\n".join(lines).rstrip("\n") + "\n"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan", type=Path, help="选卡计划 JSON")
    parser.add_argument("--vault", type=Path, default=ROOT, help="知识库根目录，默认是脚本所在的库")
    parser.add_argument("--apply", action="store_true", help="写进 Deck 文件；不加只预览")
    args = parser.parse_args(argv)
    vault = args.vault.resolve()
    plan_path = args.plan if args.plan.is_absolute() else vault / args.plan
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        result = build(plan, vault)
    except (DeckBuildError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "error", "error": str(error)}, ensure_ascii=False))
        return 1
    if args.apply and result["added"]:
        target = Path(result["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(result["text"].encode("utf-8"))
    text = result.pop("text")
    result["status"] = "applied" if args.apply else "preview"
    if not args.apply:
        result["preview"] = text
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
