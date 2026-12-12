#!/usr/bin/env python3
"""规则文档的本地链接检查（只读）。

用途：文件改名或移动之后，规则和入口文档里仍指向旧路径、旧节名的地方能被查出来。

检查范围（只读，不修改任何文件）：
  - 根 `CLAUDE.md`、`AGENTS.md`、`README.md`、`changelog/**`
  - `.claude/skills/**`、`.claude/agents/**`、`.claude/contract.md`

检查对象：
  1. 上述范围内的 Markdown 链接 `[文本](目标)`（仅本地目标）；
  2. 入口文档与 `.claude/**` 中反引号写出的 `.claude/` 仓库路径；
  3. 规则指针 `路径`「节名」：文件存在，且节名是其中真实的标题。

有意排除：
  - 运行/生成层（`wiki/`、`raw/`、`exams/`、
    `.claude/traces/`、`.claude/staging/`、`.claude/experiments/`）：
    这些目录可能尚未创建，不属于文档断链；
  - 代码块、转义写法 `\\[...\\](...)`、外部 URL、纯锚点、含通配符或
    `{占位符}` 的目标。

用法:
    python check_active_doc_links.py [仓库根目录]

退出码：0 = 全部解析；1 = 存在断链（逐条打印 `文件 -> 目标`）。
"""

import argparse
import os
import re
import sys


ROOT_FILE_TARGETS = (
    "CLAUDE.md",
    "AGENTS.md",
    "README.md",
    "changelog",
    ".claude/skills",
    ".claude/agents",
    ".claude/contract.md",
)

# 反引号路径和规则指针在这些入口文件里检查，`.claude/` 下的文件也查
BACKTICK_ENTRY_FILES = (
    "CLAUDE.md",
    "AGENTS.md",
    "README.md",
)

# 运行层不参与检查
RUNTIME_PREFIXES = (
    "wiki/",
    "raw/",
    "exams/",
    ".claude/outputs/",
    ".claude/traces/",
    ".claude/staging/",
    ".claude/experiments/",
    # lint.py 运行时才写出、被 git 忽略的结果文件
    ".claude/scripts/lint_result.json",
)

# 反引号路径里值得校验的仓库路径前缀
BACKTICK_PREFIXES = (".claude/",)

URL_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
# 目标写成 <...> 时里面可以有空格（文件名带空格），否则到第一个空白或右括号为止
MD_LINK_RE = re.compile(r"(?<!\\)\[[^\]]*\]\(\s*(<[^>\n]+>|[^)\s]+?)\s*\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
# 行号后缀：`:23-37,84-113`、`:1-xxx`（占位行号）都还原成纯路径
LINE_SUFFIX_RE = re.compile(r":[0-9xX][0-9xX,\-]*$")
# 裸路径（不带反引号，例如代码块里单独一行的 .claude/... 路径）
BARE_PATH_RE = re.compile(r"(?<![\w./-])(\.claude/[^\s`)\]|,，。；]*)")
# 规则指针：`路径`「节名」，以及紧跟的 和「节名」
POINTER_RE = re.compile(r"`([^`\n]+?\.md)`((?:「[^」\n]+」(?:和|、)?)+)")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)


def check_pointers(root, rel_file, text):
    """校验 `路径`「节名」：文件要存在，节名要是其中真实的标题。"""
    findings = []
    base_dir = os.path.dirname(rel_file)
    for match in POINTER_RE.finditer(text):
        target = match.group(1)
        # 本文件旁边和根目录可能各有一份同名文件（如 CLAUDE.md），节名在哪一份里都算对
        paths = {os.path.normpath(os.path.join(root, base, target)) for base in (base_dir, "")}
        paths = [path for path in paths if os.path.isfile(path)]
        if not paths:
            findings.append(("pointer", target))
            continue
        headings = set()
        for path in paths:
            with open(path, "r", encoding="utf-8", errors="replace") as stream:
                headings |= set(HEADING_RE.findall(stream.read()))
        for name in re.findall(r"「([^」\n]+)」", match.group(2)):
            if name not in headings:
                findings.append(("pointer", f"{target}「{name}」"))
    return findings


