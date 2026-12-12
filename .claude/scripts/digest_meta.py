#!/usr/bin/env python3
"""整理稿的作者、系列、发布日期三个字段，和按它们定的位置：核对、回填、归位。规则见 .claude/contract.md「整理稿的字段与位置」。

位置：有系列的放 raw/digest/{作者}/{系列}/，文件名前加系列内按发布日期排的序号（`01-原名.md`）；
没有系列的放 raw/digest/{作者}/单篇/，不改名；没有作者的不动。
总库里，这里和下面写的 raw/digest/ 都是 论断库/digest/。

能从原稿推出来的只有两个，推法固定：
- published：原稿文件名里的 YYYY-MM-DD；文件名里没有时，看原稿前 5 行有没有单独成行的 YYYY-MM-DD 或 YYYY年M月D日
  （外面可以包一层括号，年月日可以写汉字数字，如“（一九二五年十二月一日）”；只到月的不认）
  （带时刻的“2026年08月02日 16:37”多是转写时间，不认）。文件名里的日期是下载日期的库，用 --fields 不补日期；
- series：原稿文件名开头的方括号标签，如 `[Agentic RL][02] …` → `Agentic RL`。去掉空白、不分大小写后相同的算同一个系列，
  fill 统一成库里最常见的写法，check 把仍有几种写法的列在 series_variants。
作者推不出来（转录稿只记“发言人”），digest 时由模型从正文认，认不出就不写。
回填老库时可以加 --author-prefix：取整理稿文件名第一个“-”之前的部分当作者（如 `作者甲-021-…` → 作者甲），
只适用于整理稿按“作者-序号-标题”命名的库。

用法:
  python -X utf8 digest_meta.py check                       # 核对全库：缺字段、和原稿推出的值对不上
  python -X utf8 digest_meta.py check 整理稿...             # 只查点名的几份，打印几行文字
  python -X utf8 digest_meta.py check --task 任务单.json    # 点名的是 digest 任务单里的目标整理稿（pipeline_prep.py scan 写的）
  python -X utf8 digest_meta.py fill [--author-prefix]      # 列出回填计划（只补缺的字段，不改已有的）
  python -X utf8 digest_meta.py fill [--author-prefix] --apply
  python -X utf8 digest_meta.py fill --author 讲者 [--series 系列] [--fields author,series] --apply   # 单一讲者或单一系列的库
  python -X utf8 digest_meta.py place [--apply]             # 列出（或执行）归位：移动、加或改序号
place 执行时同步页面和 CSV 里写的整理稿路径和文件名（log.md 是历史，不改），以及 wiki/.ingest-index.json 的键。
输出 JSON。check 有对不上的、fill 有写不进的、place 有问题的时退出码为 1；缺字段只列出，不算失败。

check 点名整理稿时不输出 JSON，每份一行“通过”或“要补”，要补的几项缩进列在下面：字段和原稿推出的值对不上、
系列的写法和库里这个系列最常见的写法不同、frontmatter 缺必填字段或 raw_path 指的原稿不存在、缺固定节
（核心洞察、目录、核心结论，见 .claude/skills/digest/references/digest.md「页面结构」）。没填的作者、日期只列出。
有“要补”的或找不到点名的文件时退出码为 1。
"""

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from wikilib import log_path, GROUPS, SHARED, digest_dir as digest_folder, has_section, is_pool, parse_frontmatter, read, ref

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ("author", "series", "published")
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
CN_DATE_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
CN_NUM_DATE_RE = re.compile(r"([〇○零一二三四五六七八九]{4})年([一二三四五六七八九十]{1,2})月([一二三四五六七八九十]{1,3})日")
CN_DIGITS = {c: i for i, c in enumerate("零一二三四五六七八九")} | {"〇": 0, "○": 0}
BRACKETS = "（）()"


def cn_number(text):
    """汉字数字 → int：年份逐位读（一九四〇），月日按十进位读（十一、二十五）。"""
    if "十" not in text:
        return int("".join(str(CN_DIGITS[c]) for c in text))
    tens, _, ones = text.partition("十")
    return (CN_DIGITS[tens] if tens else 1) * 10 + (CN_DIGITS[ones] if ones else 0)


