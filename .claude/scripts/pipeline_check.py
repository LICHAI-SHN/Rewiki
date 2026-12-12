#!/usr/bin/env python3
"""建图之后、落位之前的机械核对，只读。规则见 overview SKILL「完成标准」的落位与回填部分。

并行建图时，A 图把某条论断移到「相邻但出界」并指向 B 图，B 图的 Agent 不会知道，这条就成了无主论断。
这类问题靠读图发现不了，这里按文件逐项对：

- 漏收：placement.csv 里这几张图候选的成员，既不在任何一张图的成员表，也不在任何一张图的「相邻但出界」；
- 无主：在 A 图「相邻但出界」里被指向本批的 B 图，B 图成员表却没有它；
- 多归属：同一条论断在两张及以上 Overview 的成员表里（合法，只提示）；
- 成员表 CSV 里的名字找不到论断页（CSV 本身的格式问题写在 maps 各项的 csv_problems）；
- 这几张图里指向不存在页面的双链；
- wiki/frame.md 和各文件夹库的 frame.md「总主轴」领域表里的状态和实际有没有这张图对不上。

用法: python -X utf8 pipeline_check.py --dir 提案目录 --maps 地图清单.json [--only 图名...] [--root 仓库根目录]
地图清单是 [{"name": 正式名称, "candidate": placement.csv 里的候选名}]，由 pipeline_prep.py pack-members 写出；
--only 只核对其中几张（落位时传用户确认的图）。
输出 JSON，固定字段：maps、missed、orphans、multi、unresolved、broken_links、frame、blocking。
blocking 为 true（有找不到页面的成员、成员表 CSV 读不了、漏收或无主）时退出码为 1。
"""

import argparse
import json
import sys
from pathlib import Path

import lint
from pipeline_prep import PLACEMENT, placement_rows, same_candidate
from wikilib import libraries, page_name, pages_root, shown, read, section, wikilinks

ROOT = Path(__file__).resolve().parents[2]


def frame_rows(root):
    """各份框架页「总主轴」里领域表的 (框架页, 图名, 状态)。别的表不读。"""
    wiki = pages_root(root / "wiki")
    rows = []
    for frame in [wiki / "frame.md", *(wiki / lib / "frame.md" for lib in libraries(wiki))]:
        if not frame.is_file():
            continue
        in_table = None     # None 不在表里；True 在领域表里；False 在别的表里
        for line in section(read(frame), "总主轴").splitlines():
            if not line.strip().startswith("|"):
                in_table = None
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if in_table is None:
                in_table = cells[0] == "领域"
            elif in_table and len(cells) >= 3 and not set(cells[0]) <= set("-: "):
                rows.append((frame.relative_to(wiki).as_posix(), page_name(cells[0].strip("[]")), cells[-1]))
    return rows


def check(root, proposal_dir, maps):
    vault = lint.Vault(root / "wiki")
    rows = placement_rows(root / proposal_dir / PLACEMENT)
    overviews = {page_name(p): p for p in vault.of_type("overview")}
    names = [m["name"] for m in maps]

    tables, outside, report = {}, {}, []
    for m in maps:
        rel = overviews.get(m["name"])
        body = vault.pages[rel].body if rel else ""
        tables[m["name"]] = vault.member_names(rel) if rel else []
        outside[m["name"]] = section(body, "相邻但出界")
        expected = [n for n, cand, _ in rows if same_candidate(cand, m["candidate"])]
        report.append({"name": m["name"], "path": shown(vault.wiki, rel) if rel else None, "exists": bool(rel),
                       "members": len(tables[m["name"]]), "placement_members": len(expected),
                       "csv_problems": vault.members[rel][1] if rel else []})

    in_tables = {n for members in tables.values() for n in members}
    missed, orphans = [], []
    for m in maps:
        for name in (n for n, cand, _ in rows if same_candidate(cand, m["candidate"])):
            if name in in_tables:
                continue
            pointed = []
            for src, text in outside.items():
                for line in text.splitlines():
                    if name in {n for n, _, _ in wikilinks(line)}:
                        pointed += [t for t in names if t != src and t in line]
            if pointed:
                orphans.append({"assertion": name, "candidate_of": m["name"], "pointed_to": sorted(set(pointed))})
            elif not any(name in {n for n, _, _ in wikilinks(t)} for t in outside.values()):
                missed.append({"assertion": name, "candidate_of": m["name"]})

    owners = {}
    for rel, page in vault.of_type("overview").items():
        for n in vault.member_names(rel):
            owners.setdefault(n, set()).add(page_name(rel))
    multi = [{"assertion": n, "overviews": sorted(o)} for n, o in sorted(owners.items())
             if len(o) > 1 and n in in_tables]

    unresolved = [{"overview": o, "assertion": n} for o, members in tables.items()
                  for n in members if n not in vault.by_name]
    # 只查「关联连接」和「相邻但出界」：邻图在这两节被引用。正文里的概念双链可能还没建卡，属正常，不在此列。
    broken = []
    for m in maps:
        rel = overviews.get(m["name"])
        if rel:
            body = vault.pages[rel].body
            text = section(body, "关联连接") + section(body, "相邻但出界")
            broken += [{"overview": m["name"], "link": t} for t in sorted({n for n, _, _ in wikilinks(text)})
                       if t not in vault.by_name and t != "frame" and not (root / "wiki" / f"{t}.md").is_file()]  # frame.md 不是页面

    frame = []
    for page, domain, state in frame_rows(root):
        built = domain in overviews
        if "已建图" in state and not built:
            frame.append(f"{page} 写「{domain}」已建图，库里没有这张图")
        if domain in names and built and "已建图" not in state:
            frame.append(f"「{domain}」本批已建图，{page} 的状态还是「{state}」")
    missing_maps = [m["name"] for m in maps if m["name"] not in overviews]
    frame += [f"本批的「{n}」没有建成页面" for n in missing_maps]

    return {"maps": report, "missed": missed, "orphans": orphans, "multi": multi, "unresolved": unresolved,
            "broken_links": broken, "frame": frame,
            "blocking": bool(missed or orphans or unresolved or missing_maps
                             or any(r["csv_problems"] for r in report))}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True)
    parser.add_argument("--maps", required=True, type=Path)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        maps = json.loads(read(args.maps if args.maps.is_absolute() else root / args.maps))
        if args.only:
            missing = set(args.only) - {m["name"] for m in maps}
            if missing:
                raise ValueError("地图清单里没有这些图（没经过 /pipeline 建图？）: " + "、".join(sorted(missing)))
            maps = [m for m in maps if m["name"] in args.only]
        result = check(root, args.dir.replace("\\", "/"), maps)
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["blocking"] else 0


if __name__ == "__main__":
    sys.exit(main())
