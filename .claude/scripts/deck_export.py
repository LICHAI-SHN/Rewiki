#!/usr/bin/env python3
"""把库里 decks/ 的卡片导出成 Anki 牌组包（.apkg），拿到手机上的 AnkiDroid 导入。

用法：
  python .claude/scripts/deck_export.py                     # 预览全部 Deck：哪些卡新增、哪些按 ID 更新
  python .claude/scripts/deck_export.py wiki/decks/某领域.md  # 只看一份
  python .claude/scripts/deck_export.py --apply             # 给新卡写回 <!--ID: n-->，再生成 .apkg

卡片怎么读（和 Deck 文件的写法一致，见 .claude/skills/deck/SKILL.md）：
- 牌组名取 frontmatter 的 deckName，没有就取唯一的 H1，再没有就取文件名；
- `## 链名` 是子牌组 `领域::链名`，`### 标题` 是一张卡的正面，到下一个 H1–H3 之前是背面；
- 单独一行 `---` 把正文分成两段时，上段补在正面、下段是背面；
- `<!--ID: n-->` 是这张卡的身份。导出时没有 ID 的卡先分配一个写回文件，再导出；
  同一张卡以后重新导出，AnkiDroid 按 ID 覆盖内容、保留复习进度。

默认只预览，不写任何文件；`--apply` 才写回 ID、生成 .apkg。导进 AnkiDroid 由用户自己做。
只用标准库：.apkg 是一个 zip，里面是 SQLite 写的 collection.anki2 和空的 media 清单。
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sqlite3
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import wikilib

ROOT = Path(__file__).resolve().parents[2]

ID_RE = re.compile(r"^\s*<!--\s*ID:\s*([1-9]\d*)\s*-->\s*$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
SEP_RE = re.compile(r"^---\s*$")
RELATED_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?相关(?:\*\*)?\s*[:：]\s*(?P<value>.*)$")

# 笔记类型固定不变：AnkiDroid 按 id 认笔记类型，id 或字段一改，旧卡就对不上。
# 要改字段或模板时换一个新 id 和新名字，并在更新日志里写清。
MODEL_ID = 1764374400001
MODEL_NAME = "LLM Wiki 问答"
MODEL_FIELDS = ("正面", "背面")
MODEL_CSS = """.card { font-size: 18px; line-height: 1.6; text-align: left; padding: 0 6px; }
.front { font-weight: 600; }
.front-extra { font-weight: normal; margin-top: 8px; }
ul { padding-left: 1.2em; margin: 6px 0; }
li { margin: 3px 0; }
p { margin: 8px 0; }
code { font-size: 90%; }
.related { opacity: 0.6; font-size: 14px; margin-top: 14px; }
"""
QFMT = '<div class="front">{{正面}}</div>'
AFMT = '{{FrontSide}}\n<hr id="answer">\n{{背面}}'


class DeckExportError(ValueError):
    """Deck 文件读不出可导出的卡。"""


@dataclass
class Card:
    title: str
    chain: str
    deck: str                 # 完整的牌组路径 领域::链名
    front_extra: str          # `---` 上段，补在正面
    back: str                 # 背面的 Markdown，不含 ID 行
    line_start: int           # H3 所在行（0 起）
    line_end: int             # 下一个 H1–H3 所在行，不含
    note_id: int | None = None

    @property
    def status(self) -> str:
        return "更新" if self.note_id else "新增"


@dataclass
class DeckFile:
    path: Path
    name: str
    cards: list[Card] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    newline: str = "\n"


# ───────── 读 Deck 文件 ─────────

def _deck_name(fields: dict, body: str, path: Path) -> str:
    name = str(fields.get("deckName") or "").strip()
    if name:
        return name
    h1s = [m.group(1).strip() for m in re.finditer(r"^# (.+)$", body, re.MULTILINE)]
    if len(h1s) == 1:
        return h1s[0]
    return path.stem


def parse_deck(path: Path) -> DeckFile:
    raw = path.read_bytes().decode("utf-8-sig")
    newline = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    parsed = wikilib.parse_frontmatter(text)
    deck = DeckFile(path=path, name=_deck_name(parsed.fields, parsed.body, path), newline=newline)
    lines = text.split("\n")

    headings: list[tuple[int, int, str]] = []   # (行号, 级别, 文字)
    in_fence = False
    body_start = len(text.split("\n")) - len(parsed.body.split("\n"))
    for index, line in enumerate(lines):
        if index < body_start:
            continue
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_RE.match(line)
        if match and len(match.group(1)) <= 3:
            headings.append((index, len(match.group(1)), match.group(2)))

    chain = ""
    for position, (index, level, title) in enumerate(headings):
        if level == 1:
            chain = ""
            continue
        if level == 2:
            chain = title
            continue
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        card = _read_card(lines, index, end, title, chain, deck.name)
        if not card.back.strip():
            deck.warnings.append(f"背面为空，不导出：{title}")
            continue
        deck.cards.append(card)

    if not deck.cards:
        deck.warnings.append("没有可导出的卡（需要 `### 标题` 加非空背面）")
    seen: dict[str, int] = {}
    for card in deck.cards:
        seen[card.title] = seen.get(card.title, 0) + 1
    deck.warnings += [f"标题重复 {n} 次：{t}" for t, n in seen.items() if n > 1]
    ids = [c.note_id for c in deck.cards if c.note_id]
    if len(ids) != len(set(ids)):
        raise DeckExportError(f"{path}：同一个 ID 出现在多张卡上，先手工改掉再导出")
    return deck


def _read_card(lines: list[str], start: int, end: int, title: str, chain: str, deck_name: str) -> Card:
    body = lines[start + 1 : end]
    note_id = None
    id_offset = None
    for offset in range(len(body) - 1, -1, -1):      # 和插件一样，取块里最后一个 ID 行
        match = ID_RE.match(body[offset])
        if match:
            note_id, id_offset = int(match.group(1)), offset
            break
    if id_offset is not None:
        body = body[:id_offset] + body[id_offset + 1 :]
    front_extra, back = "", body
    in_fence = False
    for offset, line in enumerate(body):
        if FENCE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence and SEP_RE.match(line):
            front_extra, back = "\n".join(body[:offset]).strip(), body[offset + 1 :]
            break
    path = "::".join(p for p in (deck_name, chain) if p)
    return Card(title, chain, path, front_extra, "\n".join(back).strip(), start, end, note_id)


# ───────── Markdown 转 HTML（只处理 Deck 卡片里会出现的写法）─────────

def _inline(text: str) -> str:
    text = re.sub(r"!?\[\[([^\]]+)\]\]", lambda m: _link_text(m.group(1)), text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    return text


def _link_text(target: str) -> str:
    target, _, alias = target.partition("|")
    return alias.strip() or wikilib.page_name(target.split("#", 1)[0])


def markdown_to_html(markdown: str) -> str:
    out: list[str] = []
    paragraph: list[str] = []
    list_stack: list[int] = []      # 每层列表的缩进
    in_fence = False
    fence: list[str] = []

    def close_paragraph() -> None:
        if paragraph:
            out.append("<p>" + "<br>".join(_inline(p) for p in paragraph) + "</p>")
            paragraph.clear()

    def close_lists(indent: int = -1) -> None:
        while list_stack and list_stack[-1] > indent:
            list_stack.pop()
            out.append("</li></ul>")

    for line in markdown.split("\n"):
        if FENCE_RE.match(line):
            if in_fence:
                out.append("<pre><code>" + html.escape("\n".join(fence), quote=False) + "</code></pre>")
                fence, in_fence = [], False
            else:
                close_paragraph()
                close_lists()
                in_fence = True
            continue
        if in_fence:
            fence.append(line)
            continue
        if not line.strip():
            close_paragraph()
            continue
        related = RELATED_RE.match(line)
        if related:
            close_paragraph()
            close_lists()
            out.append(f'<div class="related">相关：{_inline(related.group("value").strip())}</div>')
            continue
        item = re.match(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$", line)
        if item:
            close_paragraph()
            indent = len(item.group(1).replace("\t", "    "))
            if list_stack and indent > list_stack[-1]:
                out.append("<ul>")
                list_stack.append(indent)
            else:
                close_lists(indent)
                if list_stack and list_stack[-1] == indent:
                    out.append("</li>")
                else:
                    out.append("<ul>")
                    list_stack.append(indent)
            out.append("<li>" + _inline(item.group(2)))
            continue
        heading = HEADING_RE.match(line)
        if heading:
            close_paragraph()
            close_lists()
            out.append(f"<p><b>{_inline(heading.group(2))}</b></p>")
            continue
        quote = re.match(r"^\s*>\s?(.*)$", line)
        content = quote.group(1) if quote else line.strip()
        if list_stack and line.startswith(" "):
            out.append("<br>" + _inline(content))        # 列表项的续行
            continue
        close_lists()
        paragraph.append(content)
    if in_fence:
        out.append("<pre><code>" + html.escape("\n".join(fence), quote=False) + "</code></pre>")
    close_paragraph()
    close_lists()
    return "\n".join(out)


def card_fields(card: Card) -> tuple[str, str]:
    front = _inline(card.title)
    if card.front_extra:
        front += f'<div class="front-extra">{markdown_to_html(card.front_extra)}</div>'
    return front, markdown_to_html(card.back)


# ───────── 写回 ID ─────────

def assign_ids(decks: list[DeckFile], now_ms: int | None = None) -> int:
    """给没有 ID 的卡分配 ID 并写回文件，返回新分配的张数。ID 取毫秒时间戳，逐张加一。"""
    used = {c.note_id for d in decks for c in d.cards if c.note_id}
    next_id = max([now_ms or int(time.time() * 1000), *(i + 1 for i in used)])
    total = 0
    for deck in decks:
        pending = [c for c in deck.cards if not c.note_id]
        if not pending:
            continue
        for card in pending:
            while next_id in used:
                next_id += 1
            card.note_id = next_id
            used.add(next_id)
            next_id += 1
        _write_ids(deck, pending)
        total += len(pending)
    return total


def _write_ids(deck: DeckFile, cards: list[Card]) -> None:
    raw = deck.path.read_bytes().decode("utf-8-sig")
    lines = raw.replace("\r\n", "\n").split("\n")
    for card in sorted(cards, key=lambda c: c.line_start, reverse=True):
        marker = f"<!--ID: {card.note_id}-->"
        insert_at = card.line_end
        while insert_at > card.line_start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        # 放在卡片末尾，前后各空一行（Deck To Anki 插件也认这个位置：块里最后一个 ID 行）
        lines[insert_at:card.line_end] = ["", marker, ""]
    deck.path.write_bytes(deck.newline.join(lines).encode("utf-8"))


# ───────── 生成 .apkg ─────────

_SCHEMA = """
CREATE TABLE col (id integer primary key, crt integer not null, mod integer not null,
  scm integer not null, ver integer not null, dty integer not null, usn integer not null,
  ls integer not null, conf text not null, models text not null, decks text not null,
  dconf text not null, tags text not null);
