"""wiki 脚本共用的解析函数，只用标准库。页面格式见 .claude/contract.md。"""

import codecs
import csv
import io
import re
from collections import namedtuple
from pathlib import Path

Parsed = namedtuple("Parsed", "fields body errors unquoted")

CONTENT_DIRS = ("assertions", "concepts", "overviews")
SHARED = "论断库"                      # 总库里放原稿、整理稿、论断的文件夹
GROUPS = ("主干库", "增量库")         # 总库里放文件夹库的两个文件夹
RESERVED = {"index.md", "log.md"}
LINK_RE = re.compile(r"(!?)\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
FOOTNOTE_DEF_LINE_RE = re.compile(r"^\[\^[^\]\s]+\]:")
_KEY_RE = re.compile(r"^([A-Za-z_][\w-]*):(?:\s+(.*))?$")


def _is_quoted(value):
    return len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"


def _strip_comment(value):
    """去掉引号值后面的行内注释。"""
    match = re.match(r"""^("(?:[^"\\]|\\.)*"|'[^']*')\s+#.*$""", value)
    return match.group(1) if match else value


def _needs_quote(raw):
    return not _is_quoted(raw) and ("[[" in raw or "/" in raw)


def _scalar(raw, errors, key):
    if _is_quoted(raw):
        return raw[1:-1]
    if raw[:1] in "\"'":
        errors.append(f"{key}: 引号没有闭合")
        return raw
    if ": " in raw:
        errors.append(f"{key}: 值里有冒号，需要加引号")
    if raw in ("true", "false"):
        return raw == "true"
    return raw


def _inline_list(raw):
    return [item.strip() for item in re.findall(r'"[^"]*"|\'[^\']*\'|[^,]+', raw[1:-1]) if item.strip()]


def parse_frontmatter(text):
    """解析 frontmatter。语法不符合约定时写入 errors，不静默放过。"""
    text = text.lstrip("﻿")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return Parsed({}, text, [], [])
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), None)
    if end is None:
        return Parsed({}, text, ["frontmatter 没有结束标记"], [])

    fields, errors, unquoted = {}, [], []
    current = None
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- "):
            if current is None:
                errors.append(f"列表项没有所属字段: {stripped}")
                continue
            raw = _strip_comment(stripped[2:].strip())
            if _needs_quote(raw):
                unquoted.append(f"{current}: {raw}")
            fields[current].append(_scalar(raw, errors, current))
            continue
        match = None if line[:1].isspace() else _KEY_RE.match(line)
        if not match:
            errors.append(f"无法解析: {stripped}")
            current = None
            continue
        key, raw = match.group(1), _strip_comment((match.group(2) or "").strip())
        current = None
        if not raw:
            fields[key] = []
            current = key
        elif raw.startswith("[") and not raw.startswith("[["):
            if not raw.endswith("]"):
                errors.append(f"{key}: 内联数组没有闭合")
                continue
            items = _inline_list(raw)
            unquoted += [f"{key}: {item}" for item in items if _needs_quote(item)]
            fields[key] = [_scalar(item, errors, key) for item in items]
        else:
            if _needs_quote(raw):
                unquoted.append(f"{key}: {raw}")
            fields[key] = _scalar(raw, errors, key)
    return Parsed(fields, "\n".join(lines[end + 1:]), errors, unquoted)


def ref(value):
    """把 "[[名字|别名]]" 这样的引用还原成页面名或文件名。

    只有包在 [[ ]] 里的值才去掉 | 后的别名和 # 后的锚点；普通路径原样返回，文件名里可以有 # 和 |，也可以以 [ 开头。
    """
    text = str(value).strip().strip("\"'").strip()
    if text.startswith("[[") and text.endswith("]]"):
        return text[2:-2].split("|")[0].split("#")[0].strip()
    return text


def as_list(value):
    if isinstance(value, list):
        return value
    return [value] if value not in (None, "") else []