def line_date(line):
    """单独成行的日期 → YYYY-MM-DD；外面可以包一层全角或半角括号，年月日可以写汉字数字。"""
    line = line.strip()
    if len(line) > 2 and line[0] in BRACKETS and line[-1] in BRACKETS:
        line = line[1:-1].strip()
    m = DATE_RE.fullmatch(line) or CN_DATE_RE.fullmatch(line)
    if m:
        y, mo, d = (int(g) for g in m.groups())
    else:
        m = CN_NUM_DATE_RE.fullmatch(line)
        if not m:
            return None
        y, mo, d = (cn_number(g) for g in m.groups())
    return f"{y:04d}-{mo:02d}-{d:02d}" if 1 <= mo <= 12 and 1 <= d <= 31 else None
SERIES_RE = re.compile(r"^\[([^\]\[]+)\]")


def digests(root):
    folder = digest_folder(root)
    for path in sorted(folder.rglob("*.md")) if folder.is_dir() else []:
        parsed = parse_frontmatter(read(path))
        if parsed.fields.get("type") == "digest":
            yield path, parsed.fields


def infer(root, fields, head=True):
    """从 raw_path 指向的原稿推出 {published, series}，推不出的不放。head 为假时只看文件名，不打开原稿。"""
    raw = ref(fields.get("raw_path", "")).replace("\\", "/")
    if not raw:
        return {}
    name = Path(raw).stem
    found = {}
    match = SERIES_RE.match(name)
    if match and match.group(1).strip():
        found["series"] = match.group(1).strip()
    match = DATE_RE.search(name)
    if match:
        found["published"] = "-".join(match.groups())
    else:
        path = root / raw
        try:
            lines = read(path).splitlines()[:5] if head and path.is_file() else []
        except UnicodeDecodeError:          # PDF、音频这类原稿没有文字开头可看
            lines = []
        for line in lines:
            # 只认单独成行的日期：“2026年08月02日 16:37”这种带时刻的多是转写时间，不是发布日期
            date = line_date(line)
            if date:
                found["published"] = date
                break
    return found


def author_from_prefix(path):
    head = path.stem.split("-", 1)[0].strip()
    return head if head and head != path.stem and not head.isdigit() and len(head) <= 8 else None


def value(fields, key):
    v = fields.get(key)
    return str(v).strip() if v not in (None, "", []) else None


def series_key(name):
    """系列名比较用：去掉空白、不分大小写。“LLM+RL”和“LLM + RL”算同一个系列。"""
    return re.sub(r"\s+", "", name).casefold()


def variants(names):
    """[系列名...] → [[写法...]]：同一个系列有两种以上写法的。"""
    seen = {}
    for n in names:
        seen.setdefault(series_key(n), Counter())[n] += 1
    return [sorted(c, key=lambda n: (-c[n], n)) for c in seen.values() if len(c) > 1]


def mismatches(root, fields):
    """一份整理稿里和原稿推出的值对不上的字段：[{field, have, from_source}]。系列只比 series_key。"""
    guess = infer(root, fields)
    found = []
    for key in ("published", "series"):
        have, want = value(fields, key), guess.get(key)
        same = (series_key(have) == series_key(want)) if key == "series" and have and want else have == want
        if have and want and not same:
            found.append({"field": key, "have": have, "from_source": want})
    return found


def check(root):
    out = {"digests": 0, "missing_author": [], "missing_published": [], "mismatches": [], "series_variants": []}
    names = []
    for path, fields in digests(root):
        out["digests"] += 1
        rel = path.relative_to(root).as_posix()
        if value(fields, "series"):
            names.append(value(fields, "series"))
        if not value(fields, "author"):
            out["missing_author"].append(rel)
        if not value(fields, "published"):
            out["missing_published"].append(rel)
        out["mismatches"] += [{"digest": rel, **m} for m in mismatches(root, fields)]
    out["series_variants"] = variants(names)
    return out


REQUIRED = ("title", "source", "raw_path", "last_updated")
FIXED_SECTIONS = ("核心洞察", "目录", "核心结论")


def known_values(root):
    """库里已有的作者和系列：{authors: {作者: 份数}, series: {系列: 作者或 None}}，份数多的在前。

    同一个系列有几种写法时只列最常见的那种；作者取这个系列里最常见的。
    """
    authors, series = Counter(), {}
    for _, fields in digests(root):
        author, name = value(fields, "author"), value(fields, "series")
        if author:
            authors[author] += 1
        if name:
            entry = series.setdefault(series_key(name), {"spellings": Counter(), "authors": Counter()})
            entry["spellings"][name] += 1
            if author:
                entry["authors"][author] += 1

    def top(counter):
        return min(counter, key=lambda n: (-counter[n], n)) if counter else None

    ranked = sorted(series.values(), key=lambda e: (-sum(e["spellings"].values()), top(e["spellings"])))
    return {"authors": dict(sorted(authors.items(), key=lambda kv: (-kv[1], kv[0]))),
            "series": {top(e["spellings"]): top(e["authors"]) for e in ranked}}