CREATE TABLE notes (id integer primary key, guid text not null, mid integer not null,
  mod integer not null, usn integer not null, tags text not null, flds text not null,
  sfld integer not null, csum integer not null, flags integer not null, data text not null);
CREATE TABLE cards (id integer primary key, nid integer not null, did integer not null,
  ord integer not null, mod integer not null, usn integer not null, type integer not null,
  queue integer not null, due integer not null, ivl integer not null, factor integer not null,
  reps integer not null, lapses integer not null, left integer not null, odue integer not null,
  odid integer not null, flags integer not null, data text not null);
CREATE TABLE revlog (id integer primary key, cid integer not null, usn integer not null,
  ease integer not null, ivl integer not null, lastIvl integer not null, factor integer not null,
  time integer not null, type integer not null);
CREATE TABLE graves (usn integer not null, oid integer not null, type integer not null);
CREATE INDEX ix_notes_usn on notes (usn);
CREATE INDEX ix_cards_usn on cards (usn);
CREATE INDEX ix_revlog_usn on revlog (usn);
CREATE INDEX ix_cards_nid on cards (nid);
CREATE INDEX ix_cards_sched on cards (did, queue, due);
CREATE INDEX ix_revlog_cid on revlog (cid);
CREATE INDEX ix_notes_csum on notes (csum);
"""

_DCONF = {
    "1": {
        "autoplay": True, "id": 1, "maxTaken": 60, "mod": 0, "name": "Default",
        "replayq": True, "timer": 0, "usn": 0,
        "lapse": {"delays": [10], "leechAction": 0, "leechFails": 8, "minInt": 1, "mult": 0},
        "new": {"bury": True, "delays": [1, 10], "initialFactor": 2500, "ints": [1, 4, 7],
                "order": 1, "perDay": 20, "separate": True},
        "rev": {"bury": True, "ease4": 1.3, "fuzz": 0.05, "ivlFct": 1, "maxIvl": 36500,
                "minSpace": 1, "perDay": 100},
    }
}


def deck_id(name: str) -> int:
    """牌组 id 由名字算出，同名牌组每次导出 id 相同。"""
    return 1_000_000_000 + int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:12], 16) % (2**50)


def _strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _deck_json(did: int, name: str, mod: int) -> dict:
    return {
        "collapsed": False, "conf": 1, "desc": "", "dyn": 0, "extendNew": 10, "extendRev": 50,
        "id": did, "lrnToday": [0, 0], "mod": mod, "name": name, "newToday": [0, 0],
        "revToday": [0, 0], "timeToday": [0, 0], "usn": -1,
    }


def _model_json(mod: int, did: int) -> dict:
    return {
        "css": MODEL_CSS, "did": did, "id": str(MODEL_ID), "latexPost": "\\end{document}",
        "latexPre": "\\documentclass[12pt]{article}\n\\special{papersize=3in,5in}\n"
                    "\\usepackage[utf8]{inputenc}\n\\usepackage{amssymb,amsmath}\n"
                    "\\pagestyle{empty}\n\\setlength{\\parindent}{0in}\n\\begin{document}\n",
        "latexsvg": False, "mod": mod, "name": MODEL_NAME, "req": [[0, "any", [0]]], "sortf": 0,
        "tags": [], "type": 0, "usn": -1, "vers": [],
        "flds": [
            {"font": "Arial", "media": [], "name": n, "ord": i, "rtl": False, "size": 20, "sticky": False}
            for i, n in enumerate(MODEL_FIELDS)
        ],
        "tmpls": [{"afmt": AFMT, "bafmt": "", "bqfmt": "", "did": None, "name": "卡片 1", "ord": 0, "qfmt": QFMT}],
    }


def build_apkg(decks: list[DeckFile], out: Path, now: int | None = None) -> dict:
    """把各 Deck 的卡写进一个 .apkg。所有卡都要已有 note_id。"""
    now = now or int(time.time())
    cards = [c for d in decks for c in d.cards]
    missing = [c.title for c in cards if not c.note_id]
    if missing:
        raise DeckExportError(f"还有 {len(missing)} 张卡没有 ID，先写回 ID 再导出")
    deck_names: list[str] = []
    for card in cards:
        parts = card.deck.split("::")
        for depth in range(1, len(parts) + 1):     # 父牌组也要建，否则 Anki 会补出空名
            name = "::".join(parts[:depth])
            if name not in deck_names:
                deck_names.append(name)
    decks_json = {"1": _deck_json(1, "Default", now)}
    decks_json["1"]["usn"] = 0
    for name in deck_names:
        did = deck_id(name)
        decks_json[str(did)] = _deck_json(did, name, now)
    first_did = deck_id(cards[0].deck) if cards else 1
    conf = {
        "activeDecks": [1], "addToCur": True, "collapseTime": 1200, "curDeck": 1,
        "curModel": str(MODEL_ID), "dueCounts": True, "estTimes": True, "newBury": True,
        "newSpread": 0, "nextPos": len(cards) + 1, "sortBackwards": False,
        "sortType": "noteFld", "timeLim": 0,
    }

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        db_path = Path(tmp) / "collection.anki2"
        con = sqlite3.connect(db_path)
        try:
            con.executescript(_SCHEMA)
            con.execute(
                "INSERT INTO col VALUES (1,?,?,?,11,0,0,0,?,?,?,?,?)",
                (now - now % 86400, now * 1000, now * 1000, json.dumps(conf, ensure_ascii=False),
                 json.dumps({str(MODEL_ID): _model_json(now, first_did)}, ensure_ascii=False),
                 json.dumps(decks_json, ensure_ascii=False), json.dumps(_DCONF), "{}"),
            )
            for due, card in enumerate(cards, start=1):
                front, back = card_fields(card)
                sort_field = _strip_html(front)
                csum = int(hashlib.sha1(sort_field.encode("utf-8")).hexdigest()[:8], 16)
                con.execute(
                    "INSERT INTO notes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (card.note_id, f"llmwiki-{card.note_id}", MODEL_ID, now, -1, "",
                     "\x1f".join((front, back)), sort_field, csum, 0, ""),
                )
                con.execute(
                    "INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (card.note_id, card.note_id, deck_id(card.deck), 0, now, -1, 0, 0, due,
                     0, 0, 0, 0, 0, 0, 0, 0, ""),
                )
            con.commit()
        finally:
            con.close()
        tmp_out = Path(tmp) / out.name
        with zipfile.ZipFile(tmp_out, "w", zipfile.ZIP_DEFLATED) as package:
            package.write(db_path, "collection.anki2")
            package.writestr("media", "{}")
        tmp_out.replace(out)
    return {"path": str(out), "cards": len(cards), "decks": deck_names}


# ───────── 命令行 ─────────

def collect(paths: list[Path], vault: Path) -> list[DeckFile]:
    if not paths:
        wiki = wikilib.pages_root(vault / "wiki")
        paths = sorted(p for folder in (wiki, *(wiki / lib for lib in wikilib.libraries(wiki)))
                       for p in (folder / "decks").glob("*.md") if p.name != "index.md")
        if not paths:
            raise DeckExportError(f"没有找到 Deck 文件：{wiki} 和各文件夹库的 decks/ 下都没有")
    files = []
    for path in paths:
        path = path if path.is_absolute() else vault / path
        if not path.is_file():
            raise DeckExportError(f"文件不存在：{path}")
        files.append(path)
    decks = [parse_deck(p) for p in files]
    owners: dict[int, str] = {}
    for deck in decks:
        for card in deck.cards:
            if card.note_id in owners:
                raise DeckExportError(
                    f"ID {card.note_id} 同时出现在 {owners[card.note_id]} 和 {deck.path.name}，先手工改掉再导出")
            if card.note_id:
                owners[card.note_id] = deck.path.name
    return decks


def default_out(decks: list[DeckFile], vault: Path) -> Path:
    exported = [d for d in decks if d.cards] or decks
    name = exported[0].name if len(exported) == 1 else vault.name
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    return vault / ".claude" / "staging" / "deck" / f"{name}.apkg"


def summary(decks: list[DeckFile]) -> dict:
    return {
        "decks": [
            {
                "path": str(d.path), "deck_name": d.name,
                "new": sum(1 for c in d.cards if not c.note_id),
                "update": sum(1 for c in d.cards if c.note_id),
                "cards": [
                    {"status": c.status, "deck": c.deck, "title": c.title, "id": c.note_id}
                    for c in d.cards
                ],
                "warnings": d.warnings,
            }
            for d in decks
        ],
    }


def print_text(result: dict, out: Path, applied: bool) -> None:
    for deck in result["decks"]:
        print(f"{deck['deck_name']}（{deck['path']}）：新增 {deck['new']} 张，更新 {deck['update']} 张")
        for card in deck["cards"]:
            mark = f"更新 ID {card['id']}" if card["id"] else "新增"
            print(f"  [{mark}] {card['deck']} › {card['title']}")
        for warning in deck["warnings"]:
            print(f"  ! {warning}")
    total = sum(len(d["cards"]) for d in result["decks"])
    if applied:
        print(f"\n已写回 ID {result['assigned']} 张，牌组包：{out}（{total} 张）")
        print("在 AnkiDroid 里导入这个文件；已有 ID 的卡会覆盖内容、保留复习进度。")
    else:
        print(f"\n预览：共 {total} 张，没有写任何文件。加 --apply 给新卡写回 ID 并生成 {out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path, help="Deck 文件；不给就是库里全部")
    parser.add_argument("--vault", type=Path, default=ROOT, help="知识库根目录，默认是脚本所在的库")
    parser.add_argument("--apply", action="store_true", help="给新卡写回 ID 并生成 .apkg；不加只预览")
    parser.add_argument("--out", type=Path, help="牌组包路径，默认 .claude/staging/deck/<牌组名>.apkg")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)
    vault = args.vault.resolve()
    try:
        decks = collect(args.paths, vault)
        out = args.out or default_out(decks, vault)
        result = summary(decks)
        if args.apply:
            if not any(d.cards for d in decks):
                raise DeckExportError("没有可导出的卡")
            result["assigned"] = assign_ids(decks)
            result["package"] = build_apkg(decks, out)
    except DeckExportError as error:
        print(json.dumps({"status": "error", "error": str(error)}, ensure_ascii=False) if args.json else f"错误：{error}")
        return 1
    if args.json:
        result["status"] = "applied" if args.apply else "preview"
        result["out"] = str(out)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_text(result, out, args.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