def page_name(target):
    """双链目标的页面名：去掉路径和 .md。"""
    name = target.strip().replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-3] if name.endswith(".md") else name


def wikilinks(text):
    """返回 [(页面名, 原始目标, 是否嵌入)]。"""
    return [(page_name(m.group(2)), m.group(2).strip(), m.group(1) == "!") for m in LINK_RE.finditer(text)]


def split_footnote_tail(text):
    """把页尾集中放的脚注定义分出来，返回 (前面的正文, 页尾脚注定义)。

    页尾脚注定义是全文最后一段只由脚注定义行（`[^名]: …`）、它们缩进的续行和空行组成的部分，
    见 .claude/contract.md「Overview」。没有时页尾部分为空串。
    """
    lines = text.split("\n")
    start = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i]
        if FOOTNOTE_DEF_LINE_RE.match(line):
            start = i
        elif line.strip() and line[:1] not in " \t":
            break
    return "\n".join(lines[:start]), "\n".join(lines[start:])


def section(body, heading):
    """「## 节名」到下一个 ## 之间的正文。最后一节不含页尾的脚注定义。"""
    match = re.search(rf"^## {re.escape(heading)}\s*$", body, re.MULTILINE)
    if not match:
        return ""
    rest = body[match.end():]
    following = re.search(r"^## ", rest, re.MULTILINE)
    return rest[: following.start()] if following else split_footnote_tail(rest)[0]


def read(path):
    return Path(path).read_text(encoding="utf-8-sig")


# ───────── 论断的三种节次和读取层 ─────────
# 定义见 .claude/contract.md「论断」「读取层」。新旧结构并存，脚本按页面实际有的节判断。

CARD_FACE = ("问题", "论断", "条件", "对手", "反证")          # 卡片的卡面，按读取顺序
CARD_BACK = ("依据", "另见")                                  # 卡片的卡背；关联断言由 Overview 回填，修正记录改过判断才有
CLASSIC_FACE = ("论断", "对手", "条件", "反证", "来源说明")     # 六节结构去掉依据
LEGACY_FACE = ("核心论断", "适用边界")                         # 更早的三节结构


def has_section(body, heading):
    return bool(re.search(rf"^## {re.escape(heading)}\s*$", body, re.MULTILINE))


def assertion_layout(body):
    """"card"（卡片）、"classic"（六节）或 "legacy"（核心论断三节）。"""
    if has_section(body, "核心论断"):
        return "legacy"
    if has_section(body, "问题"):
        return "card"
    return "classic"


def compact(text):
    """去掉空白，按“字”计数和比对用。"""
    return re.sub(r"\s+", "", text)


def face_sections(body):
    """卡面各节的 [(节名, 正文)]，按读取顺序；旧结构给出对应的节，依据不算卡面。"""
    names = {"card": CARD_FACE, "classic": CLASSIC_FACE, "legacy": LEGACY_FACE}[assertion_layout(body)]
    return [(name, section(body, name).strip()) for name in names]


def layer(page, level, title=""):
    """按读取层取论断内容。L0 标题；L1 「问题」加「论断」；L2 卡面；L3 全文。旧结构没有的节就不出现。"""
    if level == 0:
        return title
    if level >= 3:
        return page.body.strip()
    face = face_sections(page.body)
    if level == 1:
        face = [(n, t) for n, t in face if n in ("问题", "论断", "核心论断")]
    return "\n".join("**{}**：{}".format(name, re.sub(r"\s+", " ", text)) for name, text in face if text)


# 库有两种摆法，见 .claude/contract.md「目录与归属」。
# 单组图的库：整理稿在 raw/digest/，论断和图在 wiki/ 下。
# 总库：原稿、整理稿、论断在 论断库/，每组图一个文件夹库，在 主干库/ 或 增量库/ 下；总目录和日志在库根目录，没有 wiki/。
# 页面的相对路径（下面叫 rel）从“页面根”算起：单组图的库是 wiki/，总库是库根目录。

