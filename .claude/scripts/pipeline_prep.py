#!/usr/bin/env python3
"""/pipeline 派发前的机械准备：查状态、写任务单、拼读取包。只读 wiki 和 raw，只写 --out 目录。

工作流里的 Agent 只跑这个脚本、读它写的任务单，不自己找样例、不自己拼路径。流程见 pipeline SKILL。

用法:
  python -X utf8 pipeline_prep.py scan [--sources 路径...] [--out 目录]
      列出待 digest 的素材。同一份素材的其他格式、写在「跳过的素材.txt」里的跳过，可能重复而拿不准的列在 unsure；
      --sources 点名的不查重复。一份一张任务单 digest/group-NN.json，给一个 Agent：素材、转好的 md 文本、目标整理稿、模板，
      按原稿推出的系列和日期，库里已有的作者和系列写法，契约「整理稿的字段与位置」一节的原文，检查命令。
  python -X utf8 pipeline_prep.py text 素材... [--out 目录]
      把素材转成 md 文本放进 text/，单独跑 /digest、/ingest 时用。规则见 source_text。
  python -X utf8 pipeline_prep.py groups [--out 目录]
      重新查 raw/digest/ 下每份整理稿的状态，processed 的跳过；只缺日志的归 wrap_only；
      其余一份一张任务单 ingest/group-NN.md，是直接读的 Markdown，附一份按相关度挑出的已有论断读取包，给一个 Agent。
  任务单编号 NN 至少两位，份数上百时位数跟着加（见 task_name），pipeline.js 按同一规则拼路径。
  python -X utf8 pipeline_prep.py existing 整理稿... [--out 目录]
      单独跑 /ingest 时用：给这几份整理稿拼一份可能相关的已有论断读取包，写 ingest/existing-solo-NN.md。
  python -X utf8 pipeline_prep.py pack-members --dir 提案目录 --maps 地图清单.json|- [--out 目录]
      按 placement.csv 把每张图的成员论断（卡面和来源整理稿）拼成读取包，每张图写一张任务单 build/map-NN.json。
      --maps 写 - 时从标准输入读地图清单，并由脚本存成 build/maps.json。
  python -X utf8 pipeline_prep.py dedup [--out 目录] [--threshold 0.45]
      对本轮 ingest 产出的论断，和全库论断按标题与「论断」一节的相似度列出查重候选对。
  python -X utf8 pipeline_prep.py status [--all] [--out 目录]
      本轮 plan.json 里的整理稿（--all 时是 raw/digest/ 下全部）逐份查摄入状态，列出不是 processed 的。

读取包按 .claude/contract.md「读取层」取内容，新旧两种论断结构都认。
所有子命令把结果 JSON 打到 stdout，固定字段见各函数的文档字符串。路径一律是仓库相对路径、正斜杠。
"""

import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import digest_meta
import ingest_status
import lint
from wikilib import PLACEMENT_COLUMNS, as_list, digest_dir, layer, shown, sources_dir, page_name, parse_frontmatter, read, read_csv_table, ref, section

ROOT = Path(__file__).resolve().parents[2]
OUT = ".claude/staging/pipeline"
TEXT_SUFFIXES = {".md", ".txt", ".srt", ".vtt"}
DIGEST_TEMPLATE = ".claude/skills/digest/references/digest.md"
ASSERTION_TEMPLATE = ".claude/skills/ingest/references/assertion.md"
DIGEST_SKILL = ".claude/skills/digest/SKILL.md"
INGEST_SKILL = ".claude/skills/ingest/SKILL.md"
CONTRACT = ".claude/contract.md"
DIGEST_FIELDS_SECTION = "整理稿的字段与位置"
SHARD_CHARS = 12000  # 一份读取包的字符上限。中文约 3 字节一字，1.2 万字约 3.6 万字节，留在单次 Read 的 2.5 万 token 以内
PACK_TOP = 60        # ingest 读取包最多带多少条已有论断
PACK_DEEP = 15       # 其中重合度最高的这么多条给卡面（L2），其余只给「论断」「问题」两节（L1）
EXISTING_NOTE = ("读取包按字面重合度挑选：前几条是卡面，其余只有「论断」「问题」两节。判断“已被覆盖”或“矛盾”时，"
                 "打开那一页读全文，对着它卡面的原句判断")


