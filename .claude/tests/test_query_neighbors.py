"""query_neighbors.py：按层打印断言，列出沿关系网的延伸候选。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import query_neighbors as qn  # noqa: E402


def page(title, belongs, body):
    bl = "".join(f'\n  - "[[{b}]]"' for b in belongs) if belongs else " []"
    return f'---\ntitle: "{title}"\ntype: assertion\nlast_updated: 2026-11-29\nsources:\n  - "[[x.md]]"\nbelongs_to:{bl}\n---\n\n# {title}\n\n{body}'


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


OVERVIEW = """---
title: "图甲"
type: overview
last_updated: 2026-11-29
---

# 图甲

## 核心追问

问。

## 逻辑总览图

```mermaid
graph TB
  subgraph C1[“链一”]
    A1[“起点”] -->|推出| A2[“终点”]
  end
  subgraph C2[“链二”]
    B1[“另一条”]
  end
  subgraph C3[“链三”]
    D1[“无关”]
  end
  A2 -.->|桥接说明| B1
  B1 --> D1
  A1 -.->|通向邻图| X1[“邻图乙”]
```

## 未关闭问题

- 问题一：缺什么证据。
- 问题二：什么情况改判断。

## 成员表

查询。
"""


def vault(tmp_path):
    wiki = tmp_path / "wiki"
    write(wiki, "assertions/图甲/甲-主.md", page("甲-主", ["图甲", "图乙"],
          "## 论断\n\n主论断。\n\n## 问题\n\n主问题？\n\n## 对手\n\n对手。\n\n## 依据\n\n长依据。\n\n"
          "## 关联断言\n\n- `前提` — [[甲-前提一]]，因为：主页依赖前提一的结论\n  ﹂来源：2026-11-29 回填\n"
          "- `前提` — [[甲-已引]]，因为：已引用的不列\n- `据证` — [[甲-证据]]，因为：据证不列\n"))
    write(wiki, "assertions/图甲/甲-前提一.md", page("甲-前提一", ["图甲"], "## 论断\n\n前提一。\n"))
    write(wiki, "assertions/图甲/甲-已引.md", page("甲-已引", ["图甲"], "## 论断\n\n已引。\n"))
    write(wiki, "assertions/图甲/甲-证据.md", page("甲-证据", ["图甲"], "## 论断\n\n证据。\n"))
    write(wiki, "assertions/图甲/甲-对方.md", page("甲-对方", ["图甲"],
          "## 论断\n\n对方。\n\n## 关联断言\n\n- `分歧` — [[甲-主]]，因为：同条件下结论相反\n"))
    write(wiki, "overviews/图甲.md", OVERVIEW)
    write(wiki, "overviews/图甲.csv", "断言,链与角色,来源,归因依据\n甲-主,链一／核心,raw/digest/x.md,主\n甲-前提一,链一／扩展,raw/digest/x.md,前\n")
    write(wiki, "overviews/图乙.md", '---\ntitle: "图乙"\ntype: overview\nlast_updated: 2026-11-29\n---\n\n# 图乙\n')
    write(wiki, "overviews/图乙.csv", "断言,链与角色,来源,归因依据\n甲-主,链丙／桥接,raw/digest/x.md,在乙图里连接两条链\n")
    return wiki


def test_neighbors_lists_only_real_structure(tmp_path, capsys):
    wiki = vault(tmp_path)
    qn.main(["--wiki", str(wiki), "neighbors", "甲-主", "甲-已引"])
    out = capsys.readouterr().out
    assert "[[甲-主]] 以 [[甲-前提一]] 为前提" in out
    assert "[[甲-已引]] 为前提" not in out          # 已引用的不再列
    assert "甲-证据" not in out                    # 只列前提和分歧
    assert "[[甲-对方]] 与 [[甲-主]] 分歧" in out   # 别的页指向被引断言的分歧也列
    assert "也在 [[图乙]]（链丙／桥接）" in out
    assert "“链一” →（桥接说明）→ “链二”" in out
    assert "图外：邻图乙" in out
    assert "“链二” →（无说明）→ “链三”" not in out  # 两端都不在被引断言的链上
    assert "问题一：缺什么证据。" in out


def test_neighbors_empty_says_so(tmp_path, capsys):
    wiki = vault(tmp_path)
    qn.main(["--wiki", str(wiki), "neighbors", "甲-证据", "不存在的页"])
    out = capsys.readouterr().out
    assert "候选 0 条" in out
    assert "没有可延伸的结构" in out
    assert "对不上的名字：不存在的页" in out


def test_cards_prints_requested_layer(tmp_path, capsys):
    wiki = vault(tmp_path)
    qn.main(["--wiki", str(wiki), "cards", "--level", "1", "[[甲-主]]"])
    out = capsys.readouterr().out
    assert "**论断**：主论断。" in out and "**问题**：主问题？" in out
    assert "对手" not in out
    qn.main(["--wiki", str(wiki), "cards", "甲-主"])
    out = capsys.readouterr().out
    assert "**对手**：对手。" in out and "长依据" not in out   # L2 是卡面，不含依据


CONCEPT = """---
title: "认知算力"
type: concept
aliases:
  - "注意力资源"
  - "RL"