def strip_fenced_blocks(text):
    """把 ``` / ~~~ 代码块内容清空，避免把示例代码当成真实链接。"""
    lines = []
    fence = None
    for line in text.splitlines():
        stripped = line.lstrip()
        if fence is None:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence = stripped[:3]
                lines.append("")
                continue
            lines.append(line)
            continue
        if stripped.startswith(fence):
            fence = None
        lines.append("")
    return "\n".join(lines)


def iter_files(root):
    """列出检查范围内的 Markdown 文件（仓库相对路径，POSIX 分隔）。"""
    for item in ROOT_FILE_TARGETS:
        full = os.path.join(root, item)
        if os.path.isfile(full):
            yield item
            continue
        for base, _dirs, files in os.walk(full):
            rel_base = os.path.relpath(base, root).replace(os.sep, "/")
            for name in sorted(files):
                if name.endswith(".md"):
                    yield (rel_base + "/" + name).replace(os.sep, "/")


def normalize_target(target):
    """归一化链接目标；返回 None 表示不检查（外部/锚点/占位符/通配符）。"""
    value = target.strip()
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1].strip()
    if not value or value.startswith(("#", "//")):
        return None
    if URL_RE.match(value):
        return None
    value = value.split("#", 1)[0].split("?", 1)[0].strip()
    if not value:
        return None
    if "..." in value:
        return None
    if any(ch in value for ch in "*?{}<>"):
        return None
    return value


def normalize_backtick_path(raw):
    """把 `path:23-37` 这类带行号的引用还原成纯路径。"""
    value = raw.strip()
    value = LINE_SUFFIX_RE.sub("", value)
    return normalize_target(value)


def is_runtime_target(target):
    return target.startswith(RUNTIME_PREFIXES)


def resolve(root, rel_file, target):
    """按文件所在目录解析，再退回仓库根；返回是否命中。"""
    if is_runtime_target(target):
        return True  # 运行层目录允许尚未创建
    base_dir = os.path.dirname(rel_file)
    for base in (base_dir, ""):
        candidate = os.path.normpath(os.path.join(base, target)).replace(os.sep, "/")
        if candidate.startswith(".."):
            continue
        if os.path.exists(os.path.join(root, candidate)):
            return True
    return False


def check_file(root, rel_file):
    """返回该文件的断链列表 [(kind, target)]。"""
    with open(
        os.path.join(root, rel_file), "r", encoding="utf-8", errors="replace"
    ) as stream:
        raw_text = stream.read()
    text = strip_fenced_blocks(raw_text)
    findings = []

    link_text = INLINE_CODE_RE.sub("` `", text)
    for match in MD_LINK_RE.finditer(link_text):
        target = normalize_target(match.group(1))
        if target is None:
            continue
        if not resolve(root, rel_file, target):
            findings.append(("mdlink", target))

    if rel_file in BACKTICK_ENTRY_FILES or rel_file.startswith(".claude/"):
        candidates = [match.group(1) for match in BACKTICK_RE.finditer(text)]
        if rel_file in BACKTICK_ENTRY_FILES:
            # 入口文档里的路径有时是裸路径（无反引号、可能在代码块里），
            # 用原文扫描，避免"看着像指针但没人校验"
            candidates += [match.group(1) for match in BARE_PATH_RE.finditer(raw_text)]
        for raw in candidates:
            target = normalize_backtick_path(raw)
            if target is None or not target.startswith(BACKTICK_PREFIXES):
                continue
            if not resolve(root, rel_file, target):
                findings.append(("path", target))

    if rel_file in BACKTICK_ENTRY_FILES or rel_file.startswith(".claude/"):
        findings.extend(check_pointers(root, rel_file, text))

    # 反引号写法与裸路径写法可能命中同一目标 → 每个文件只报一次
    deduped = []
    seen = set()
    for kind, target in findings:
        if (kind, target) in seen:
            continue
        seen.add((kind, target))
        deduped.append((kind, target))
    return deduped


def scan(root):
    failures = []
    for rel_file in sorted(set(iter_files(root))):
        for kind, target in check_file(root, rel_file):
            failures.append((rel_file, kind, target))
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", nargs="?", default=".", help="仓库根目录")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.root)

    failures = scan(root)
    for rel_file, kind, target in failures:
        print(f"[BROKEN] {rel_file} -> {target} ({kind})")
    if failures:
        print(f"规则文档断链: {len(failures)} 处")
        return 1
    print("规则文档链接检查通过：无断链。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