def check_files(root, paths):
    """只查点名的几份整理稿，返回 (输出的行, 是否通过)。路径相对 root，也可以给绝对路径。

    每份一行“通过”或“要补”，要补的几项缩进列在下面；没填的作者、日期只列出，不算要补。
    """
    root = Path(root).resolve()
    common = {series_key(name): name for name in known_values(root)["series"]}
    lines, ok = [], True
    for given in paths:
        path = Path(given)
        path = (path if path.is_absolute() else root / path).resolve()
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        if not path.is_file():
            lines.append(f"{rel}：找不到这份整理稿")
            ok = False
            continue
        parsed = parse_frontmatter(read(path))
        fields = parsed.fields
        if fields.get("type") != "digest":
            lines.append(f"{rel}：要补")
            lines.append("  frontmatter 的 type 不是 digest")
            ok = False
            continue
        problems = [f"frontmatter 写法有误：{e}" for e in parsed.errors]
        lacking = [k for k in REQUIRED if not value(fields, k)]
        if lacking:
            problems.append("frontmatter 缺：" + "、".join(lacking))
        raw = ref(fields.get("raw_path", "")).replace("\\", "/")
        if raw and not (root / raw).is_file():
            problems.append(f"raw_path 指的原稿不存在：{raw}")
        absent = [name for name in FIXED_SECTIONS if not has_section(parsed.body, name)]
        if absent:
            problems.append("缺节：" + "、".join(absent))
        problems += [f"{m['field']} 写的是 {m['have']}，按原稿应是 {m['from_source']}" for m in mismatches(root, fields)]
        series = value(fields, "series")
        if series and common.get(series_key(series), series) != series:
            problems.append(f"series 写的是「{series}」，库里这个系列写作「{common[series_key(series)]}」，照库里的写")
        lines.append(f"{rel}：{'要补' if problems else '通过'}")
        lines += [f"  {p}" for p in problems]
        unfilled = [k for k in ("author", "published") if not value(fields, k)]
        if unfilled:
            lines.append("  没填：" + "、".join(unfilled) + "（原稿里认不出就不填）")
        ok = ok and not problems
    return lines, ok


def line_for(key, val):
    if key == "published":
        return f"{key}: {val}"
    return f"{key}: '{val}'" if '"' in val else f'{key}: "{val}"'


def insert(text, lines):
    """把字段行插进 frontmatter：last_updated 之前，没有就放在结束标记之前。保留原来的换行符和 BOM。"""
    bom = text.startswith("﻿")
    body = text.lstrip("﻿")
    nl = "\r\n" if "\r\n" in body else "\n"
    rows = body.split(nl)
    if not rows or rows[0].strip() != "---":
        raise ValueError("没有 frontmatter")
    end = next((i for i, r in enumerate(rows[1:], 1) if r.strip() == "---"), None)
    if end is None:
        raise ValueError("frontmatter 没有结束标记")
    at = next((i for i in range(1, end) if rows[i].startswith("last_updated:")), end)
    rows[at:at] = lines
    return ("﻿" if bom else "") + nl.join(rows)