last_updated: 2026-11-29
sources:
  - "[[x.md]]"
---

# 认知算力

## 出处

- [[甲-主]]

## 关联连接

- [[图甲]]、[[甲-主]]、[[还没建的页]]
"""


def concept_vault(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "concepts/图甲/认知算力.md", CONCEPT)
    write(wiki, "concepts/图甲/index.md", "# 目录\n")
    write(wiki, "concepts/_shared/中间势力.md", '---\ntitle: "中间势力"\ntype: concept\n---\n\n# 中间势力\n')
    write(wiki, "assertions/图甲/甲-用了卡.md", page("甲-用了卡", ["图甲"],
          "## 论断\n\n用了卡。\n\n## 依据\n\n[[认知算力|注意力资源]] 有限。\n"))
    return wiki


def test_concepts_finds_card_by_alias_and_lists_linked_assertions(tmp_path, capsys):
    wiki = concept_vault(tmp_path)
    qn.main(["--wiki", str(wiki), "concepts", "为什么注意力资源总是不够用？"])
    out = capsys.readouterr().out
    assert "点到的概念卡（1 张，库里共 2 张）" in out
    assert "## [[认知算力]]（wiki/concepts/图甲/认知算力.md）" in out
    assert "问题里的写法：注意力资源（别名）" in out
    assert "卡上链到的论断（1）：[[甲-主]]" in out          # 卡上重复链的只列一次，Overview 和没建的页不算
    assert "另有正文链到这张卡的论断（1）：[[甲-用了卡]]" in out
    assert "中间势力" not in out


def test_concepts_matches_card_name_and_ignores_case(tmp_path, capsys):
    wiki = concept_vault(tmp_path)
    qn.main(["--wiki", str(wiki), "concepts", "认知算力和 rl", "是什么关系"])
    out = capsys.readouterr().out
    assert "问题里的写法：认知算力（卡名）、RL（别名）" in out
    qn.main(["--wiki", str(wiki), "concepts", "中间势力怎么争取"])
    out = capsys.readouterr().out
    assert "## [[中间势力]]" in out and "还没有论断和这张卡互相链接" in out


def test_concepts_english_alias_needs_whole_word_and_no_hit_says_so(tmp_path, capsys):
    wiki = concept_vault(tmp_path)
    qn.main(["--wiki", str(wiki), "concepts", "这个 URL 打不开怎么办"])
    out = capsys.readouterr().out
    assert "点到的概念卡（0 张，库里共 2 张）" in out
    assert "照常按 index 定位" in out
    qn.main(["--wiki", str(vault(tmp_path / "空")), "concepts", "注意力资源"])
    assert "（0 张，库里共 0 张）" in capsys.readouterr().out
