#!/usr/bin/env python3
"""ingest 收尾的几项检查一次跑完，只打印要处理的几行。流程见 ingest SKILL「收尾」。

用法: python -X utf8 ingest_check.py 整理稿... [--root 库根目录]

对每份整理稿依次查：
1. ingest_status：摄入到哪一步、缺什么；
2. card_check：关系图和节点索引、核对单；
3. lint：只列这份整理稿和它的论断页上的红灯、黄灯。index、log、待归类积压、整理稿位置和论断的派生属性归收尾，不在这里列；
   全库别处的红灯只报个数，不属于本批。
输出是几行纯文本，没有要处理的问题时每份只有一行状态。整理稿出错、card_check 有问题、本批页面有红灯时退出码为 1。
"""

import argparse
import sys
from pathlib import Path

import card_check
import ingest_status
import lint

ROOT = Path(__file__).resolve().parents[2]
SKIP = {"index", "log", "inbox", "digest", "props"}  # 这几项由收尾统一处理


def check(root, digests):
    """返回 (输出的行, 是否通过)。"""
    ctx = ingest_status.Context(root)
    vault = ctx.vault
    issues = [i for name, c in lint.run(root / "wiki")["checks"].items() if name not in SKIP for i in c["issues"]]
    lines, ok, mine = [], True, set()
    for digest in digests:
        try:
            state = ingest_status.status(root, digest, ctx)
        except (OSError, ValueError) as error:
            lines.append(f"{digest}：无法判断：{error}")
            ok = False
            continue
        missing = "，缺：" + "；".join(state["missing"]) if state["missing"] else ""
        lines.append(f"{digest}：{state['status']}，论断 {len(state['assertions'])} 页{missing}")
        pages = set(state["assertions"]) | {digest}
        mine |= pages
        for problem in card_check.check_digest(root, vault, digest)["problems"]:
            lines.append(f"  关系图：{problem}")
            ok = False
        for i in issues:
            if i["file"] in pages and i["level"] in ("fail", "warn"):
                lines.append(f"  {'红灯' if i['level'] == 'fail' else '黄灯'} {i['file']}：{i['issue']}")
                ok = ok and i["level"] != "fail"
    others = sum(1 for i in issues if i["level"] == "fail" and i["file"] not in mine)
    if others:
        lines.append(f"全库别处另有 {others} 个红灯，不属于这几份整理稿")
    return lines, ok


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("digests", nargs="+")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    lines, ok = check(args.root.resolve(), [d.replace("\\", "/") for d in args.digests])
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