def fill(root, author_prefix=False, apply=False, author=None, series=None, fields=FIELDS):
    """author、series 给了就用于全部缺这个字段的整理稿（单一讲者、单一系列的库）；fields 限定只补哪几个字段。"""
    out = {"digests": 0, "planned": [], "unchanged": 0, "failed": [], "series_unified": []}
    wanted = set(fields)
    items = [(path, meta, infer(root, meta)) for path, meta in digests(root)]
    # 同一个系列的几种写法统一成最常见的那种（已有的字段也算进来，但不改它们）
    names = [value(f, "series") or g.get("series") for _, f, g in items]
    spelling = {}
    for group in variants([n for n in names if n]):
        spelling.update({series_key(n): group[0] for n in group})
        out["series_unified"].append(group)
    for path, fields_of, guess in items:
        out["digests"] += 1
        rel = path.relative_to(root).as_posix()
        if "series" in guess:
            guess["series"] = spelling.get(series_key(guess["series"]), guess["series"])
        if author_prefix:
            a = author_from_prefix(path)
            if a:
                guess["author"] = a
        if author:
            guess["author"] = author
        if series:
            guess["series"] = series
        add = {k: guess[k] for k in FIELDS if k in wanted and k in guess and not value(fields_of, k)}
        if not add:
            out["unchanged"] += 1
            continue
        out["planned"].append({"digest": rel, **add})
        if apply:
            try:
                text = path.read_bytes().decode("utf-8")
                new = insert(text, [line_for(k, add[k]) for k in FIELDS if k in add])
                path.write_bytes(new.encode("utf-8"))
            except (ValueError, OSError, UnicodeDecodeError) as exc:
                out["failed"].append({"digest": rel, "error": str(exc)})
    out["applied"] = apply
    return out


SINGLE = "单篇"
SEQ_RE = re.compile(r"^\d+-")
UNSAFE = re.compile(r'[<>:"/\\|?*]')
# 文件名作为引用出现时，前面只能是这些字符（或行首），避免把别的名字的后半截当成它
BOUNDARY = r"""(?:^|(?<=[\s\[/`"'(（|,，、:：]))"""


def folder_name(name):
    """作者、系列名用作文件夹名：去掉 Windows 不允许的字符和末尾的点、空格。"""
    return UNSAFE.sub("_", name).strip().rstrip(". ") or "_"


def in_series_folder(rel):
    """rel 相对 raw/digest/。只有 place 会把文件放进“作者/系列/”两层下，那里的文件名带一个序号前缀。"""
    return len(rel.parts) == 3 and rel.parts[1] != SINGLE and not rel.parts[0].startswith("_")


def series_order(rows):
    """rows 是 [(published 或 None, 原名, 路径)]。有日期的按日期排；没日期的跟在按原名排在它前面的那一篇后面，前面没有的排最前。"""
    keyed, carry = [], ""
    for published, base, path in sorted(rows, key=lambda r: r[1]):
        if published:
            carry = published
        keyed.append(((published or carry, base), published, base, path))
    keyed.sort(key=lambda r: r[0])
    return [(published, base, path) for _, published, base, path in keyed]


def place_plan(root):
    """返回 {moves: [{from, to}], unplaced: [缺作者的], problems: [...]}，路径相对 root。"""
    digest_dir = digest_folder(root)
    items, names, problems, unplaced = [], {}, [], []
    for path, fields in digests(root):
        rel = path.relative_to(digest_dir)
        base = SEQ_RE.sub("", path.name, count=1) if in_series_folder(rel) else path.name
        names.setdefault(base, []).append(path)
        author = value(fields, "author")
        if not author:
            unplaced.append(path.relative_to(root).as_posix())
            continue
        items.append((path, base, author, value(fields, "series"), value(fields, "published")))
    dup = {b for b, ps in names.items() if len(ps) > 1}
    for b in sorted(dup):
        problems.append("文件名不唯一，不动：" + "、".join(p.relative_to(root).as_posix() for p in names[b]))
    groups = {}
    for path, base, author, series, published in items:
        if base in dup:
            continue
        key = (folder_name(author), folder_name(series) if series else None)
        groups.setdefault(key, []).append((published, base, path))
    moves = []
    for (author, series), rows in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")):
        rows = series_order(rows)
        width = max(2, len(str(len(rows))))
        for i, (_, base, path) in enumerate(rows, 1):
            if series:
                target = digest_dir / author / series / f"{i:0{width}d}-{base}"
            else:
                target = digest_dir / author / SINGLE / base
            if target != path:
                moves.append({"from": path.relative_to(root).as_posix(), "to": target.relative_to(root).as_posix()})
    return {"moves": moves, "unplaced": unplaced, "problems": problems}