def rel(root, path):
    """仓库相对路径；--out 指到仓库外时给正斜杠绝对路径。"""
    path = Path(path).resolve()
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clean_dir(folder, pattern):
    """重写任务单前清掉上一轮同类文件，免得 Agent 读到旧单。"""
    if folder.is_dir():
        for old in folder.glob(pattern):
            old.unlink()


def shards(blocks, limit=SHARD_CHARS):
    """把文本块按字符上限切片，块不拆开；单块超限独占一片。"""
    out, current, size = [], [], 0
    for block in blocks:
        if current and size + len(block) > limit:
            out.append(current)
            current, size = [], 0
        current.append(block)
        size += len(block)
    if current:
        out.append(current)
    return ["\n".join(part) for part in out]


def write_shards(folder, stem, header, blocks):
    paths = []
    for i, text in enumerate(shards(blocks), 1):
        path = folder / f"{stem}-{i:02d}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{header}（第 {i} 片）\n\n{text}\n", encoding="utf-8")
        paths.append(path)
    return paths


def bigrams(text):
    text = re.sub(r"\s+", "", text)
    return {text[i:i + 2] for i in range(len(text) - 1)}


def strip_prefix(title):
    """论断标题去掉“来源前缀-”，只比较主张本身。"""
    return title.split("-", 1)[1] if "-" in title else title


def claim(page, limit=None):
    text = re.sub(r"\s+", " ", section(page.body, "论断") or section(page.body, "核心论断")).strip()
    return text[:limit] if limit else text


# ───────── scan ─────────

def digests_by_source(root):
    """已有整理稿覆盖了哪些素材：写了路径的按路径记，source 只写文件名的旧写法按文件名记。"""
    covered_paths, covered_names, names = set(), set(), {}
    digest_root = digest_dir(root)
    for path in sorted(digest_root.rglob("*.md")) if digest_root.is_dir() else []:
        fields = parse_frontmatter(read(path)).fields
        known = {ref(fields[key]).replace("\\", "/") for key in ("raw_path", "source") if fields.get(key)}
        with_path = {name for name in known if "/" in name}
        covered_paths |= with_path
        if not with_path:
            covered_names |= known
        names.setdefault(path.name, []).append(rel(root, path))
    return covered_paths, covered_names, names


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
NOT_MATERIAL = {"thumbs.db", "desktop.ini", "license"}  # 系统文件和许可证，不是素材
SKIP_LIST = "跳过的素材.txt"
# 同一份素材留了几种格式时做哪一种：能直接读的文字在前，没列出的格式排在最后
FORMAT_ORDER = [".md", ".txt", ".srt", ".vtt", ".pdf"]


def material_name(path):
    """素材的名字，去掉扩展名和字幕的语言后缀（`甲.ai-zh.srt` 是 `甲`）。同一文件夹里名字相同的，是同一份素材的几种格式。"""
    stem = path.stem
    if path.suffix.lower() in {".srt", ".vtt"}:
        stem = re.sub(r"\.(ai-)?[a-z]{2}(-[a-z]+)?$", "", stem, flags=re.I)
    return stem.casefold()


def loose_name(path):
    """再去掉末尾的日期和“(1)”。只有这样才对得上的，可能是同一份，也可能是一个系列里的两篇，要人看。"""
    return re.sub(r"(_\d{4}-\d{2}-\d{2}|\s*[(（]\d+[)）])+$", "", material_name(path))


