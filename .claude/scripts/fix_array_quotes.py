#!/usr/bin/env python3
"""
修复 wiki 页面 frontmatter 中数组项的引号缺失。
用法: python fix_array_quotes.py [wiki_root] [--dry-run]
"""

import os
import re
import sys

# 需要引号的 frontmatter 数组字段
QUOTE_REQUIRED_FIELDS = {
    "sources",
    "belongs_to",
}


BOM = "﻿"


def _detect_newline(text):
    """返回文本使用的换行风格（取第一个换行）：CRLF 页面不能被归一化成 LF。"""
    index = text.find("\n")
    if index > 0 and text[index - 1] == "\r":
        return "\r\n"
    return "\n"


def fix_frontmatter_quotes(text):
    """修复 frontmatter 中 YAML 数组项的引号，返回 (fixed_text, changes)。

    只改目标数组项本身：逐行保留原始 LF/CRLF/CR、BOM 和末尾换行状态。
    无修改时返回的文本与入参逐字节相同。
    """
    bom = ""
    if text.startswith(BOM):
        bom, text = BOM, text[len(BOM):]

    lines = text.splitlines(keepends=True)
    changes = []
    fixed_lines = []
    in_frontmatter = False
    frontmatter_ended = False
    current_key = None

    for i, original_line in enumerate(lines):
        if original_line.endswith("\r\n"):
            line, terminator = original_line[:-2], "\r\n"
        elif original_line.endswith(("\n", "\r")):
            line, terminator = original_line[:-1], original_line[-1]
        else:
            line, terminator = original_line, ""
        stripped = line.strip()

        if stripped == "---" and not frontmatter_ended:
            if not in_frontmatter:
                in_frontmatter = True
            else:
                in_frontmatter = False
                frontmatter_ended = True
                current_key = None
            fixed_lines.append(original_line)
            continue

        if not in_frontmatter or frontmatter_ended:
            fixed_lines.append(original_line)
            continue

        if not stripped or stripped.startswith("#"):
            fixed_lines.append(original_line)
            continue

        key_match = re.match(r"^(\w[\w_]*):", stripped)
        if key_match and not line.startswith((" ", "\t")):
            current_key = key_match.group(1)
            fixed_lines.append(original_line)
            continue

        item_match = re.match(r"^(\s*)-(\s+)(.+)$", line)
        if item_match and current_key in QUOTE_REQUIRED_FIELDS:
            leading = item_match.group(1)
            sep = item_match.group(2)
            value = item_match.group(3)
            comment_pos = value.find(" #")
            clean_value = value[:comment_pos].rstrip() if comment_pos != -1 else value.strip()

            if (clean_value.startswith('"') and clean_value.endswith('"')) or (
                clean_value.startswith("'") and clean_value.endswith("'")
            ) or clean_value in ("", '""', "''"):
                fixed_lines.append(original_line)
                continue

            if comment_pos != -1:
                new_value = f'"{clean_value}"{value[comment_pos:]}'
            else:
                new_value = f'"{value}"'
            new_line = f"{leading}-{sep}{new_value}{terminator}"
            changes.append({"line": i + 1, "old": value.strip()[:60], "new": new_value.strip()[:60]})
            fixed_lines.append(new_line)
            continue

        fixed_lines.append(original_line)

    return bom + "".join(fixed_lines), changes


def main():
    dry_run = "--dry-run" in sys.argv

    # 推断 wiki 路径
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        root = sys.argv[1]
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        root = os.path.join(script_dir, "..", "..", "wiki")

    if not os.path.isdir(root):
        print(f"[ERROR] wiki 目录不存在: {root}")
        sys.exit(1)

    total_files = 0
    total_changes = 0
    files_changed = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "digest"]      # 整理稿不改
        for fn in filenames:
            if not fn.endswith(".md"):
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, root)

            # newline="" 保留真实换行字节；写回时同样用 newline=""，
            # 避免 open() 的通用换行把 CRLF 页面整体改写
            with open(full, "r", encoding="utf-8", newline="") as f:
                text = f.read()

            fixed, changes = fix_frontmatter_quotes(text)

            if not changes:
                continue

            total_files += 1
            total_changes += len(changes)
            files_changed.append((rel, len(changes)))

            if dry_run:
                print(f"[DRY-RUN] {rel}: {len(changes)} 处")
                for c in changes:
                    print(f"  L{c['line']}: {c['old'][:60]} → {c['new'][:60]}")
            else:
                with open(full, "w", encoding="utf-8", newline="") as f:
                    f.write(fixed)
                print(f"[FIX] {rel}: {len(changes)} 处")

    if dry_run:
        print(f"\n--- DRY-RUN 完成 ---")
        print(f"将修改 {total_files} 个文件 / {total_changes} 处")
    else:
        print(f"\n--- 完成 ---")
        print(f"已修改 {total_files} 个文件 / {total_changes} 处")

    # 同时更新 wiki 内的 .schema/frontmatter.md（早期的库才有）
    schema_path = os.path.join(root, ".schema", "frontmatter.md")
    if os.path.exists(schema_path):
        with open(schema_path, "r", encoding="utf-8", newline="") as f:
            text = f.read()
        fixed, changes = fix_frontmatter_quotes(text)
        if changes and not dry_run:
            with open(schema_path, "w", encoding="utf-8", newline="") as f:
                f.write(fixed)
            print(f"[FIX] .schema/frontmatter.md: {len(changes)} 处")


if __name__ == "__main__":
    main()