def write_json(path, data):
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def ref_rewriter(moves):
    """返回 text → text 的函数：把整理稿的旧路径换成新路径，改了名的旧文件名换成新文件名。"""
    paths = {m["from"]: m["to"] for m in moves}
    renamed = {Path(m["from"]).stem: Path(m["to"]).stem for m in moves if Path(m["from"]).name != Path(m["to"]).name}
    path_re = re.compile("|".join(re.escape(k) for k in sorted(paths, key=len, reverse=True))) if paths else None
    name_re = None
    if renamed:
        alt = "|".join(re.escape(k) for k in sorted(renamed, key=len, reverse=True))
        name_re = re.compile(BOUNDARY + "(" + alt + r")(?=\.md|\]\]|\||#)", re.MULTILINE)

    def rewrite(text):
        new = path_re.sub(lambda m: paths[m.group(0)], text) if path_re else text
        return name_re.sub(lambda m: renamed[m.group(1)], new) if name_re else new
    return rewrite


def rewrite_refs(root, moves):
    """同步页面里写的整理稿路径，和改了名的整理稿文件名。返回改过的文件数。"""
    paths = {m["from"]: m["to"] for m in moves}
    rewrite = ref_rewriter(moves)
    touched = 0
    wiki = root / "wiki"
    folders = [root / name for name in (SHARED, *GROUPS)] if is_pool(wiki) else [wiki]
    for path in sorted(p for folder in folders for kind in ("*.md", "*.csv") for p in folder.rglob(kind)):
        # log 是历史记录，只追加，不改旧条目；整理稿的正文不改
        if path == log_path(wiki) or path.is_relative_to(digest_folder(root)):
            continue
        text = path.read_bytes().decode("utf-8")
        new = rewrite(text)
        if new != text:
            path.write_bytes(new.encode("utf-8"))
            touched += 1
    index = wiki / ".ingest-index.json"
    if index.is_file():
        data = json.loads(index.read_text(encoding="utf-8-sig"))
        entries = data.get("entries", {})
        hits = [k for k in entries if k in paths]
        for k in hits:
            entries[paths[k]] = entries.pop(k)
        if hits:
            write_json(index, data)
    return touched


def place(root, apply=False):
    out = place_plan(root)
    out["applied"] = False
    if not apply or not out["moves"]:
        return out
    staged = []
    for m in out["moves"]:          # 先挪到临时名，再放到目标，改序号时不会互相占名
        src = root / m["from"]
        tmp = src.with_name(src.name + ".placing")
        shutil.move(str(src), str(tmp))
        staged.append((tmp, root / m["to"]))
    for tmp, dst in staged:
        if dst.exists():
            raise SystemExit(f"目标已存在，停止：{dst}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(tmp), str(dst))
    digest_dir = digest_folder(root)
    for folder in sorted({(root / m["from"]).parent for m in out["moves"]}, key=lambda p: -len(p.parts)):
        if folder != digest_dir and folder.name != "_inbox" and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    out["pages_updated"] = rewrite_refs(root, out["moves"])
    out["applied"] = True
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["check", "fill", "place"])
    ap.add_argument("digests", nargs="*", help="check：只查这几份整理稿，打印几行文字；不写就查全库、输出 JSON")
    ap.add_argument("--task", help="check：只查这张 digest 任务单里的目标整理稿")
    ap.add_argument("--author-prefix", action="store_true", help="fill：用整理稿文件名第一个“-”之前的部分当作者")
    ap.add_argument("--author", help="fill：给所有缺作者的整理稿填这个作者（单一讲者的库）")
    ap.add_argument("--series", help="fill：给所有缺系列的整理稿填这个系列（整库是一个系列时）")
    ap.add_argument("--fields", default=",".join(FIELDS), help="fill：只补这几个字段，逗号分隔，默认三个都补")
    ap.add_argument("--apply", action="store_true", help="fill、place：真的写入或移动")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    root = Path(args.root)
    named = [d.replace("\\", "/") for d in args.digests]
    if args.task:
        task = Path(args.task)
        try:
            named += [i["target"] for i in json.loads(read(task if task.is_absolute() else root / task))["items"]]
        except (OSError, ValueError, KeyError, TypeError) as error:
            ap.error(f"读不了任务单 {args.task}：{error}")
    if named:
        if args.command != "check":
            ap.error("只有 check 可以点名整理稿")
        lines, ok = check_files(root, named)
        print("\n".join(lines))
        sys.exit(0 if ok else 1)
    if args.command == "check":
        result = check(root)
        bad = bool(result["mismatches"])
    elif args.command == "fill":
        result = fill(root, args.author_prefix, args.apply, args.author, args.series,
                      [f.strip() for f in args.fields.split(",") if f.strip()])
        bad = bool(result["failed"])
    else:
        result = place(root, args.apply)
        bad = bool(result["problems"])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