def skip_rules(root):
    """`跳过的素材.txt` 里的各行，文件和原稿文件夹并列（总库是 论断库/，单组图的库是 raw/）。

    一行一份，写相对原稿文件夹的路径，`*` 代表任意字符；`#` 开头的行是说明。没有这个文件时是空列表。
    """
    folder = sources_dir(root)
    path = (folder.parent if folder.name == "sources" else folder) / SKIP_LIST
    lines = read(path).splitlines() if path.is_file() else []
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def sort_materials(root, paths, covered_paths, covered_names):
    """把素材分成三堆，返回 (待做的路径, 跳过的 [{source, reason}], 拿不准的 [{source, like}])。已有整理稿的哪堆都不进。

    - 跳过：同一文件夹里同名的另一种格式已有整理稿，或这一轮就要做；或写在 `跳过的素材.txt` 里。
    - 拿不准：名字去掉日期和“(1)”才和同文件夹已有整理稿的素材相同，或和别的文件夹里的同名。列给用户看，不派。
    """
    base = root / "raw" / "sources" if (root / "raw" / "sources").is_dir() else sources_dir(root)
    rules = skip_rules(root)
    same, loose, elsewhere = {}, {}, {}
    for source in sorted(covered_paths):
        path = Path(source)
        same.setdefault((path.parent.as_posix(), material_name(path)), source)
        loose.setdefault((path.parent.as_posix(), loose_name(path)), source)
        elsewhere.setdefault(material_name(path), source)

    todo, skipped, unsure, chosen = [], [], [], {}
    rank = {suffix: n for n, suffix in enumerate(FORMAT_ORDER)}
    for path in sorted(paths, key=lambda p: rank.get(p.suffix.lower(), len(rank))):
        source, folder = rel(root, path), Path(rel(root, path)).parent.as_posix()
        if source in covered_paths or path.name in covered_names or path.stem in covered_names:
            continue
        inside = path.relative_to(base).as_posix() if path.is_relative_to(base) else source
        twin = same.get((folder, material_name(path))) or chosen.get((folder, material_name(path)))
        like = loose.get((folder, loose_name(path))) or elsewhere.get(material_name(path))
        if any(inside == rule or fnmatch.fnmatchcase(inside, rule) for rule in rules):
            skipped.append({"source": source, "reason": f"写在 {SKIP_LIST} 里"})
        elif twin:
            skipped.append({"source": source, "reason": f"和 {twin} 是同一份"})
        elif like:
            unsure.append({"source": source, "like": like})
        else:
            chosen[(folder, material_name(path))] = source
            todo.append(path)
    return sorted(todo), skipped, unsure


def raw_materials(root, only=None):
    sources = sources_dir(root)
    found = []
    for path in sorted(sources.rglob("*")) if sources.is_dir() else []:
        if not path.is_file() or (root / "raw" / "digest") in path.parents:
            continue
        # 小红书等图文素材的配图属于同名 Markdown，不单独 digest
        if path.suffix.lower() in IMAGE_SUFFIXES:
            continue
        if path.name.startswith(".") or path.name.lower() in NOT_MATERIAL or path.name == SKIP_LIST:
            continue
        found.append(path)
    if only:
        wanted = {Path(p).as_posix().lstrip("./") for p in only}
        found = [p for p in found if rel(root, p) in wanted]
    return found


IMAGE_BYTES = 3000  # 图文素材的一张配图按这么多字节计入原文体量


def source_weight(path):
    """一份素材的原文体量：文件字节，加上同名目录里配图的折算。非文本素材按文件字节。"""
    size = path.stat().st_size
    images = path.with_suffix("")
    if images.is_dir():
        size += IMAGE_BYTES * sum(1 for p in images.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)
    return size


def source_text(root, source, out=OUT):
    """把一份素材转成 md 文本，Agent 读它对照原文，不自己找转换工具。返回 (仓库相对路径或 None, 问题或 None)。

    md 素材就用原文件；txt、srt、vtt 复制一份成 md；PDF 用 pdftotext 转出正文，每页前标一行 `<!-- 第 N 页 -->`，
    标题不猜。转出的文件在 {out}/text/ 下按素材的仓库相对路径放，文件名是原名加 .md（1998.pdf → 1998.pdf.md）。
    已转过、且比素材新的不重转。其余格式（音视频、网页等）返回 (None, None)，照旧由 Agent 处理。
    """
    path = root / source
    suffix = path.suffix.lower()
    if suffix == ".md":
        return source, None
    if suffix not in TEXT_SUFFIXES and suffix != ".pdf":
        return None, None
    target = root / out / "text" / (Path(source).as_posix() + ".md")
    if target.is_file() and target.stat().st_mtime >= path.stat().st_mtime:
        return rel(root, target), None
    if suffix == ".pdf":
        exe = shutil.which("pdftotext")
        if not exe:
            return None, f"{source}: 本机没有 pdftotext，没转成文本，Agent 要自己读 PDF"
        done = subprocess.run([exe, "-enc", "UTF-8", str(path), "-"], capture_output=True)
        if done.returncode:
            return None, f"{source}: pdftotext 失败：{done.stderr.decode('utf-8', 'replace').strip()[:200]}"
        pages = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\f")
        body = "\n\n".join(f"<!-- 第 {n} 页 -->\n\n{p.strip()}" for n, p in enumerate(pages, 1) if p.strip())
    else:
        body = path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"<!-- 由 {source} 转出，只用来对照原文 -->\n\n{body}\n", encoding="utf-8", newline="\n")
    return rel(root, target), None