def pages_root(wiki):
    """页面根。给 wiki/ 或页面根都行。"""
    wiki = Path(wiki)
    return wiki.parent if (wiki.parent / SHARED).is_dir() and not (wiki / SHARED).is_dir() else wiki


def is_pool(wiki):
    """是不是总库。"""
    return (pages_root(wiki) / SHARED).is_dir()


def vault_root(wiki):
    """库根目录。给 wiki/ 或页面根都行。"""
    return pages_root(wiki) if is_pool(wiki) else Path(wiki).parent


def log_path(wiki):
    """操作日志：总库在库根目录，单组图的库在 wiki/。"""
    return vault_root(wiki) / ("log.md" if is_pool(wiki) else "wiki/log.md")


def shown(wiki, rel):
    """页面从库根目录写起的路径。"""
    return rel if is_pool(wiki) else f"wiki/{rel}"


def assertions_dir(wiki):
    """论断的文件夹。"""
    base = pages_root(wiki)
    return base / SHARED / "assertions" if is_pool(wiki) else base / "assertions"


def digest_dir(root):
    """整理稿的文件夹。root 是库根目录。"""
    root = Path(root)
    return root / SHARED / "digest" if (root / SHARED).is_dir() else root / "raw" / "digest"


def sources_dir(root):
    """原稿的文件夹。单组图的库给 raw/，原稿可能不全在 raw/sources/ 里。root 是库根目录。"""
    root = Path(root)
    return root / SHARED / "sources" if (root / SHARED).is_dir() else root / "raw"


def libraries(wiki):
    """总库里的文件夹库，返回 [从页面根写起的路径]，如 主干库/毛选。单组图的库返回空。"""
    base = pages_root(wiki)
    return [f"{group}/{p.name}" for group in GROUPS if (base / group).is_dir()
            for p in sorted((base / group).iterdir()) if p.is_dir() and not p.name.startswith(".")]


def split_library(rel):
    """rel 拆成 (文件夹库, 库内路径)；不在文件夹库里的，库是空串。"""
    parts = rel.split("/")
    if parts[0] in GROUPS and len(parts) > 2:
        return ("/".join(parts[:2]), "/".join(parts[2:]))
    return ("", "/".join(parts[1:]) if parts[0] == SHARED else rel)


def in_dir(rel, folder):
    """页面在不在页面根或某个文件夹库的 folder/ 下。"""
    return split_library(rel)[1].startswith(f"{folder}/")


def is_assertion_path(rel):
    """页面在不在放论断的那个文件夹里。"""
    library, inner = split_library(rel)
    return not library and inner.startswith("assertions/")


def library_bases(wiki):
    """放页面的各处：["", "论断库/", "主干库/毛选/", …]，后面接 CONTENT_DIRS。"""
    return ["", f"{SHARED}/", *(f"{lib}/" for lib in libraries(wiki))] if is_pool(wiki) else [""]


def load_pages(wiki):
    """读取全部内容页，返回 {rel: Parsed}。"""
    wiki = pages_root(wiki)
    pages = {}
    for folder in [f"{base}{name}" for base in library_bases(wiki) for name in CONTENT_DIRS]:
        for path in sorted((wiki / folder).rglob("*.md")):
            if path.name not in RESERVED:
                pages[path.relative_to(wiki).as_posix()] = parse_frontmatter(read(path))
    return pages


def domain_of(overview_name):
    """Overview 名去掉版本后缀，就是领域目录名。"""
    return re.sub(r"-v\d+$", "", overview_name)


# ───────── CSV：成员表、去向清单 ─────────
# 格式见 .claude/contract.md「Overview」和 overview SKILL「提案」。

MEMBER_COLUMNS = ("断言", "链与角色", "来源", "归因依据")
PLACEMENT_COLUMNS = ("断言", "候选", "角色", "理由")
POINTER_FILE = "指针表.csv"
POINTER_COLUMNS = ("断言", "段", "把握", "图")      # 指针表，见 .claude/contract.md「指针表」
DIGEST_PREFIX = rf"(?:raw|{SHARED})/digest/"      # 整理稿的两种位置，见 digest_dir


