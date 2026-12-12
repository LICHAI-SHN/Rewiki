#!/usr/bin/env python3
"""判断一份整理稿摄入到哪一步，只读。流程见 ingest SKILL「确认状态」。

用法: python ingest_status.py <整理稿路径>... [--root 仓库根目录]

一份路径时输出一个对象；多份时输出列表，每项多一个 digest 字段（整理稿路径），判断不了的那份写 error，不影响其余几份。
字段固定：status（new / incomplete / processed）、assertions（论断页相对路径）、missing（缺项说明）、
relation_graph（整理稿末尾有没有「## Ingest 关系图」）、logged（log 里有没有链接本整理稿论断的 Ingest 记录）。
"""

import argparse
import json
import re
import sys
from pathlib import Path

import lint
from wikilib import log_path, as_list, digest_dir, page_name, parse_frontmatter, read, ref, wikilinks

ROOT = Path(__file__).resolve().parents[2]


class Context:
    """一次读入 wiki：契约检查和日志事件只算一遍，批量判断时各份共用。"""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.vault = lint.Vault(self.root / "wiki")
        self._bad = None
        self._linked = None

    def bad_pages(self):
        if self._bad is None:
            self._bad = {i["file"] for i in lint.check_contract(self.vault) if i["level"] == "fail"}
        return self._bad

    def logged_names(self):
        if self._linked is None:
            log = log_path(self.vault.wiki)
            events = "\n".join(line for line in read(log).splitlines()
                               if re.match(r"\* \*\*(Ingest|Reingest)\*\*", line)) if log.is_file() else ""
            self._linked = {name for name, _, _ in wikilinks(events)}
        return self._linked


def status(root, digest, ctx=None):
    ctx = ctx or Context(root)
    root, digest = ctx.root, (ctx.root / digest).resolve()
    digest_root = digest_dir(root)
    if not digest.is_file() or not digest.is_relative_to(digest_root):
        raise ValueError(f"文件不存在或不在 {digest_root.relative_to(root).as_posix()}/ 内: {digest}")
    same_name = sorted(digest_root.rglob(digest.name))
    if len(same_name) > 1:
        raise ValueError("整理稿文件名不唯一，sources 只存文件名，无法判断: "
                         + ", ".join(p.relative_to(root).as_posix() for p in same_name))
    parsed = parse_frontmatter(read(digest))
    raw_path = parsed.fields.get("raw_path")
    if not raw_path:
        raise ValueError("整理稿缺 raw_path")
    if not (root / ref(raw_path)).is_file():
        raise ValueError(f"raw_path 指向的文件不存在: {raw_path}")

    pages = [rel for rel, page in ctx.vault.of_type("assertion").items()
             if digest.name in {ref(s) for s in as_list(page.fields.get("sources"))}]
    graph = bool(re.search(r"^## Ingest 关系图", parsed.body, re.MULTILINE))
    if not pages and not graph:
        return {"status": "new", "assertions": [], "missing": [], "relation_graph": False, "logged": False}

    missing = []
    if not pages:
        missing.append("论断页")
    if not graph:
        missing.append("整理稿关系图")
    bad = sorted(ctx.bad_pages() & set(pages))
    if bad:
        missing.append("论断页不符合契约: " + ", ".join(bad))
    logged = bool(ctx.logged_names() & {page_name(rel) for rel in pages})
    if pages and not logged:
        missing.append("日志")
    return {"status": "incomplete" if missing else "processed", "assertions": pages, "missing": missing,
            "relation_graph": graph, "logged": logged}


def statuses(root, digests):
    """逐份判断，一份出错不影响其余几份。wiki 只读一遍。"""
    ctx = Context(root)
    results = []
    for digest in digests:
        try:
            results.append({"digest": digest, **status(root, digest, ctx)})
        except (OSError, ValueError) as error:
            results.append({"digest": digest, "error": str(error)})
    return results


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("digest", nargs="+")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    if len(args.digest) > 1:
        results = statuses(args.root, args.digest)
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 1 if any("error" in r for r in results) else 0
    try:
        result = status(args.root, args.digest[0])
    except (OSError, ValueError) as error:
        print(f"无法判断: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