def texts(root, out, sources):
    """返回 {texts: [{source, text, problem}]}。"""
    found = []
    for source in sources:
        source = Path(source).as_posix().lstrip("./")
        if not (root / source).is_file():
            found.append({"source": source, "text": None, "problem": f"{source}: 文件不存在"})
            continue
        text, problem = source_text(root, source, out)
        found.append({"source": source, "text": text, "problem": problem})
    return {"texts": found}


def task_name(n, total, suffix=".json"):
    """第 n 张任务单的文件名：group-NN 加扩展名，编号至少两位，份数上百时位数跟着加。pipeline.js 的 taskPad 同此。"""
    return f"group-{n:0{max(2, len(str(total)))}d}{suffix}"


def digest_name(source):
    """新写的整理稿和原始素材同名，扩展名换成 .md，编号前缀原样保留，`；` 换成 `，`。见 contract「命名」。"""
    return Path(source).stem.replace("；", "，") + ".md"


def contract_section(root, heading):
    """契约里一节的原文，按行给；库里没有契约或没有这一节时是空列表。"""
    path = root / CONTRACT
    return section(read(path), heading).strip().splitlines() if path.is_file() else []


def scan(root, out, only=None):
    """返回 {to_digest: [{task, source, text, target, bytes}], groups: N, tasks: [...], errors: [...], text_problems: [...],
    skipped: N, skipped_list: 路径, unsure: [{source, like}]}。

    不点名时先按 sort_materials 去掉重复的：skipped 是跳过的份数，逐份的原因写在 skipped_list；
    unsure 是可能和 like 重复、拿不准的，不写任务单，交用户定。only 点名的素材只要还没有整理稿就做，不查重复。
    待 digest 的素材一份一张任务单 digest/group-NN.json，items 只有这一份；groups 是任务单张数：
    {items: [{source, text, target, bytes, from_source}], template, skill, check,
     known_authors, known_series, fields_contract}
    - text 是转好的 md 文本（见 source_text），转不了时为 null，原因列进 text_problems。
    - bytes 是原文体量（配图按张折算），只作参考。
    - from_source 是按原稿推出的 {series, published}，推不出的不放；推法见 digest_meta.infer，check 拿它们核对。
    - check 是检查命令，只查这张任务单的 target、打印几行；开工前跑一次看 target 在不在、写完没有，写完后再跑。
    - known_authors 是库里已有的 {作者: 份数}，known_series 是 {系列: 作者}，都只算 scan 这一刻已有的整理稿。
    - fields_contract 是契约「整理稿的字段与位置」一节的原文，一行一项。
    """
    covered_paths, covered_names, names = digests_by_source(root)
    todo, errors, text_problems = [], [], []
    targets = set(names)
    materials = raw_materials(root, only)
    if only:
        fresh = [p for p in materials if rel(root, p) not in covered_paths
                 and p.name not in covered_names and p.stem not in covered_names]
        skipped, unsure = [], []
    else:
        fresh, skipped, unsure = sort_materials(root, materials, covered_paths, covered_names)
    for path in fresh:
        source = rel(root, path)
        target = digest_name(path.name)
        if target in targets:  # 同名不同扩展名的两份素材
            target = f"{path.stem}-{path.suffix.lstrip('.')}.md"
        if target in targets:
            errors.append(f"{source}: 目标整理稿名 {target} 已被占用，需要人定名")
            continue
        targets.add(target)
        text, problem = source_text(root, source, out)
        if problem:
            text_problems.append(problem)
        todo.append({"source": source, "text": text, "target": f"{rel(root, digest_dir(root))}/_inbox/{target}",
                     "bytes": source_weight(path)})
    if only:
        missing = {Path(p).as_posix() for p in only} - {t["source"] for t in todo}
        errors += [f"{p}: 不是待 digest 的素材（不存在或已有整理稿）" for p in sorted(missing)
                   if not (root / p).is_file()]

    folder = root / out / "digest"
    clean_dir(folder, "*.json")
    skipped_list = root / out / "skipped.json"
    write_json(skipped_list, skipped)
    known = digest_meta.known_values(root)
    fields_contract = contract_section(root, DIGEST_FIELDS_SECTION)
    tasks = []
    for n, item in enumerate(todo, 1):
        task = folder / task_name(n, len(todo))
        # 音视频这类原稿没有文字开头，只看文件名
        readable = Path(item["source"]).suffix.lower() in TEXT_SUFFIXES | {".pdf"}
        guess = digest_meta.infer(root, {"raw_path": item["source"]}, head=readable)
        write_json(task, {"items": [{**item, "from_source": guess}], "template": DIGEST_TEMPLATE, "skill": DIGEST_SKILL,
                          "check": f'python -X utf8 .claude/scripts/digest_meta.py check --task "{rel(root, task)}"',
                          "known_authors": known["authors"], "known_series": known["series"],
                          "fields_contract": fields_contract})
        tasks.append(rel(root, task))
        item["task"] = tasks[-1]

    return {"to_digest": todo, "groups": len(tasks), "tasks": tasks, "errors": errors, "text_problems": text_problems,
            "skipped": len(skipped), "skipped_list": rel(root, skipped_list), "unsure": unsure}