def digest_paths(cell):
    """成员表 CSV 来源格里的整理稿路径，返回 (路径, 多出的文字)。

    来源格写整理稿完整路径，用 `；` 隔开（.claude/contract.md「Overview」）。每份路径从整理稿文件夹起，
    到下一份路径之前最后一个 .md 止，文件名里的空格、逗号和 `；` 都留在路径里。
    路径前后除了空白和 `；` 还有别的文字（顿号、`<br>`、半角分号、说明），按出现顺序放进第二项。
    """
    parts = re.split(rf"(?={DIGEST_PREFIX})", str(cell).replace("\\", "/"))
    paths, extra = [], []
    if parts[0].strip(" \t；"):
        extra.append(parts[0].strip())
    for part in parts[1:]:
        end = part.rfind(".md") + 3
        if end < 3:
            extra.append(part.strip())
            continue
        paths.append(part[:end])
        if part[end:].strip(" \t；"):
            extra.append(part[end:].strip())
    return paths, extra


def read_csv_table(path, columns):
    """读一份 CSV，返回 (行: [{列名: 值}], 问题: [文字])。

    首行必须正好是 columns；每行列数一致；单元格里不能换行；不能带 BOM（不少工具会把它读进第一列的列名）。
    空行跳过。有问题的行不进结果，问题里写明第几行。
    """
    path = Path(path)
    if not path.is_file():
        return [], [f"找不到 {path.name}"]
    raw = path.read_bytes()
    problems = []
    if raw.startswith(codecs.BOM_UTF8):
        problems.append("带 BOM，不少工具会把它读进第一列的列名，另存为不带 BOM 的 UTF-8")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], problems + ["不是 UTF-8 编码"]
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    rows = []
    try:
        header = [h.strip() for h in next(reader, [])]
        if header != list(columns):
            return [], problems + [f"列名应为 {','.join(columns)}，实际是 {','.join(header) or '（空）'}"]
        for cells in reader:
            line = reader.line_num
            if not any(c.strip() for c in cells):
                continue
            if len(cells) != len(columns):
                problems.append(f"第 {line} 行有 {len(cells)} 列，应为 {len(columns)} 列；"
                                "字段里有英文逗号或英文双引号时，整格加英文双引号，里面的双引号写两遍")
                continue
            if any("\n" in c or "\r" in c for c in cells):
                problems.append(f"第 {line} 行的单元格里有换行")
                continue
            rows.append(dict(zip(columns, (c.strip() for c in cells))))
    except csv.Error as error:
        problems.append(f"第 {reader.line_num} 行解析失败：{error}")
    return rows, problems


def write_csv_table(path, columns, rows):
    """写成通用的 CSV：UTF-8 不带 BOM，需要时加引号，换行符 \\n。"""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([str(row.get(c, "")).replace("\r", " ").replace("\n", " ") for c in columns])
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(buffer.getvalue().encode("utf-8"))


def owners_of(page):
    """论断归属的领域，按 belongs_to 的顺序，去掉版本后缀和重复。归属只看这个，不看论断放在哪个文件夹。"""
    return list(dict.fromkeys(domain_of(page_name(ref(v))) for v in as_list(page.fields.get("belongs_to"))))


def pointer_tables(wiki):
    """各文件夹库的指针表，一脉一张，见 .claude/contract.md「指针表」。"""
    paths = [pages_root(wiki) / lib / "assertions" / POINTER_FILE for lib in libraries(wiki)]
    return [p for p in paths if p.is_file()]


def members_csv(wiki, overview_rel):
    """Overview 的成员表 CSV：和页面同目录、同名，扩展名 .csv。overview_rel 从页面根写起。"""
    return pages_root(wiki) / Path(overview_rel).with_suffix(".csv")


def member_name(row):
    """成员表 CSV 一行里的论断页面名。容忍写成 [[名字]]。"""
    return page_name(ref(row.get("断言", "")))
