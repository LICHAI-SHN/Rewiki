#!/usr/bin/env python3
"""生成总目录 index.md（总库在库根目录，单组图的库在 wiki/）、各文件夹库的 index.md 和各子目录 index.md。格式见 .claude/contract.md「总目录 index.md」。

用法: python build_index.py [wiki 目录]
"""

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from wikilib import (log_path, as_list, assertions_dir, digest_dir, domain_of, in_dir, is_assertion_path, is_pool, libraries, library_bases,
                     load_pages, owners_of, page_name, pages_root, read, ref, section, split_library, vault_root)

ROOT = Path(__file__).resolve().parents[2]
HEADER = "> 由 `python .claude/scripts/build_index.py` 生成，不要手工编辑。"
INDEXED_DIRS = ("assertions", "concepts")


def plain(text, limit=70, first_sentence=True):
    """把一段 Markdown 压成纯文字；子目录 index 保留整句，条件往往在后半句。"""
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text).replace("**", "")
    text = " ".join(text.split())
    match = re.search(r"[。！？]", text) if first_sentence else None
    if match:
        text = text[: match.end()]
    return text if len(text) <= limit else text[:limit] + "…"


def first_paragraph(text):
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith((">", "#", "|", "<!--", "%%", "```")):
            return line
    return ""


def describe(parsed, full=False):
    kind = parsed.fields.get("type")
    headings = {"assertion": ("论断", "核心论断"), "concept": ("定义与起源",), "overview": ("核心追问",)}.get(kind, ())
    text = next(filter(None, (first_paragraph(section(parsed.body, h)) for h in headings)), "")
    summary = plain(text, 260, False) if full else plain(text)
    if full and len(as_list(parsed.fields.get("sources"))) > 1:
        summary += f"（{len(as_list(parsed.fields.get('sources')))} 个来源）"
    return summary or plain(str(parsed.fields.get("title", ""))) or "（无摘要）"


def pending_digests(wiki, pages):
    """还没有任何页面引用的整理稿。"""
    root = digest_dir(vault_root(wiki))
    used = {ref(s) for page in pages.values() for s in as_list(page.fields.get("sources"))}
    return sorted(p.stem for p in root.rglob("*.md") if p.name not in used) if root.is_dir() else []


def link(label, target):
    return f"[{label}](<{target}>)" if " " in target else f"[{label}]({target})"


def recent_events(wiki, count=5):
    path = log_path(wiki)
    if not path.is_file():
        return []
    events, date = [], ""
    for line in read(path).splitlines():
        if line.startswith("## "):
            date = line[3:].strip()
        elif line.startswith("* "):
            events.append(f"* {date} {plain(line[2:], 90)}")
    return events[-count:]


def map_lines(wiki, library, pages, groups):
    """一个文件夹库（空串是单组图的库）里当前有效的图，每张一行。"""
    base = f"{library}/" if library else ""
    current = sorted(rel for rel, page in pages.items()
                     if rel.startswith(f"{base}overviews/") and not page.fields.get("superseded_by"))
    lines = []
    for rel in current:
        name, domain = page_name(rel), domain_of(page_name(rel))
        listing = groups.get(f"{base}assertions/{domain}", [])
        entry = f"* [[{name}]] - {describe(pages[rel])}（断言 {len(listing)} 篇）"
        for label, folder in (("断言目录", f"assertions/{domain}"), ("概念目录", f"concepts/{domain}")):
            if base + folder in groups:
                entry += "｜" + link(label, f"{folder}/index.md")
        lines.append(entry)
    return lines, [page_name(rel) for rel in current]


def shared_concepts(library, groups):
    base = f"{library}/" if library else ""
    size = len(groups.get(f"{base}concepts/_shared", []))
    return [f"* {link('concepts/_shared', 'concepts/_shared/index.md')} - {size} 篇"] if size else []


def library_index(wiki, library, pages, groups):
    """文件夹库自己的 index.md。"""
    maps, _ = map_lines(wiki, library, pages, groups)
    frame = wiki / library / "frame.md"
    lines = [f"# {page_name(library)}", "", HEADER, "", "# 框架", ""]
    lines += [f"* {link('frame', 'frame.md')} - {frame_summary(frame)}"] if frame.is_file() else ["* 暂无"]
    lines += ["", "# 领域", "", *(maps or ["* 暂无 Overview"])]
    shared = shared_concepts(library, groups)
    if shared:
        lines += ["", "# 跨领域", "", *shared]
    return "\n".join(lines) + "\n"


def frame_summary(path):
    """框架页「总问题」的第一段；写成提示框的，取框里的正文。"""
    if not path.is_file():
        return "（还没有框架页）"
    lines = [line.strip().lstrip("> ").strip() for line in section(read(path), "总问题").splitlines()]
    return plain(next((line for line in lines if line and not line.startswith("[!")), ""), 120) or "（无摘要）"