# ───────── groups ─────────

def assertion_index(vault):
    """全库论断的 (路径, 标题, 来源集合, 「论断」一节的摘要, 字符二元组)，写任务单时只算一遍。"""
    index = []
    for rel_path, page in vault.of_type("assertion").items():
        title = str(page.fields.get("title") or page_name(rel_path))
        grams = bigrams(strip_prefix(title) + claim(page))
        if grams:
            index.append((rel_path, title, {ref(s) for s in as_list(page.fields.get("sources"))}, claim(page, 120), grams))
    return index


def relevant_assertions(index, texts, exclude_sources):
    """按和这份整理稿正文的字面重合度挑已有论断，给 Agent 判断“已被覆盖”用。"""
    pool = bigrams("".join(texts))
    scored = []
    for rel_path, title, sources, summary, grams in index:
        if sources & exclude_sources:
            continue  # 这份整理稿自己的半成品不算“已有”
        score = len(grams & pool) / len(grams)
        if score >= 0.3:
            scored.append((score, rel_path, title, summary))
    scored.sort(key=lambda x: -x[0])
    return scored[:PACK_TOP]


def existing_blocks(vault, found):
    """读取包的文本块：前 PACK_DEEP 条给卡面（L2），其余给「论断」「问题」两节（L1）。"""
    blocks = []
    for i, (score, path, _, _) in enumerate(found):
        page, name = vault.pages[path], page_name(path)
        if i < PACK_DEEP:
            blocks.append(f"### [[{name}]]\n\n页面：{shown(vault.wiki, path)}｜重合度 {score:.2f}\n\n{layer(page, 2)}\n")
        else:
            body = layer(page, 1).replace("\n", "｜")
            blocks.append(f"- [[{name}]]（{shown(vault.wiki, path)}，重合度 {score:.2f}）{body}")
    return blocks


def existing(root, out, digests):
    """单独跑 /ingest 时的已有论断读取包。返回 {digests, count, deep, pack: [...], note}。"""
    vault = lint.Vault(root / "wiki")
    paths = [root / a for a in digests]
    missing = [a for a, p in zip(digests, paths) if not p.is_file()]
    if missing:
        raise ValueError(f"找不到整理稿：{'、'.join(missing)}")
    found = relevant_assertions(assertion_index(vault), [read(p) for p in paths], {p.name for p in paths})
    folder = root / out / "ingest"
    clean_dir(folder, "existing-solo-*.md")
    blocks = existing_blocks(vault, found)
    packs = write_shards(folder, "existing-solo", "# 可能相关的已有论断，按重合度排序", blocks) if blocks else []
    return {"digests": [rel(root, p) for p in paths], "count": len(found), "deep": min(len(found), PACK_DEEP),
            "pack": [rel(root, p) for p in packs], "note": EXISTING_NOTE}


