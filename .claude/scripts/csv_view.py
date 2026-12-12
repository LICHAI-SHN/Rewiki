#!/usr/bin/env python3
"""把一份 CSV 打成 Markdown 表，贴进提案的工作文件。用法见 overview 的 references/proposal-views.md。

两种表：
  python -X utf8 csv_view.py <csv> --count 候选                    # 按这一列分组数条数，末行是合计
  python -X utf8 csv_view.py <csv> --where 理由 [--cols 断言 候选]    # 列出这一列非空的行
  python -X utf8 csv_view.py <csv> --where 对应=不一致 [--cols ...]   # 列出这一列等于某个值的行
--cols 不写时列出全部列。CSV 读不了或列名不存在时退出码为 1，原因写到标准错误。
表是生成那一刻的快照：CSV 改了要重新生成，不手改表里的数字。
"""

import argparse
import csv
import io
import sys
from collections import Counter
from pathlib import Path


def load(path):
    """返回 (列名, 行)。空行跳过。"""
    text = Path(path).read_bytes().decode("utf-8-sig")
    rows = [r for r in csv.reader(io.StringIO(text, newline="")) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("CSV 是空的")
    header = [h.strip() for h in rows[0]]
    return header, [dict(zip(header, (c.strip() for c in r))) for r in rows[1:]]


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def count_view(header, rows, column):
    if column not in header:
        raise ValueError(f"没有「{column}」这一列，现有：{'、'.join(header)}")
    counts = Counter(r[column] or "（空）" for r in rows)       # Counter 保持首次出现的顺序
    body = [(name, n) for name, n in counts.items()] + [("**合计**", f"**{len(rows)}**")]
    return table([column, "条数"], body)


def where_view(header, rows, condition, columns):
    column, _, value = condition.partition("=")
    for name in [column] + list(columns or []):
        if name not in header:
            raise ValueError(f"没有「{name}」这一列，现有：{'、'.join(header)}")
    keep = [r for r in rows if (r[column] == value if value else r[column])]
    shown = list(columns or header)
    if not keep:
        return "（没有符合的行）"
    return table(shown, [[r[c] for c in shown] for r in keep])


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("csv", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--count", metavar="列")
    group.add_argument("--where", metavar="列[=值]")
    parser.add_argument("--cols", nargs="*", metavar="列")
    args = parser.parse_args(argv)
    try:
        header, rows = load(args.csv)
        out = count_view(header, rows, args.count) if args.count else where_view(header, rows, args.where, args.cols)
    except (OSError, UnicodeDecodeError, ValueError) as error:
        print(f"{args.csv}: {error}", file=sys.stderr)
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
