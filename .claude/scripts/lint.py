#!/usr/bin/env python3
"""知识库结构检查。规则见 .claude/contract.md，检查项说明见 lint SKILL。

用法: python lint.py [wiki 目录] [--json 结果路径]
有 fail 时退出码为 1。
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import digest_meta
import build_index
import sync_member_props
from wikilib import (log_path, CARD_BACK, CARD_FACE, MEMBER_COLUMNS, POINTER_COLUMNS, as_list, assertion_layout, assertions_dir,
                     compact, digest_dir, digest_paths, domain_of, has_section, in_dir, is_assertion_path, load_pages, member_name, members_csv, owners_of, page_name,
                     pages_root, pointer_tables, read, read_csv_table, ref, section, shown, split_footnote_tail, split_library, vault_root, wikilinks)

ROOT = Path(__file__).resolve().parents[2]
DIRS = {"assertion": "assertions", "overview": "overviews", "concept": "concepts"}
REQUIRED_FIELDS = ("title", "type", "last_updated")
REQUIRED_SECTIONS = {
    "assertion": ("论断", "对手", "依据", "条件", "反证", "来源说明"),
    "overview": ("核心追问", "对核心追问的回答", "逻辑总览图", "未关闭问题", "关联连接", "地图说明"),
    "concept": ("定义与起源", "核心要义", "实践应用", "常见误区", "出处", "关联连接"),
}
LEGACY_ASSERTION = ("核心论断", "逻辑推导", "适用边界")
# Overview 的节序，见 .claude/contract.md「Overview」；每条 ## 逻辑链 都记作“逻辑链”，
# ## 入门：{例子} 记作“入门”。成员表一节只在已有页面里出现，排在地图说明之后；已有页面可以没有入门和合起来看
OVERVIEW_ORDER = ("核心追问", "对核心追问的回答", "入门", "逻辑总览图", "逻辑链", "合起来看", "未关闭问题", "关联连接",
                  "地图说明", "成员表", "相邻但出界")
FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]\s]+)\](?!:)")
FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]\s]+)\]:", re.MULTILINE)
CLAIM_DEF_RE = re.compile(r"^\[\^([^\]\s]+)\]:[ \t]*\[\[(?!(?:(?!\]\]|\|).)*\.md(?:\||\]\]))", re.MULTILINE)   # 论断脚注：定义是指向论断页的双链；指向 .md 整理稿的是来源脚注
CARD_REQUIRED = CARD_FACE + ("依据",)        # 卡片；另见没有可写的就省略
# 卡面上限，超了只报黄灯。数字见 .claude/contract.md「论断」
CARD_LIMITS = {"论断": 120, "问题": 50, "对手": 60}
CONDITION_KINDS = ("前提：", "不代表：", "没讲：")
ITEM_RE = re.compile(r"^\s*[-*]\s+(.*)$", re.MULTILINE)
# 论断的修正记录，写法见 .claude/contract.md「修正记录」
FIX_SECTION = "修正记录"
FIX_HEAD_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) · (.+)$")
FIX_ITEMS = ("之前：", "理由：", "现在：")
ASSERTION_SECTIONS = set(CARD_FACE + CARD_BACK + REQUIRED_SECTIONS["assertion"] + LEGACY_ASSERTION)
LOG_VERBS = {"Ingest", "Reingest", "Overview", "Concept", "Deck", "Fix"}
RANK = {"pass": 0, "info": 1, "warn": 2, "fail": 3}


class Vault:
    def __init__(self, wiki):
        self.wiki = pages_root(wiki)
        self.root = vault_root(wiki)
        self.pages = load_pages(self.wiki)
        self.by_name = {page_name(rel): rel for rel in self.pages}
        digest = digest_dir(self.root)
        self.digests = {p.name for p in digest.rglob("*.md")} if digest.is_dir() else set()
        # 每张 Overview 的成员表 CSV：{相对路径: (行, 问题)}
        self.members = {rel: read_csv_table(members_csv(self.wiki, rel), MEMBER_COLUMNS)
                        for rel in self.of_type("overview")}

    def member_names(self, rel):
        return [member_name(row) for row in self.members.get(rel, ([], []))[0]]

    def of_type(self, kind):
        return {rel: p for rel, p in self.pages.items() if p.fields.get("type") == kind}


def where_assertions(vault):
    return assertions_dir(vault.wiki).relative_to(vault.root).as_posix()


def issue(level, file, text):
    return {"level": level, "file": file, "issue": text}


def check_contract(vault):
    found = []
    for rel, page in vault.pages.items():
        for error in page.errors:
            found.append(issue("fail", rel, f"YAML 错误: {error}"))
        for field in REQUIRED_FIELDS:
            if not page.fields.get(field):
                found.append(issue("fail", rel, f"缺必填字段: {field}"))
        kind = page.fields.get("type")
        if not kind:
            continue
        if kind not in DIRS:
            found.append(issue("fail", rel, f"type 不合法: {kind}"))
            continue
        if not in_dir(rel, DIRS[kind]):
            found.append(issue("fail", rel, f"type={kind} 但不在 {DIRS[kind]}/ 下"))
        if kind == "assertion" and split_library(rel)[0]:
            found.append(issue("fail", rel, f"论断只放在 {where_assertions(vault)}/，文件夹库里只放指针"))
        if kind in ("assertion", "concept") and not as_list(page.fields.get("sources")):
            found.append(issue("fail", rel, "sources 缺失或为空"))
        layout = assertion_layout(page.body) if kind == "assertion" else None
        required = {"legacy": LEGACY_ASSERTION, "card": CARD_REQUIRED}.get(layout, REQUIRED_SECTIONS[kind])
        for name in required:
            if not re.search(rf"^## {re.escape(name)}\s*$", page.body, re.MULTILINE):
                found.append(issue("fail", rel, f"缺强制节: ## {name}"))
        if layout == "card":
            found += card_issues(rel, page.body)
        if kind == "assertion":
            found += fix_record_issues(rel, page)
        if kind == "overview" and not re.search(r"^## 逻辑链", page.body, re.MULTILINE):
            found.append(issue("fail", rel, "至少需要一条 ## 逻辑链"))
        if kind == "overview":
            found += member_table_issues(vault, rel, page)
            found += overview_layout_issues(rel, page.body)
        date = str(page.fields.get("last_updated", ""))
        if date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            found.append(issue("warn", rel, f"last_updated 格式错误: {date}"))
        for item in page.unquoted:
            found.append(issue("warn", rel, f"缺双引号 {item}"))
    return found


def overview_layout_issues(rel, body):
    """Overview 的页面结构，全部是黄灯：节序，和论断脚注的引用、定义、位置。节序不同的旧图照样只报黄灯。
    论断脚注的定义放在页尾（最后一节之后），已有的图放在各逻辑链一节里，两处都不报。
    标来源的脚注（定义写整理稿路径，或双链指向 .md 整理稿）全页共用，只查有没有定义和重复定义。"""
    found = []
    warn = lambda text: found.append(issue("warn", rel, text))
    text = re.sub(r"```.*?```", "", body, flags=re.S)
    main, _ = split_footnote_tail(text)
    parts = re.split(r"^## (.+?)\s*$", main, flags=re.MULTILINE)      # [前言, 节名, 正文, 节名, 正文…]
    heads = [next((k for k in ("逻辑链", "入门") if h.startswith(k)), h) for h in parts[1::2]]
    order = [h for i, h in enumerate(heads) if h in OVERVIEW_ORDER and (i == 0 or heads[i - 1] != h)]
    expected = [h for h in OVERVIEW_ORDER if h in order]
    if order != expected:
        warn(f"节序应为 {'、'.join(expected)}，现在是 {'、'.join(order)}（节序不同的旧图可以照旧使用）")
    refs, defs = set(FOOTNOTE_REF_RE.findall(text)), FOOTNOTE_DEF_RE.findall(text)
    for name in sorted(refs - set(defs)):
        warn(f"脚注 [^{name}] 没有定义")
    claims = set(CLAIM_DEF_RE.findall(text))
    for name in sorted(claims - refs):
        warn(f"脚注定义 [^{name}] 没有被引用")
    for name in sorted({n for n in defs if defs.count(n) > 1}):
        warn(f"脚注 [^{name}] 定义了不止一次")
    for head, chunk in zip(heads, parts[2::2]):
        if head != "逻辑链":
            for name in CLAIM_DEF_RE.findall(chunk):
                warn(f"脚注定义 [^{name}] 在「{head}」一节里，论断脚注的定义集中放在页尾")
    return found


def card_issues(rel, body):
    """卡片的形状检查，全部是黄灯：节的顺序、卡面各节的上限和固定写法。"""
    found = []
    warn = lambda text: found.append(issue("warn", rel, text))
    order = [h for h in re.findall(r"^## (.+?)\s*$", body, re.MULTILINE) if h in CARD_FACE + CARD_BACK]
    expected = [h for h in CARD_FACE + CARD_BACK if h in order]
    if order != expected:
        warn(f"卡片节次顺序应为 {'、'.join(expected)}，现在是 {'、'.join(order)}")
    for name, limit in CARD_LIMITS.items():
        size = len(compact(section(body, name)))
        if size > limit:
            warn(f"## {name} {size} 字，上限 {limit}")
    question = section(body, "问题").strip()
    if question and not question.rstrip("。").endswith(("？", "?")):
        warn("## 问题 应是一句问句")
    for item in ITEM_RE.findall(section(body, "条件")):
        kind = next((k for k in CONDITION_KINDS if item.startswith(k)), None)
        if not kind:
            warn(f"## 条件 的条目要以 前提：/不代表：/没讲： 开头：{item[:20]}")
        elif len(compact(item[len(kind):])) > 40:
            warn(f"## 条件 一条超过 40 字：{item[:20]}")
    rebuttals = ITEM_RE.findall(section(body, "反证"))
    if not 1 <= len(rebuttals) <= 2:
        warn(f"## 反证 应有 1–2 条，现在 {len(rebuttals)} 条")
    for item in rebuttals:
        if "如果" not in item or "改成" not in item:
            warn(f"## 反证 要写成“如果……，改成……”：{item[:20]}")
        if len(compact(item)) > 60:
            warn(f"## 反证 一条超过 60 字：{item[:20]}")
    face = sum(len(compact(section(body, name))) for name in CARD_FACE)
    if face > 400:
        warn(f"卡面（问题到反证）{face} 字，目标 400 字以内")
    return found


def fix_record_issues(rel, page):
    """论断的「## 修正记录」，全部是黄灯：在页面最后，每条有日期、动了哪几节和 之前／理由／现在 三项，
    按日期从早到晚，last_updated 不早于最近一条。没有这一节的论断不查。"""
    body = page.body
    if not has_section(body, FIX_SECTION):
        return []
    found = []
    warn = lambda text: found.append(issue("warn", rel, text))
    if re.findall(r"^## (.+?)\s*$", body, re.MULTILINE)[-1] != FIX_SECTION:
        warn(f"## {FIX_SECTION} 应是页面最后一节")
    entries = []      # [[首行, 子项…]]
    for line in section(body, FIX_SECTION).splitlines():
        if line.startswith(("- ", "* ")):
            entries.append([line[2:].strip()])
        elif entries and line.strip().startswith(("- ", "* ")):
            entries[-1].append(line.strip()[2:].strip())
    if not entries:
        warn(f"## {FIX_SECTION} 里没有条目")
    dates = []
    for head, *items in entries:
        match = FIX_HEAD_RE.match(head)
        try:
            datetime.strptime(match.group(1) if match else "", "%Y-%m-%d")
        except ValueError:
            warn(f"## {FIX_SECTION} 的条目要以 `- YYYY-MM-DD · 节名` 开头：{head[:20]}")
            continue
        dates.append(match.group(1))
        unknown = [n for n in (s.strip() for s in match.group(2).split("、")) if n not in ASSERTION_SECTIONS]
        if unknown:
            warn(f"## {FIX_SECTION} {match.group(1)} 这条点名的不是论断的节：{'、'.join(unknown)}")
        missing = [k.rstrip("：") for k in FIX_ITEMS if not any(i.startswith(k) for i in items)]
        if missing:
            warn(f"## {FIX_SECTION} {match.group(1)} 这条缺 {'、'.join(missing)}")
    if dates != sorted(dates):
        warn(f"## {FIX_SECTION} 按日期从早到晚排，新的一条加在节末")
    updated = str(page.fields.get("last_updated", ""))
    if dates and re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated) and updated < max(dates):
        warn(f"last_updated（{updated}）早于最近一次修正（{max(dates)}）")
    return found


def member_table_issues(vault, rel, page):
    """成员表在同名 CSV，规则见页面契约「Overview」。页面里不再抄一份成员表格。"""
    found = []
    csv_rel = members_csv(vault.wiki, rel).relative_to(vault.root).as_posix()
    if has_section(page.body, "成员表"):
        if any(line.strip().startswith("|") for line in section(page.body, "成员表").splitlines()):
            found.append(issue("fail", rel, f"成员表是手写表格，成员只写在同名 CSV（{csv_rel}）里"))
    rows, problems = vault.members.get(rel, ([], []))
    found += [issue("fail", rel, f"成员表 CSV（{csv_rel}）: {p}") for p in problems]
    names = [member_name(row) for row in rows]
    for name in sorted({n for n in names if names.count(n) > 1}):
        found.append(issue("fail", rel, f"成员表 CSV 里 {name} 出现了不止一次"))
    if not problems and not rows:
        found.append(issue("warn", rel, "成员表 CSV 没有成员"))
    return found


def check_links(vault):
    found = []
    seeds = 0
    overview_names = {page_name(rel) for rel in vault.of_type("overview")}
    domains = overview_names | {domain_of(name) for name in overview_names}

    def require(rel, value, label):
        if page_name(ref(value)) not in vault.by_name:
            found.append(issue("fail", rel, f"{label} 指向不存在的页面: {ref(value)}"))

    for rel, page in vault.pages.items():
        for source in as_list(page.fields.get("sources")):
            name = ref(source)
            name = name if name.endswith(".md") else name + ".md"
            if name not in vault.digests:
                found.append(issue("fail", rel, f"sources 找不到整理稿: {name}"))
        for value in as_list(page.fields.get("belongs_to")):
            if page_name(ref(value)) not in domains:
                found.append(issue("fail", rel, f"belongs_to 指向不存在的 Overview: {ref(value)}"))
        for field in ("superseded_by", "revises"):
            for value in as_list(page.fields.get(field)):
                require(rel, value, field)
        for name, target, _ in wikilinks(section(page.body, "关联断言")):
            if name not in vault.by_name:
                found.append(issue("fail", rel, f"结构性链接断开: [[{target}]]"))
        for row in vault.members.get(rel, ([], []))[0]:
            if member_name(row) not in vault.by_name:
                found.append(issue("fail", rel, f"成员表 CSV 的论断找不到页面: {member_name(row)}"))
            paths, extra = digest_paths(row["来源"])
            for path in paths:
                if not (vault.root / path).is_file():
                    found.append(issue("warn", rel, f"成员表 CSV 的来源整理稿不存在: {path}"))
            if extra:
                found.append(issue("warn", rel, f"成员表 CSV 的来源没有只用 `；` 隔开: {member_name(row)}（{'、'.join(extra)}）"))
        for name, target, embed in wikilinks(page.body):
            if name in vault.by_name or name + ".md" in vault.digests:
                continue
            if embed and not re.search(r"\.\w+$", target.replace(".md", "")):
                found.append(issue("fail", rel, f"嵌入目标不存在: ![[{target}]]"))
            elif not embed:
                seeds += 1
    return found, {"seeded_concepts": seeds}


def check_orphans(vault):
    incoming, outgoing = Counter(), Counter()
    for rel, page in vault.pages.items():
        # 成员表 CSV 里的成员也算 Overview 的出链：正文里没有这条链接，但归属关系是声明过的
        names = [n for n, _, _ in wikilinks(page.body)] + vault.member_names(rel)
        targets = {vault.by_name[n] for n in names if n in vault.by_name} - {rel}
        outgoing[rel] = len(targets)
        incoming.update(targets)
    # 还没进图的论断没有链接是常态，不报
    return [issue("warn", rel, "既无入链也无出链")
            for rel, page in vault.pages.items()
            if not incoming[rel] and not outgoing[rel] and not (page.fields.get("type") == "assertion" and not owners_of(page))]


def current_members(vault):
    """{领域: (当前 Overview 路径, 成员表 CSV 里的论断名)}。"""
    members = {}
    for rel, page in vault.of_type("overview").items():
        if not page.fields.get("superseded_by"):
            members[domain_of(page_name(rel))] = (rel, set(vault.member_names(rel)))
    return members


def check_belongs(vault):
    found = []
    members = current_members(vault)
    for rel, page in vault.pages.items():
        kind = page.fields.get("type")
        if kind == "assertion":        # 论断不按文件夹认归属，只和成员表对
            for owner in owners_of(page):
                if owner in members and page_name(rel) not in members[owner][1]:
                    found.append(issue("warn", rel, f"声称属于 {owner}，但不在其成员表"))
            continue
        if kind != "concept" or "/_inbox/" in rel:
            continue
        owners = [domain_of(page_name(ref(v))) for v in as_list(page.fields.get("belongs_to"))]
        root = DIRS[kind]
        if owners and owners[0] in members and split_library(members[owners[0]][0])[0] != split_library(rel)[0]:
            found.append(issue("fail", rel, f"没有和 {owners[0]} 那张图放在同一个文件夹库"))
        if len(owners) >= 2 and not in_dir(rel, f"{root}/_shared"):
            found.append(issue("fail", rel, "多归属页面应在 _shared/"))
        if len(owners) == 1 and not in_dir(rel, f"{root}/{owners[0]}"):
            found.append(issue("fail", rel, f"belongs_to={owners[0]} 与所在目录不一致"))
    for domain, (rel, names) in members.items():
        for name in sorted(names):
            target = vault.pages.get(vault.by_name.get(name, ""))
            if target and domain not in [domain_of(page_name(ref(v))) for v in as_list(target.fields.get("belongs_to"))]:
                found.append(issue("warn", rel, f"成员 {name} 的 belongs_to 没有 {domain}"))
    return found + check_pointers(vault)


def check_pointers(vault):
    """指针表，见 .claude/contract.md「指针表」：指到的论断都在，没有重复，把握写法对。"""
    found = []
    for path in pointer_tables(vault.wiki):
        where = path.relative_to(vault.wiki).as_posix()
        rows, problems = read_csv_table(path, POINTER_COLUMNS)
        found += [issue("warn", where, f"指针表{text}") for text in problems]
        for name in sorted({member_name(row) for row in rows}):
            if not is_assertion_path(vault.by_name.get(name, "")):
                found.append(issue("fail", where, f"指针表的论断找不到页面: {name}"))
        for (name, part), times in Counter((member_name(row), row["段"]) for row in rows).items():
            if times > 1:
                found.append(issue("warn", where, f"指针表的“{part}”一段里重复 {times} 行: {name}"))
        odd = sorted({row["把握"] for row in rows} - {"准", "拿不准"})
        if odd:
            found.append(issue("warn", where, f"指针表的把握只写“准”或“拿不准”，实际有：{'、'.join(odd)}"))
    return found


def check_props(vault):
    """派生数据：论断页的 chain_role、attribution 和各图成员表 CSV 对不对得上，见页面契约「论断」；
    指针表的“图”列和论断的 belongs_to 对不对得上，见页面契约「指针表」。"""
    if not vault.pages:
        return []
    hint = "运行 python .claude/scripts/sync_member_props.py"
    plan = sync_member_props.plan(vault.root, pages=vault.pages)
    found = []
    overviews = {domain_of(page_name(rel)): rel for rel, page in vault.of_type("overview").items()
                 if not page.fields.get("superseded_by")}
    stale = Counter(d for _, _, owners in plan["changes"].values() for d in owners)
    holes = Counter(m["domain"] for m in plan["missing"])
    for domain in sorted(set(stale) | set(holes)):
        parts = []
        if stale[domain]:
            parts.append(f"{stale[domain]} 条论断的 chain_role／attribution 和成员表 CSV 对不上，{hint}")
        if holes[domain]:
            parts.append(f"{holes[domain]} 条论断的 belongs_to 含本图、成员表 CSV 里却没有，属性里这一项是空位")
        found.append(issue("warn", overviews.get(domain, f"belongs_to: {domain}"), "；".join(parts)))
    found += [issue("warn", path.relative_to(vault.wiki).as_posix(), f"指针表的“图”列和论断的 belongs_to 对不上，{hint}") for path in plan["pointers"]]
    found += [issue("warn", "wiki", text) for text in plan["problems"]]
    return found


MERMAID_BLOCK_RE = re.compile(r"```mermaid\n(.*?)```", re.S)
# 节点或 subgraph 的 ID 后面紧跟形状开头；长的写在前面
MERMAID_LABEL_RE = re.compile(r"(\w+)\s*(\(\(\(|\[\[|\[\(|\(\(|\(\[|\{\{|\[/|\[\\|\[|\(|\{|>)")
MERMAID_CLOSERS = "])}/\\"
MERMAID_SKIP_RE = re.compile(r"^\s*(%%|classDef\b|class\b|style\b|linkStyle\b|click\b|graph\b|flowchart\b|direction\b)")


def mermaid_labels(block):
    """逐个节点标签给出 (标签原文, 是否用直双引号定界, 能否解析)。规则见 .claude/contract.md「Mermaid」。"""
    for line in block.splitlines():
        if MERMAID_SKIP_RE.match(line):
            continue
        line = re.sub(r"\|[^|]*\|", " ", line)      # 边标签
        pos = 0
        while (m := MERMAID_LABEL_RE.search(line, pos)):
            rest = line[m.end():]
            if rest.startswith('"'):
                close = rest.find('"', 1)
                after = rest[close + 1:close + 2] if close > 0 else ""
                ok = close > 0 and after != "" and after in MERMAID_CLOSERS
                yield rest[:close + 1] if close > 0 else rest, True, ok
                pos = m.end() + (close + 1 if close > 0 else len(rest))
            else:
                end = next((i for i, c in enumerate(rest) if c in "])}"), len(rest))
                text = rest[:end]
                yield text, False, not re.search(r'[\[\](){}|"]', text)
                pos = m.end() + end + 1


def check_mermaid(vault):
    found = []
    unquoted = Counter()
    for rel, page in vault.pages.items():
        for block in MERMAID_BLOCK_RE.findall(page.body):
            for text, quoted, ok in mermaid_labels(block):
                if not ok:
                    found.append(issue("fail", rel, f"Mermaid 节点标签画不出来，文字要放进直双引号、文字里不用直双引号: {text.strip()[:40]}"))
                elif not quoted:
                    unquoted[rel] += 1
            if page.fields.get("type") != "overview":
                continue
            for line in block.splitlines():
                if re.search(r"-\.->|-->|---", line) and "|" not in line and not re.search(r"--\s*\S.*?--", line):
                    found.append(issue("warn", rel, f"Mermaid 边缺标签: {line.strip()[:40]}"))
    if unquoted:
        pages = "、".join(rel for rel, _ in unquoted.most_common(5))
        found.append(issue("warn", "wiki", f"{len(unquoted)} 个页面共 {sum(unquoted.values())} 个 Mermaid 节点标签没用直双引号定界"
                                           f"（能画出来；用弯引号定界的，引号会显示在节点里），最多的几页：{pages}"))
    # Skill 模板里的示例图会被照抄，画不出来的也报
    skills = vault.root / ".claude" / "skills"
    for path in sorted(skills.rglob("*.md")) if skills.is_dir() else ():
        for block in MERMAID_BLOCK_RE.findall(read(path)):
            for text, _, ok in mermaid_labels(block):
                if not ok:
                    found.append(issue("fail", path.relative_to(vault.root).as_posix(),
                                       f"Mermaid 示例图的节点标签画不出来: {text.strip()[:40]}"))
    return found


def check_index(vault):
    found = []
    output = build_index.render(vault.wiki)
    for rel, content in output.items():
        path = vault.wiki / rel
        if not path.is_file():
            found.append(issue("warn", shown(vault.wiki, rel), "index 缺失，运行 build_index.py"))
        elif read(path).replace("\r\n", "\n") != content:
            found.append(issue("warn", shown(vault.wiki, rel), "index 已过期，运行 build_index.py"))
    return found


def check_log(vault):
    path = log_path(vault.wiki)
    shown_log = shown(vault.wiki, "log.md")
    if not path.is_file():
        return [issue("warn", shown_log, "log.md 不存在")]
    found = []
    dated = False
    for number, line in enumerate(read(path).splitlines(), 1):
        where = f"{shown_log}:{number}"
        if line.startswith("## "):
            title = line[3:].strip()
            try:
                datetime.strptime(title, "%Y-%m-%d")
                dated = True
            except ValueError:
                found.append(issue("fail", where, f"日期分组不合法: {title}"))
        elif line.startswith(("* ", "- ")):
            if not dated:
                found.append(issue("fail", where, "条目不在日期分组下"))
                continue
            match = re.match(r"\* \*\*(\w+)\*\*[:：]", line)
            if not match:
                found.append(issue("warn", where, "条目应为 `* **动作词**: 内容`"))
            elif match.group(1) not in LOG_VERBS:
                found.append(issue("warn", where, f"未约定的动作词: {match.group(1)}"))
    return found


def check_inbox(vault):
    files = [vault.wiki / rel for rel, page in vault.of_type("assertion").items() if not owners_of(page)]
    old = sum(time.time() - p.stat().st_mtime > 30 * 86400 for p in files)
    found = [issue("info", where_assertions(vault), f"{old} 篇超过 30 天没进任何一张图")] if old else []
    return found, {"count": len(files), "older_than_30_days": old}


def check_digest(vault):
    """填了作者的整理稿在不在“作者/系列”的位置上，规则见 contract「整理稿的字段与位置」。没填作者的只计数。"""
    root = vault.root
    plan = digest_meta.place_plan(root)
    found = [issue("warn", m["from"], f"整理稿不在按作者和系列定的位置，应在 {m['to']}，运行 digest_meta.py place")
             for m in plan["moves"]]
    where = digest_dir(root).relative_to(root).as_posix()
    found += [issue("warn", where, text) for text in plan["problems"]]
    if plan["unplaced"]:
        found.append(issue("info", where, f"{len(plan['unplaced'])} 份整理稿没填作者，不归位"))
    return found


CHECKS = (check_contract, check_links, check_orphans, check_belongs, check_props, check_mermaid, check_index, check_log,
          check_inbox, check_digest)


def run(wiki):
    vault = Vault(wiki)
    checks = {}
    for function in CHECKS:
        result = function(vault)
        issues, extra = result if isinstance(result, tuple) else (result, {})
        status = max((i["level"] for i in issues), key=RANK.get, default="pass")
        checks[function.__name__[len("check_"):]] = {"status": status, "issues": issues, **extra}
    overall = max((c["status"] for c in checks.values()), key=RANK.get)
    return {"pages": len(vault.pages), "overall": overall, "checks": checks}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wiki", nargs="?", type=Path, default=ROOT / "wiki")
    parser.add_argument("--json", type=Path, default=Path(__file__).with_name("lint_result.json"))
    args = parser.parse_args()
    if not pages_root(args.wiki).is_dir():
        parser.error(f"库目录不存在: {args.wiki}")
    result = run(args.wiki)
    args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, check in result["checks"].items():
        print(f"{check['status']:>5}  {name}  {len(check['issues'])}")
    print(f"总体: {result['overall']}（{result['pages']} 页）  明细: {args.json}")
    return 1 if result["overall"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