def ingest_task(item, packs):
    """一份整理稿的 ingest 任务单，Markdown。括号里的英文名是各项的固定叫法，ingest SKILL 和工作流的提示按它指。"""
    digest = item["digest"]
    state = item["status"] + ("，缺：" + "；".join(item["missing"]) if item["missing"] else "")
    raw = f"`{item['raw_path']}`" if item["raw_path"] else "整理稿没写 raw_path"
    text = (f"`{item['text']}`，对照原文读这一份" if item["text"]
            else "没有转好的文本，对照原文读 raw_path 指的原件")
    lines = [
        f"# ingest 任务单：{Path(digest).name}",
        "",
        f"- 整理稿（digest）：`{digest}`",
        f"- 状态（status）：{state}",
        f"- 原始素材（raw_path）：{raw}",
        f"- 原文的 md 文本（text）：{text}",
        f"- 论断页模板（template）：`{ASSERTION_TEMPLATE}`",
        f"- 流程（skill）：`{INGEST_SKILL}`",
        "",
        "## 命令",
        "",
        "开始前查这份整理稿已有的论断页：",
        "",
        "```bash",
        f'python -X utf8 .claude/scripts/ingest_status.py "{digest}"',
        "```",
        "",
        "收尾检查，只打印要处理的几行：",
        "",
        "```bash",
        f'python -X utf8 .claude/scripts/ingest_check.py "{digest}"',
        "```",
        "",
        "## 可能相关的已有论断（existing_pack）",
        "",
    ]
    if packs:
        lines += [EXISTING_NOTE + "。每一片都读：", ""] + [f"- `{p}`" for p in packs]
    else:
        lines.append("没有：库里没有和这份整理稿字面重合的已有论断，不用读读取包。")
    return "\n".join(lines) + "\n"


def groups(root, out):
    """返回 {groups: N, digests: N, wrap_only: [...], skipped_processed: N, errors: [...], plan, tasks: [...]}。

    要做的整理稿一份一张任务单 ingest/group-NN.md，直接读的 Markdown（见 ingest_task）：这一份整理稿的路径、状态和缺项、
    原始素材、原文的 md 文本、模板、开始前和收尾各跑一次的命令、已有论断读取包的各片路径。groups 是任务单张数。
    plan.json 汇总本轮全部整理稿：{groups: [任务单路径], digests: [整理稿路径], wrap_only: [...]}，给收尾和查重用。
    原文的 md 文本和 digest 读的是同一份，见 source_text；转不了时任务单里写明没有。
    """
    digest_root = digest_dir(root)
    paths = [rel(root, p) for p in sorted(digest_root.rglob("*.md"))] if digest_root.is_dir() else []
    results = ingest_status.statuses(root, paths)
    vault = lint.Vault(root / "wiki")
    index = assertion_index(vault)
    todo, wrap_only, errors, processed = [], [], [], 0
    for r in results:
        if "error" in r:
            errors.append(f"{r['digest']}: {r['error']}")
        elif r["status"] == "processed":
            processed += 1
        elif r["status"] == "incomplete" and r["missing"] == ["日志"]:
            wrap_only.append(r["digest"])  # 已经做完，只差收尾写日志
        else:
            fields = parse_frontmatter(read(root / r["digest"])).fields
            raw_path = ref(fields.get("raw_path", "")).replace("\\", "/")
            text = source_text(root, raw_path, out)[0] if raw_path and (root / raw_path).is_file() else None
            todo.append({"digest": r["digest"], "status": r["status"], "missing": r["missing"],
                         "raw_path": raw_path, "text": text})

    folder = root / out / "ingest"
    clean_dir(folder, "group-*")
    clean_dir(folder, "existing-*.md")
    tasks = []
    for n, item in enumerate(todo, 1):
        task = folder / task_name(n, len(todo), ".md")
        found = relevant_assertions(index, [read(root / item["digest"])], {Path(item["digest"]).name})
        blocks = existing_blocks(vault, found)
        packs = write_shards(folder, f"existing-{task.stem[len('group-'):]}",
                             f"# 第 {n} 份：可能相关的已有论断，按重合度排序", blocks) if blocks else []
        task.parent.mkdir(parents=True, exist_ok=True)
        task.write_text(ingest_task(item, [rel(root, p) for p in packs]), encoding="utf-8", newline="\n")
        tasks.append(rel(root, task))
    plan = folder / "plan.json"
    write_json(plan, {"groups": tasks, "digests": [i["digest"] for i in todo], "wrap_only": wrap_only})
    return {"groups": len(tasks), "digests": len(todo), "wrap_only": wrap_only, "skipped_processed": processed,
            "errors": errors, "plan": rel(root, plan), "tasks": tasks}


