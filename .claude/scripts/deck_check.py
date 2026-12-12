#!/usr/bin/env python3
"""只读检查 Deck Core 文件的结构、卡数和 Wiki 回源。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import wikilib

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_FIELDS = {
    "deckType": "head",
    "deckLevel": "3",
    "deckStatus": "false",
    "deckTemplate": "ob-deck-basic++",
}
QUESTION_WORDS = re.compile(r"为什么|如何|什么|为何|怎么|哪些|何时|何种")
LINK_RE = re.compile(r"!?(?P<link>\[\[([^\]]+)\]\])")
# 回源字段行：行首（可带列表符号/加粗）的 `相关:`，值里必须能解析出 wikilink。
# `不相关:` 这类否定写法不匹配——"不" 不是行首 `相关` 的前缀。
RELATED_LINE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?相关(?:\*\*)?\s*[:：]\s*(?P<value>.+?)\s*$",
    re.MULTILINE,
)
RELATED_LINK = re.compile(r"\[\[([^\]|#]+)")


class DeckCheckError(ValueError):
    """Deck 不满足确定性结构契约。"""


def parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Deck 的 YAML 键值全部按字符串比较。"""
    parsed = wikilib.parse_frontmatter(text)
    fields = {key: str(value).lower() if isinstance(value, bool) else value for key, value in parsed.fields.items()}
    return fields, parsed.body


def wiki_targets(wiki_root: Path) -> tuple[set[str], set[str]]:
    """返回 Wiki 内的相对路径与页面名，支持路径限定双链。"""
    base = wikilib.pages_root(wiki_root)
    if not base.is_dir():
        return set(), set()
    folders = [base / name for name in (wikilib.SHARED, *wikilib.GROUPS)] if wikilib.is_pool(wiki_root) else [base]
    paths = {path.relative_to(base).as_posix() for folder in folders for path in folder.rglob("*.md")}
    return paths, {Path(path).stem for path in paths}


def _card_sections(body: str) -> tuple[list[str], list[tuple[str, str]], list[int]]:
    lines = body.splitlines()
    h2s: list[str] = []
    cards: list[tuple[str, str]] = []
    chain_card_counts: list[int] = []
    current_h3 = ""
    card_lines: list[str] = []

    def flush() -> None:
        nonlocal card_lines, current_h3
        if current_h3:
            cards.append((current_h3, "\n".join(card_lines).strip()))
        card_lines = []
        current_h3 = ""

    for line in lines:
        if line.startswith("## ") and not line.startswith("### "):
            flush()
            h2s.append(line[3:].strip())
            chain_card_counts.append(0)
        elif line.startswith("### "):
            flush()
            current_h3 = line[4:].strip()
            card_lines = []
            if chain_card_counts:
                chain_card_counts[-1] += 1
        elif current_h3:
            card_lines.append(line)
    flush()
    return h2s, cards, chain_card_counts


def has_related_source(content: str) -> bool:
    """卡片背面是否含真实回源：`相关: [[...]]` 字段行且值里至少一个 wikilink。

    仅出现字符串 "相关:" 不算——`相关: 无`、`不相关: 无` 和正文里顺带提到的
    "相关:" 都不能冒充回源。
    """
    for match in RELATED_LINE.finditer(content):
        if RELATED_LINK.search(match.group("value").strip()):
            return True
    return False


def check_deck(path: Path, wiki_root: Path | None = None, strict: bool = True) -> dict:
    """返回结构化检查结果；不修改目标文件。"""
    path = path.resolve()
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"status": "invalid", "path": str(path), "errors": [f"文件不存在: {path}"], "warnings": []}

    text = path.read_text(encoding="utf-8")
    fields, body = parse_frontmatter(text)
    for key, expected in REQUIRED_FIELDS.items():
        if fields.get(key) != expected:
            errors.append(f"YAML {key} 必须为 {expected!r}")
    if "deckName" not in fields or not fields["deckName"]:
        errors.append("YAML 缺少非空 deckName")

    if "%%" in text:
        errors.append("仍有 %% ... %% 模板注释块")
    h1s = re.findall(r"^# (.+)$", body, re.MULTILINE)
    if len(h1s) != 1:
        errors.append(f"H1 数量必须为 1，实际为 {len(h1s)}")
    elif fields.get("deckName") and h1s[0].strip() != fields["deckName"].strip():
        errors.append("H1 必须与 deckName 一致")

    h2s, cards, _ = _card_sections(body)
    if not h2s:
        errors.append("至少需要一个 H2 逻辑链")
    if not cards:
        errors.append("至少需要一张真实卡片")
    if len(set(title for title, _ in cards)) != len(cards):
        errors.append("H3 卡片标题重复")

    for title, content in cards:
        if not (QUESTION_WORDS.search(title) or title.rstrip().endswith(("？", "?"))):
            errors.append(f"H3 不是问题式标题: {title}")
        if not content.strip():
            errors.append(f"卡片背面为空: {title}")
        if not re.search(r"^\s*-\s+\S+", content, re.MULTILINE):
            errors.append(f"卡片缺少支撑要点列表: {title}")
        if not has_related_source(content):
            errors.append(f"卡片缺少相关回源（需 `相关: [[页面]]`）: {title}")

    wiki_root = (wiki_root or ROOT / "wiki").resolve()
    wiki_paths, stems = wiki_targets(wiki_root)
    if wiki_paths:
        for raw in LINK_RE.findall(text):
            target = raw[1].split("|", 1)[0].split("#", 1)[0].strip()
            if not target or target.startswith(("http:", "https:")):
                continue
            normalized = target.replace("\\\\", "/")
            while normalized.startswith("./"):
                normalized = normalized[2:]  # 只去 ./，不吞 ../ 这类上级路径
            if normalized.startswith("wiki/"):
                normalized = normalized[len("wiki/") :]
            path_target = normalized if normalized.endswith(".md") else f"{normalized}.md"
            if path_target not in wiki_paths and normalized not in stems:
                errors.append(f"回源双链目标不存在: [[{target}]]")
    else:
        message = f"未找到 Wiki 内容页面，无法校验回源双链: {wiki_root}"
        if strict:
            # strict：Wiki 缺失或为空意味着回源门根本没跑过，不能当"通过"
            errors.append(message)
        else:
            warnings.append(message)

    return {
        "status": "invalid" if errors else "valid",
        "path": str(path),
        "deck_name": fields.get("deckName", ""),
        "card_count": len(cards),
        "chain_count": len(h2s),
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--path", dest="path_option", type=Path)
    parser.add_argument("--wiki-root", type=Path, default=ROOT / "wiki")
    strict_group = parser.add_mutually_exclusive_group()
    strict_group.add_argument(
        "--strict", dest="strict", action="store_true",
        help="启用 Core Deck 结构与回源门，Wiki 缺失或为空视为错误，CLI 默认即开启",
    )
    strict_group.add_argument(
        "--no-strict", "--diagnostic", dest="strict", action="store_false",
        help="仅诊断：保留结构与可用 Wiki 的回源检查，Wiki 缺失或为空仅告警，用于排查中的半成品",
    )
    parser.set_defaults(strict=True)
    args = parser.parse_args()
    path = args.path_option or args.path
    if path is None:
        parser.error("必须提供 Deck 路径（位置参数或 --path）")
    result = check_deck(path if path.is_absolute() else ROOT / path, args.wiki_root, args.strict)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "valid" else 1


if __name__ == "__main__":
    sys.exit(main())