def render(wiki):
    """返回 {从页面根写起的路径: 文件内容}，只计算不写入。"""
    wiki = pages_root(wiki)
    pages = load_pages(wiki)
    libs = libraries(wiki)
    home = {domain_of(page_name(rel)): split_library(rel)[0]           # 图 → 它所在的文件夹库
            for rel, page in pages.items() if page.fields.get("type") == "overview"}
    groups = defaultdict(list)          # 论断按归属的图分，没进图的归在 assertions；概念卡按文件夹分
    shared = 0
    unplaced = assertions_dir(wiki).relative_to(wiki).as_posix()      # 还没进图的论断列在这里
    for rel, page in pages.items():
        library, inner = split_library(rel)
        base = f"{library}/" if library else ""
        parts = inner.split("/")
        if is_assertion_path(rel):
            owners = owners_of(page)
            shared += len(owners) > 1
            for domain in owners:
                groups[(f"{home[domain]}/" if home.get(domain) else "") + f"assertions/{domain}"].append(rel)
            if not owners:
                groups[unplaced].append(rel)
        elif parts[0] == "concepts" and len(parts) > 2:
            groups[f"{base}concepts/{parts[1]}"].append(rel)

    output = {}
    for folder, members in groups.items():
        title = "还没进图的断言" if folder == unplaced else folder
        lines = [f"# {title}", "", HEADER, ""]
        lines += [f"* [[{page_name(rel)}]] - {describe(pages[rel], full=True)}" for rel in sorted(members, key=page_name)]
        output[f"{folder}/index.md"] = "\n".join(lines) + "\n"
    for library in libs:
        output[f"{library}/index.md"] = library_index(wiki, library, pages, groups)

    loose = groups.get(unplaced, [])
    current = sum(in_dir(rel, "overviews") and not page.fields.get("superseded_by") for rel, page in pages.items())
    lines = [
        "# 知识库总目录", "", HEADER,
        "> 第一次进入这个库：先看概况和领域定位，再读 `log.md` 末尾了解最近发生的事，然后进入相关目录。", "",
        "# 概况", "",
        f"* 断言 {sum(is_assertion_path(rel) for rel in pages)} 篇，其中还没进图 {len(loose)} 篇",
        f"* Overview {current} 张，概念卡 {sum(in_dir(rel, 'concepts') for rel in pages)} 张",
    ]
    if libs:
        lines += ["", "# 文件夹库", ""]
        for library in libs:
            _, names = map_lines(wiki, library, pages, groups)
            lines.append(f"* {link(library, f'{library}/index.md')} - {frame_summary(wiki / library / 'frame.md')}"
                         f"（图 {len(names)} 张{'：' if names else ''}{'、'.join(names)}）")
    maps, _ = map_lines(wiki, "", pages, groups)
    if maps or not libs:
        lines += ["", "# 领域", "", *(maps or ["* 暂无 Overview"])]

    lines += ["", "# 跨领域", ""]
    across = [f"* 在两张以上图里的断言 {shared} 篇"] if shared else []
    across += shared_concepts("", groups)
    lines += across or ["* 暂无"]

    lines += ["", "# 还没进图", ""]
    if loose:
        lines.append(f"* {link('还没进图的断言', f'{unplaced}/index.md')} - {len(loose)} 篇")
        prefixes = Counter(page_name(rel).split("-")[0] for rel in loose)
        lines += [f"* 来源前缀 {name} - {size} 篇" for name, size in sorted(prefixes.items(), key=lambda x: (-x[1], x[0]))[:10]]
    else:
        lines.append("* 暂无")
    waiting = pending_digests(wiki, pages)
    if waiting:
        names = "、".join(waiting[:5]) + ("等" if len(waiting) > 5 else "")
        lines.append(f"* 尚未摄入的整理稿 {len(waiting)} 份：{plain(names, 120, False)}")

    lines += ["", "# 最近动态", ""]
    lines += recent_events(wiki) or ["* 暂无"]
    output["index.md"] = "\n".join(lines) + "\n"
    return output


def stale_files(wiki, output):
    """已生成但目录已没有页面的旧 index。"""
    wiki = pages_root(wiki)
    found = []
    for folder in [f"{base}{name}" for base in library_bases(wiki) for name in INDEXED_DIRS]:
        for path in [wiki / folder / "index.md", *(wiki / folder).glob("*/index.md")]:
            rel = path.relative_to(wiki).as_posix()
            if rel not in output and path.is_file():
                found.append(rel)
    return found


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    wiki = pages_root(sys.argv[1] if len(sys.argv) > 1 else ROOT / "wiki")
    output = render(wiki)
    for rel, content in output.items():
        (wiki / rel).parent.mkdir(parents=True, exist_ok=True)
        with (wiki / rel).open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    for rel in stale_files(wiki, output):
        (wiki / rel).unlink()
    print(f"已生成 {len(output)} 个 index")


if __name__ == "__main__":
    main()