# ───────── pack-members ─────────

PLACEMENT = "placement.csv"


def placement_rows(path):
    """提案目录里 placement.csv 的去向行 → [(论断名, 候选, 角色)]。格式见 overview SKILL「提案」的交付要求。

    角色只取括号前的部分（“成员（桥 C）”→“成员”）。文件缺失或格式不对时抛 ValueError，写明哪一行。
    """
    rows, problems = read_csv_table(path, PLACEMENT_COLUMNS)
    if problems:
        raise ValueError(f"{Path(path).name}: " + "；".join(problems))
    return [(page_name(ref(r["断言"]).strip("`")), r["候选"], re.split(r"[（(]", r["角色"], maxsplit=1)[0].strip())
            for r in rows if r["断言"]]


def same_candidate(cell, wanted):
    """候选名比较：全等；代号相同（“B 武装斗争” 和 “B”）；或一边是代号加全名、另一边是全名。"""
    cell, wanted = cell.strip(), wanted.strip()
    if not cell or not wanted:
        return False
    if cell == wanted:
        return True
    head = lambda s: s.split()[0]
    if head(cell) == head(wanted) and (len(head(wanted)) <= 3 or len(head(cell)) <= 3):
        return True
    return len(min(cell, wanted, key=len)) > 3 and (cell.endswith(" " + wanted) or wanted.endswith(" " + cell))


def digest_paths(root):
    digest_root = digest_dir(root)
    found = {}
    for p in digest_root.rglob("*.md") if digest_root.is_dir() else []:
        found.setdefault(p.name, []).append(rel(root, p))
    return found


def load_maps(root, out, source, stream=None):
    """地图清单：source 是 "-" 时从标准输入读 JSON，并存成 build/maps.json；否则当文件路径读。

    从标准输入收，是因为会话的工作目录不是这个库时，Write 工具写不进库的 .claude/，脚本自己写得进。
    """
    if str(source) != "-":
        path = Path(source)
        return json.loads(read(path if path.is_absolute() else root / path))
    raw = (stream or sys.stdin.buffer).read()
    maps = json.loads(raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw)
    write_json(root / out / "build" / "maps.json", maps)
    return maps


def pack_members(root, out, proposal_dir, maps):
    """maps: [{name, candidate, mode}]。返回 {tasks: [...], unresolved: [...]}。

    任务单 build/map-NN.json：{name, candidate, mode, members: N, member_pack: [...], unresolved: [...]}。
    """
    proposal = root / proposal_dir
    rows = placement_rows(proposal / PLACEMENT)
    vault = lint.Vault(root / "wiki")
    digests = digest_paths(root)
    folder = root / out / "build"
    clean_dir(folder, "map-*.json")
    clean_dir(folder, "members-*.md")
    tasks, all_unresolved = [], []
    for n, m in enumerate(maps, 1):
        members = [(name, role) for name, cand, role in rows if same_candidate(cand, m["candidate"])]
        blocks, unresolved = [], []
        for name, role in members:
            path = vault.by_name.get(name)
            if not path:
                unresolved.append(name)
                continue
            page = vault.pages[path]
            srcs = [ref(s) for s in as_list(page.fields.get("sources"))]
            located = ["、".join(digests.get(s, [f"{s}（找不到）"])) for s in srcs]
            blocks.append(f"## [[{name}]]\n\n页面：{shown(vault.wiki, path)}｜角色：{role or '—'}｜来源整理稿：{'；'.join(located)}\n\n"
                          f"{layer(page, 2)}\n")
        num = task_name(n, len(maps))[len("group-"):-len(".json")]
        packs = write_shards(folder, f"members-{num}", f"# 「{m['name']}」成员读取包：卡面和来源整理稿", blocks)
        task = folder / f"map-{num}.json"
        write_json(task, {**m, "members": len(members), "member_pack": [rel(root, p) for p in packs],
                          "unresolved": unresolved,
                          "pack_note": "读取包只有卡面（L2）；组织逻辑链、写关系叙事要用的依据和整理稿语境照常打开原页（L3、L4）"})
        tasks.append({"task": rel(root, task), "name": m["name"], "members": len(members)})
        all_unresolved += [f"{m['name']}: {u}" for u in unresolved]
    # 带 domains 重跑建图时 maps.json 只有几张图；maps-all.json 按名字累积，落位前核对用它
    merged = folder / "maps-all.json"
    known = {x["name"]: x for x in json.loads(read(merged))} if merged.is_file() else {}
    for m in maps:
        known[m["name"]] = {"name": m["name"], "candidate": m["candidate"], "dir": proposal_dir}
    write_json(merged, list(known.values()))
    return {"tasks": tasks, "unresolved": all_unresolved}


