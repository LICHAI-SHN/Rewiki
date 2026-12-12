#!/usr/bin/env python3
"""分库提醒的旁证，只读。规则见 overview 的 references/proposal-team.md「分库提醒」。

归纳把材料写成“几个各自独立的整体”时，模型给出每个整体包含哪些候选（或哪些已建的图），
这里按文件数两件事，给模型的判断做旁证，不替它下结论：

- 链接：一个整体的论断正文里链到另一个整体论断的双链，按论断对去重。这些链接多是 ingest 写的，
  只说明加工时有人把两边连起来过，不等于正文有依据的桥；
- 共享来源：同一份整理稿的论断分在两个整体里。分库时这些来源要在两个库各放一份。
  groups 里每个整体另报它用到几份来源（sources）、其中几份也给别的整体供了论断（sources_shared）；
- 多归属：同一条论断同时属于两个整体（只在按已建的图统计时出现）。

用法:
  python -X utf8 split_signal.py --dir 提案目录 --group "整体一=A 训练信号,B 运行时" --group "整体二=C 推理开销"
  python -X utf8 split_signal.py --group "整体一=图甲,图乙" --group "整体二=图丙"     # 不给 --dir 时按已建的图
--dir 时读 placement.csv，候选名的比较同 pipeline_check（代号相同也算同一个），待定不计；
不给 --dir 时读 wiki/overviews/ 的成员表 CSV，图名要写全名。
输出 JSON，固定字段：source、groups、pairs、unmatched、unassigned。只有参数或文件读不了时退出码非 0。
"""

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path

import lint
from pipeline_prep import PLACEMENT, placement_rows, same_candidate
from wikilib import as_list, page_name, ref, wikilinks

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = 5


def parse_groups(specs):
    groups = {}
    for spec in specs:
        name, sep, items = spec.partition("=")
        members = [s.strip() for s in items.replace("，", ",").split(",") if s.strip()]
        if not sep or not name.strip() or not members:
            raise ValueError(f"--group 写成“名字=候选1,候选2”：{spec}")
        groups[name.strip()] = members
    if len(groups) < 2:
        raise ValueError("至少要两个 --group")
    return groups


def membership_from_placement(root, proposal_dir, groups):
    """placement.csv → {论断名: {整体名}}，以及没对上任何一行的候选。"""
    rows = placement_rows(root / proposal_dir / PLACEMENT)
    found, used = {}, set()
    for name, cand, role in rows:
        if role == "待定":
            continue
        for group, cands in groups.items():
            for c in cands:
                if same_candidate(cand, c):
                    found.setdefault(name, set()).add(group)
                    used.add((group, c))
    unmatched = [c for g, cands in groups.items() for c in cands if (g, c) not in used]
    unassigned = len({n for n, _, role in rows if role != "待定"} - set(found))
    return found, unmatched, unassigned


def membership_from_maps(vault, groups):
    """已建的图的成员表 → {论断名: {整体名}}。"""
    overviews = {page_name(rel): rel for rel in vault.of_type("overview")}
    found, unmatched = {}, []
    for group, maps in groups.items():
        for m in maps:
            rel = overviews.get(m)
            if not rel:
                unmatched.append(m)
                continue
            for name in vault.member_names(rel):
                found.setdefault(name, set()).add(group)
    everyone = {name for rel in overviews.values() for name in vault.member_names(rel)}
    return found, unmatched, len(everyone - set(found))


def signal(vault, found, groups):
    names = list(groups)
    pages = {n: vault.pages[vault.by_name[n]] for n in found if n in vault.by_name}
    pairs = {frozenset(p): {"links": set(), "shared_assertions": [], "sources": {}} for p in combinations(names, 2)}

    for n, page in pages.items():
        mine = found[n]
        for a, b in combinations(sorted(mine, key=names.index), 2):
            pairs[frozenset((a, b))]["shared_assertions"].append(n)
        for target, _, _ in wikilinks(page.body):
            if target == n or target not in found:
                continue
            for a in mine:
                for b in found[target] - mine:
                    pairs[frozenset((a, b))]["links"].add(tuple(sorted((n, target))))
        for src in as_list(page.fields.get("sources")):
            for g in mine:
                for p in pairs:
                    if g in p:
                        pairs[p]["sources"].setdefault(page_name(ref(src)), set()).add(g)

    out = []
    for a, b in combinations(names, 2):
        info = pairs[frozenset((a, b))]
        links = sorted(info["links"])
        shared = sorted(s for s, gs in info["sources"].items() if {a, b} <= gs)
        out.append({"a": a, "b": b, "links": len(links), "link_examples": [list(x) for x in links[:EXAMPLES]],
                    "shared_assertions": len(info["shared_assertions"]),
                    "shared_assertion_examples": sorted(info["shared_assertions"])[:EXAMPLES],
                    "shared_sources": len(shared), "shared_source_examples": shared[:EXAMPLES]})
    own = {g: set() for g in names}
    for n, page in pages.items():
        for g in found[n]:
            own[g].update(page_name(ref(src)) for src in as_list(page.fields.get("sources")))
    sizes = {g: {"candidates": groups[g], "assertions": sum(1 for gs in found.values() if g in gs),
                 "sources": len(own[g]),
                 "sources_shared": len({s for s in own[g] if any(s in own[o] for o in names if o != g)})}
             for g in names}
    return sizes, out


def run(root, groups, proposal_dir=None):
    vault = lint.Vault(root / "wiki")
    if proposal_dir:
        found, unmatched, unassigned = membership_from_placement(root, proposal_dir, groups)
    else:
        found, unmatched, unassigned = membership_from_maps(vault, groups)
    sizes, pairs = signal(vault, found, groups)
    return {"source": f"{proposal_dir}/{PLACEMENT}" if proposal_dir else "wiki/overviews",
            "groups": sizes, "pairs": pairs, "unmatched": unmatched, "unassigned": unassigned}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", help="提案目录（含 placement.csv）；不给时按 wiki/overviews/ 的成员表")
    ap.add_argument("--group", action="append", default=[], help="整体名=候选或图名，逗号分隔；至少两个")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    try:
        groups = parse_groups(args.group)
        result = run(Path(args.root), groups, args.dir)
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        sys.exit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