# ───────── dedup ─────────

def dedup(root, out, threshold=0.45, limit=200):
    """返回 {pairs: [{a, b, score}], new: N}。a 是本轮新论断，b 是全库任一论断（含本轮其他新论断）。"""
    plan = json.loads(read(root / out / "ingest" / "plan.json"))
    digests = plan["digests"] + plan["wrap_only"]
    names = {Path(a).name for a in digests}
    vault = lint.Vault(root / "wiki")
    assertions = vault.of_type("assertion")
    grams = {p: bigrams(strip_prefix(str(pg.fields.get("title") or page_name(p))) + claim(pg))
             for p, pg in assertions.items()}
    new = [p for p, pg in assertions.items() if {ref(s) for s in as_list(pg.fields.get("sources"))} & names]
    seen, pairs = set(), []
    for a in new:
        for b, gb in grams.items():
            if a == b or (b, a) in seen or not grams[a] or not gb:
                continue
            score = len(grams[a] & gb) / len(grams[a] | gb)
            if score >= threshold:
                seen.add((a, b))
                pairs.append({"a": shown(vault.wiki, a), "b": shown(vault.wiki, b), "score": round(score, 3)})
    pairs.sort(key=lambda x: -x["score"])
    return {"pairs": pairs[:limit], "truncated": max(0, len(pairs) - limit), "new": len(new)}


# ───────── status ─────────

def status_report(root, out, everything=False):
    """返回 {checked: N, counts: {status: N}, not_processed: [{digest, status 或 error, missing}]}。"""
    if everything:
        digest_root = digest_dir(root)
        paths = [rel(root, p) for p in sorted(digest_root.rglob("*.md"))] if digest_root.is_dir() else []
    else:
        plan = json.loads(read(root / out / "ingest" / "plan.json"))
        paths = plan["digests"] + plan["wrap_only"]
    counts, bad = {}, []
    for r in ingest_status.statuses(root, paths):
        key = r.get("status", "error")
        counts[key] = counts.get(key, 0) + 1
        if key != "processed":
            bad.append({k: r[k] for k in ("digest", "status", "missing", "error") if k in r})
    return {"checked": len(paths), "counts": counts, "not_processed": bad}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT)
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--sources", nargs="*")
    s.add_argument("--out", default=OUT)
    g = sub.add_parser("groups")
    g.add_argument("--out", default=OUT)
    x = sub.add_parser("text")
    x.add_argument("sources", nargs="+")
    x.add_argument("--out", default=OUT)
    e = sub.add_parser("existing")
    e.add_argument("digests", nargs="+")
    e.add_argument("--out", default=OUT)
    m = sub.add_parser("pack-members")
    m.add_argument("--dir", required=True)
    m.add_argument("--maps", required=True, help="地图清单 JSON 的路径；写 - 从标准输入读")
    m.add_argument("--out", default=OUT)
    d = sub.add_parser("dedup")
    d.add_argument("--out", default=OUT)
    d.add_argument("--threshold", type=float, default=0.45)
    t = sub.add_parser("status")
    t.add_argument("--all", action="store_true")
    t.add_argument("--out", default=OUT)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.cmd == "scan":
            result = scan(root, args.out, args.sources)
        elif args.cmd == "groups":
            result = groups(root, args.out)
        elif args.cmd == "text":
            result = texts(root, args.out, [a.replace("\\", "/") for a in args.sources])
        elif args.cmd == "existing":
            result = existing(root, args.out, [a.replace("\\", "/") for a in args.digests])
        elif args.cmd == "pack-members":
            maps = load_maps(root, args.out, args.maps)
            result = pack_members(root, args.out, args.dir.replace("\\", "/"), maps)
        elif args.cmd == "dedup":
            result = dedup(root, args.out, args.threshold)
        else:
            result = status_report(root, args.out, args.all)
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
