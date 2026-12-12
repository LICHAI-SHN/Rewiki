"""lint.py、build_index.py、wikilib.py 的行为测试，用临时知识库跑真实检查。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_index  # noqa: E402
import sync_member_props  # noqa: E402
import lint  # noqa: E402
from wikilib import MEMBER_COLUMNS, POINTER_COLUMNS, digest_paths, pages_root, parse_frontmatter, ref, section, write_csv_table  # noqa: E402

ASSERTION = """---
title: "{name}"
type: assertion
sources:
  - "[[src.md]]"
belongs_to:{owners}
last_updated: 2026-11-08
---

## 论断

**这是论断。** [[某概念]]

## 对手

对手。

## 依据

依据。

## 条件

条件。

## 反证

反证。

## 来源说明

说明。
"""

OVERVIEW = """---
title: "领域A"
type: overview
last_updated: 2026-11-08
---

## 核心追问

领域A要解释什么？

## 对核心追问的回答

回答。

## 逻辑总览图

```mermaid
graph TB
  A1["甲"] -->|依赖| A2["乙"]
```

---

## 逻辑链一: 甲

说明。

---

## 未关闭问题

无。

## 关联连接

无。

## 地图说明

主轴。
"""
LEGACY_MEMBERS = "\n## 成员表\n\n成员见同名 CSV。\n"      # 已有页面末尾留着的成员表节
MEMBER = ("前缀-甲", "链A／核心", "raw/digest/领域A/src.md", "依据")


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def vault(tmp_path, members=(MEMBER,), legacy=False):
    write(tmp_path, "raw/digest/领域A/src.md", "x")
    write(tmp_path, "wiki/log.md", "# 日志\n\n## 2026-11-08\n\n* **Ingest**: 摄入 [[前缀-甲]]。\n")
    write(tmp_path, "wiki/assertions/领域A/前缀-甲.md",
          ASSERTION.format(name="前缀-甲", owners='\n  - "[[领域A]]"'))
    page = OVERVIEW + (LEGACY_MEMBERS if legacy else "")
    write(tmp_path, "wiki/overviews/领域A.md", page)
    write_csv_table(tmp_path / "wiki/overviews/领域A.csv", MEMBER_COLUMNS, [dict(zip(MEMBER_COLUMNS, m)) for m in members])
    return tmp_path / "wiki"


def issues(result, check):
    return [i["issue"] for i in result["checks"][check]["issues"]]


def finish(wiki):
    """收尾：同步断言的派生属性，生成 index。"""
    assert sync_member_props.main(["--root", str(wiki.parent)]) == 0
    for rel, content in build_index.render(wiki).items():
        write(pages_root(wiki), rel, content)


def read_text(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def to_pool(wiki):
    """把单组图的库改成总库，图放进文件夹库「增量库/投资」。"""
    root = wiki.parent
    (root / "论断库").mkdir()
    (wiki / "assertions").rename(root / "论断库/assertions")
    (root / "raw/digest").rename(root / "论断库/digest")
    (wiki / "log.md").rename(root / "log.md")
    (root / "增量库/投资").mkdir(parents=True)
    (wiki / "overviews").rename(root / "增量库/投资/overviews")
    table = root / "增量库/投资/overviews/领域A.csv"
    table.write_text(table.read_text(encoding="utf-8").replace("raw/digest/", "论断库/digest/"), encoding="utf-8")
    write(root, "增量库/投资/frame.md", "# 投资框架\n\n## 总问题\n\n> [!question] 总问题（组织假设）\n> 一笔钱怎么投？\n")
    return wiki


def test_clean_vault_passes_after_index_built(tmp_path):
    wiki = vault(tmp_path)
    finish(wiki)

    result = lint.run(wiki)

    assert result["overall"] == "pass", result["checks"]


def test_legacy_member_section_without_table_still_passes(tmp_path):
    wiki = vault(tmp_path, legacy=True)
    finish(wiki)

    assert lint.run(wiki)["overall"] == "pass"


def test_member_props_out_of_step_with_csv_are_summed_per_map(tmp_path):
    wiki = vault(tmp_path)
    finish(wiki)
    write_csv_table(wiki / "overviews/领域A.csv", MEMBER_COLUMNS, [dict(zip(MEMBER_COLUMNS, MEMBER[:3] + ("改过的依据",)))])

    found = lint.run(wiki)["checks"]["props"]["issues"]

    assert [(i["level"], i["file"]) for i in found] == [("warn", "overviews/领域A.md")]
    assert "1 条论断的 chain_role／attribution 和成员表 CSV 对不上" in found[0]["issue"]

    write_csv_table(wiki / "overviews/领域A.csv", MEMBER_COLUMNS, [])
    finish(wiki)
    found = issues(lint.run(wiki), "props")
    assert len(found) == 1 and "成员表 CSV 里却没有，属性里这一项是空位" in found[0]
    assert parse_frontmatter((wiki / "assertions/领域A/前缀-甲.md").read_text(encoding="utf-8")).fields["chain_role"] == [""]


def test_overview_template_frontmatter_parses():
    template = Path(__file__).resolve().parents[1] / "skills/overview/references/overview.md"
    parsed = parse_frontmatter(template.read_text(encoding="utf-8"))
    assert parsed.errors == [] and parsed.fields["type"] == "overview"


EMERGENCE = """> [!tip] 🔗 涌现
> **合起来才成立的判断。** 展开一句。
>
> - **部分**：{parts}
> - **关系**：互补
> - **条件**：缺对照材料时不成立。
"""


def test_new_and_old_emergence_writing_add_no_lights(tmp_path):
    wiki = vault(tmp_path)
    finish(wiki)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    baseline = lint.run(wiki)
    assert baseline["overall"] == "pass"

    # 新写法：各链之后有「## 合起来看」，链里有跨源关系和本链洞见的涌现框
    new = text.replace("## 未关闭问题", "## 合起来看\n\n### 涌现\n\n" + EMERGENCE.format(parts="链一、链二")
                       + "\n### 走向\n\n走向。\n\n---\n\n## 未关闭问题").replace(
        "说明。", "说明。\n\n> [!tip] 🔗 跨源关系（补缺）\n> [[前缀-甲]] 补上了中间环节。\n\n### 本链洞见\n\n"
        + EMERGENCE.format(parts="①②").replace("🔗 涌现", "🔗 涌现（审阅合成）"))
    page.write_text(new, encoding="utf-8")
    assert lint.run(wiki)["overall"] == "pass"

    # 旧写法：回答下有「### 涌现」，判断写在整体属性一项里
    old = text.replace("回答。", "回答。\n\n### 走向\n\n走向。\n\n### 涌现\n\n" + EMERGENCE.format(parts="链一、链二").replace(
        "> **合起来才成立的判断。** 展开一句。\n>\n", "> - **整体属性**：合起来才成立的判断。\n"))
    page.write_text(old, encoding="utf-8")
    assert lint.run(wiki)["overall"] == "pass"

    # 旧写法：跨源涌现提示框和引用块、段落式本链洞见、概念卡的涌现属性
    old = text.replace("说明。", "说明。\n\n> [!tip] 🔗 跨源涌现（催生）\n> 几条线指向新判断。\n\n"
                                 "> 🔗 跨源涌现（未关闭）：还没回答的问题。\n\n### 本链洞见\n\n本链暂无已确认的跨源涌现。")
    page.write_text(old, encoding="utf-8")
    write(wiki, "concepts/领域A/某概念.md",
          '---\ntitle: "某概念"\ntype: concept\nsources:\n  - "[[src.md]]"\nbelongs_to:\n  - "[[领域A]]"\n'
          "last_updated: 2026-12-03\n---\n\n## 定义与起源\n\n定义。[[前缀-甲]]\n\n## 核心要义\n\n要义。\n\n## 实践应用\n\n应用。\n\n"
          "## 常见误区\n\n误区。\n\n## 出处\n\n- [[前缀-甲]]\n\n## 关联连接\n\n### 关系网络\n\n- [[领域A]]\n\n"
          "### 涌现属性\n\n- **微观主体**：个体\n")
    for rel, content in build_index.render(wiki).items():
        write(wiki, rel, content)
    assert lint.run(wiki)["overall"] == "pass", lint.run(wiki)["checks"]


def test_empty_wiki_has_no_prop_issues(tmp_path):
    (tmp_path / "wiki").mkdir()

    assert lint.run(tmp_path / "wiki")["checks"]["props"]["issues"] == []


def test_body_links_to_missing_pages_are_seeds_not_errors(tmp_path):
    result = lint.run(vault(tmp_path))

    assert result["checks"]["links"]["status"] == "pass"
    assert result["checks"]["links"]["seeded_concepts"] >= 1


def test_wrong_name_in_member_table_is_a_broken_link(tmp_path):
    wiki = vault(tmp_path, members=[("前缀-写错的名字", "链A／核心", "raw/digest/领域A/src.md", "依据")])

    result = lint.run(wiki)

    assert any("前缀-写错的名字" in text for text in issues(result, "links"))
    assert result["overall"] == "fail"


def test_mermaid_label_that_cannot_render_fails(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    page.write_text(page.read_text(encoding="utf-8").replace('A2["乙"]', 'A2[“{乙}”]'), encoding="utf-8")
    write(wiki.parent, ".claude/skills/overview/references/overview.md",
          '```mermaid\ngraph TB\n  A1[两阶段共2(N-1)步] -->|依赖| A2["乙"]\n```\n')

    found = lint.run(wiki)["checks"]["mermaid"]["issues"]

    assert sorted(i["file"] for i in found if i["level"] == "fail") == [
        ".claude/skills/overview/references/overview.md", "overviews/领域A.md"]


def test_mermaid_quoted_labels_pass_and_curly_ones_are_one_yellow(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace('A1["甲"] -->|依赖| A2["乙"]',
                                 'subgraph 链A["{链名}"]\n    A1[["甲(1)"]] -->|依赖| A2(("乙“丙”"))\n  end'),
                    encoding="utf-8")
    assert issues(lint.run(wiki), "mermaid") == []

    page.write_text(text.replace('A2["乙"]', 'A2[“乙”]'), encoding="utf-8")
    found = lint.run(wiki)["checks"]["mermaid"]["issues"]
    assert [(i["level"], i["file"]) for i in found] == [("warn", "wiki")]
    assert "1 个页面共 1 个" in found[0]["issue"]


def test_broken_yaml_is_reported(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "assertions/领域A/前缀-坏.md",
          ASSERTION.format(name="x", owners='\n  - "[[领域A]]"').replace('title: "x"', "title: a: b: c"))

    assert any("YAML" in text for text in issues(lint.run(wiki), "contract"))


def test_missing_required_section_fails(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "assertions/领域A/前缀-缺节.md",
          ASSERTION.format(name="前缀-缺节", owners='\n  - "[[领域A]]"').replace("## 条件\n", ""))

    assert any("缺强制节: ## 条件" in text for text in issues(lint.run(wiki), "contract"))


def test_assertion_folder_does_not_matter(tmp_path):
    wiki = vault(tmp_path, members=(MEMBER, ("前缀-乙", "链A／扩展", "raw/digest/领域A/src.md", "依据")))
    for folder, name, owners in (("_inbox/", "前缀-乙", '\n  - "[[领域A]]"'), ("别的目录/", "前缀-丙", " []"), ("", "前缀-丁", " []")):
        write(wiki, f"assertions/{folder}{name}.md", ASSERTION.format(name=name, owners=owners))

    result = lint.run(wiki)

    assert result["checks"]["belongs"]["status"] == "pass", result["checks"]["belongs"]
    assert result["checks"]["inbox"]["count"] == 2


def test_assertion_must_be_in_member_table_wherever_it_is(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "assertions/_inbox/前缀-冒名.md", ASSERTION.format(name="前缀-冒名", owners='\n  - "[[领域A]]"'))

    assert any("不在其成员表" in text for text in issues(lint.run(wiki), "belongs"))


POINTERS = "增量库/投资/assertions/指针表.csv"


def pointers(wiki, *rows):
    write_csv_table(to_pool(wiki).parent / POINTERS, POINTER_COLUMNS, [dict(zip(POINTER_COLUMNS, r)) for r in rows])


def test_pointer_table_passes_and_gets_maps_filled(tmp_path):
    wiki = vault(tmp_path)
    pointers(wiki, ("前缀-甲", "估值", "准", ""), ("前缀-甲", "买卖", "拿不准", ""), ("前缀-新", "估值", "拿不准", "早就不在的图"))
    write(tmp_path, "论断库/assertions/前缀-新.md", ASSERTION.format(name="前缀-新", owners=" []"))
    assert any("“图”列" in text for text in issues(lint.run(wiki), "props"))

    finish(wiki)

    assert (tmp_path / POINTERS).read_text(encoding="utf-8").splitlines()[1:] == [
        "前缀-甲,估值,准,领域A", "前缀-甲,买卖,拿不准,领域A", "前缀-新,估值,拿不准,"]
    checks = lint.run(wiki)["checks"]
    assert checks["belongs"]["status"] == "pass" and checks["props"]["status"] == "pass"


def test_pointer_table_reports_broken_duplicate_and_odd_rows(tmp_path):
    wiki = vault(tmp_path)
    pointers(wiki, ("前缀-甲", "估值", "准", "领域A"), ("前缀-甲", "估值", "准", "领域A"), ("前缀-删掉了", "估值", "也许", ""))

    found = issues(lint.run(wiki), "belongs")

    assert lint.run(wiki)["checks"]["belongs"]["status"] == "fail"
    assert any("找不到页面: 前缀-删掉了" in t for t in found)
    assert any("“估值”一段里重复 2 行: 前缀-甲" in t for t in found) and any("也许" in t for t in found)


def test_unreadable_pointer_table_is_reported_not_rewritten(tmp_path):
    wiki = vault(tmp_path)
    write(to_pool(wiki).parent, POINTERS, "断言,段\n前缀-甲,估值\n")
    finish(wiki)

    assert (tmp_path / POINTERS).read_text(encoding="utf-8") == "断言,段\n前缀-甲,估值\n"
    assert any("列名应为" in t for t in issues(lint.run(wiki), "belongs"))


def test_index_lists_members_by_map_and_the_rest_together(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "assertions/_inbox/index.md", "旧目录\n")
    write(wiki, "assertions/前缀-两图.md", ASSERTION.format(name="前缀-两图", owners='\n  - "[[领域A]]"\n  - "[[领域B]]"'))
    write(wiki, "assertions/前缀-新.md", ASSERTION.format(name="前缀-新", owners=" []"))

    output = build_index.render(wiki)

    assert "[[前缀-两图]]" in output["assertions/领域A/index.md"] and "[[前缀-甲]]" in output["assertions/领域A/index.md"]
    assert "[[前缀-两图]]" in output["assertions/领域B/index.md"]
    assert "[[前缀-新]]" in output["assertions/index.md"] and "[[前缀-甲]]" not in output["assertions/index.md"]
    assert "其中还没进图 1 篇" in output["index.md"] and "在两张以上图里的断言 1 篇" in output["index.md"]
    assert build_index.stale_files(wiki, output) == ["assertions/_inbox/index.md"]


def test_stale_index_is_reported_and_rebuilt(tmp_path):
    wiki = vault(tmp_path)

    assert lint.run(wiki)["checks"]["index"]["status"] == "warn"


def test_invalid_log_date_fails(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "log.md", "## 2026-99-99\n\n* **Ingest**: x\n")

    assert lint.run(wiki)["checks"]["log"]["status"] == "fail"


def test_root_index_points_new_agents_to_domains(tmp_path):
    output = build_index.render(vault(tmp_path))

    assert "[[领域A]] - 领域A要解释什么？（断言 1 篇）" in output["index.md"]
    assert "摄入 前缀-甲" in output["index.md"]
    assert "* [[前缀-甲]] - 这是论断。" in output["assertions/领域A/index.md"]


def test_sub_index_keeps_conditions_and_marks_multi_source(tmp_path):
    wiki = vault(tmp_path)
    long_claim = "前半句。" + "条件" * 30 + "结束。"
    text = ASSERTION.format(name="前缀-多源", owners=" []").replace("**这是论断。** [[某概念]]", long_claim)
    write(wiki, "assertions/_inbox/前缀-多源.md", text.replace('  - "[[src.md]]"', '  - "[[src.md]]"\n  - "[[b.md]]"'))

    line = build_index.render(wiki)["assertions/index.md"].splitlines()[-1]

    assert "结束。" in line
    assert line.endswith("（2 个来源）")


def test_root_index_lists_digests_not_yet_ingested(tmp_path):
    wiki = vault(tmp_path)
    write(tmp_path, "raw/digest/_inbox/还没摄入.md", "x")

    assert "尚未摄入的整理稿 1 份：还没摄入" in build_index.render(wiki)["index.md"]


def test_concept_directory_follows_belongs_to(tmp_path):
    wiki = vault(tmp_path)
    page = '---\ntitle: "某卡"\ntype: concept\nsources:\n  - "[[src.md]]"\nbelongs_to:\n  - "[[领域A]]"\nlast_updated: 2026-11-08\n---\n\n# 某卡\n'
    write(wiki, "concepts/错的目录/某卡.md", page)

    assert any("不一致" in text for text in issues(lint.run(wiki), "belongs"))


def test_parser_handles_project_frontmatter():
    parsed = parse_frontmatter('---\ntitle: "a: b"\nbelongs_to: []\nsources:\n  - "[[x.md]]"\nflag: false\n---\nbody')

    assert parsed.errors == []
    assert parsed.fields == {"title": "a: b", "belongs_to": [], "sources": ["[[x.md]]"], "flag": False}
    assert parsed.body == "body"


def test_parser_flags_unquoted_wikilink_items():
    parsed = parse_frontmatter("---\nsources:\n  - [[x.md]]\n---\n")

    assert parsed.unquoted == ["sources: [[x.md]]"]


def test_legacy_assertion_structure_stays_valid(tmp_path):
    wiki = vault(tmp_path)
    write(wiki, "assertions/_inbox/前缀-旧.md",
          '---\ntitle: "前缀-旧"\ntype: assertion\nsources:\n  - "[[src.md]]"\nbelongs_to: []\nlast_updated: 2026-11-08\n---\n\n'
          "## 核心论断\n\n旧论断。\n\n## 逻辑推导\n\n推导。\n\n## 适用边界\n\n边界。\n")

    assert lint.run(wiki)["checks"]["contract"]["status"] == "pass"
    assert "前缀-旧]] - 旧论断。" in build_index.render(wiki)["assertions/index.md"]


def test_handwritten_member_table_fails(tmp_path):
    wiki = vault(tmp_path, legacy=True)
    page = wiki / "overviews/领域A.md"
    page.write_text(page.read_text(encoding="utf-8").replace(
        "成员见同名 CSV。", "| 断言 | 链与角色 | 来源整理稿 | 归因依据 |\n|---|---|---|---|\n| [[前缀-甲]] | 链A／核心 | x | y |"),
        encoding="utf-8")

    result = lint.run(wiki)

    assert any("手写表格" in text for text in issues(result, "contract"))
    assert result["overall"] == "fail"


def test_missing_or_broken_member_csv_fails(tmp_path):
    wiki = vault(tmp_path)
    csv_path = wiki / "overviews/领域A.csv"
    csv_path.unlink()
    assert any("找不到 领域A.csv" in text for text in issues(lint.run(wiki), "contract"))

    csv_path.write_bytes("﻿断言,链与角色,来源,归因依据\n前缀-甲,链A／核心,x,依据,多出来的一格\n".encode("utf-8"))
    found = issues(lint.run(wiki), "contract")
    assert any("BOM" in text for text in found) and any("第 2 行有 5 列" in text for text in found)


def test_member_csv_drives_belongs_and_digest_path_checks(tmp_path):
    wiki = vault(tmp_path, members=[MEMBER, ("前缀-甲", "链A／扩展", "raw/digest/领域A/没有.md", "重复")])
    for rel, content in build_index.render(wiki).items():
        write(wiki, rel, content)

    result = lint.run(wiki)

    assert any("出现了不止一次" in text for text in issues(result, "contract"))
    assert any("raw/digest/领域A/没有.md" in text for text in issues(result, "links"))
    assert issues(result, "belongs") == []


def test_ref_strips_alias_and_anchor_only_inside_wikilink():
    assert ref('"[[前缀-甲#依据|甲]]"') == "前缀-甲"
    assert ref("raw/sources/受访者甲｜某播客 #4_原文.md") == "raw/sources/受访者甲｜某播客 #4_原文.md"
    assert ref("[bert] 02 注意力.md") == "[bert] 02 注意力.md"


def test_digest_paths_keep_spaces_commas_and_semicolons_in_file_names():
    cell = "raw/digest/social relationship/单篇/无效社交，会把你吃干抹净.md；raw/digest/甲/a；b 1080P 高清.md"
    assert digest_paths(cell) == (["raw/digest/social relationship/单篇/无效社交，会把你吃干抹净.md",
                                   "raw/digest/甲/a；b 1080P 高清.md"], [])
    assert digest_paths("raw/digest/a.md、raw/digest/b.md<br>raw/digest/c.md") == (
        ["raw/digest/a.md", "raw/digest/b.md", "raw/digest/c.md"], ["、", "<br>"])


def test_member_csv_source_paths_with_spaces_are_checked_and_separators_are_yellow(tmp_path):
    present = "raw/digest/领域A/src.md"
    missing = "raw/digest/social relationship/单篇/没有，这份.md"
    wiki = vault(tmp_path, members=[("前缀-甲", "链A／核心", f"{present}、{missing}", "依据")])
    finish(wiki)

    result = lint.run(wiki)
    found = issues(result, "links")

    assert any(missing in text for text in found)
    assert any("没有只用 `；` 隔开" in text and "前缀-甲" in text for text in found)
    assert {i["level"] for i in result["checks"]["links"]["issues"]} == {"warn"}


def test_member_missing_from_csv_is_flagged(tmp_path):
    wiki = vault(tmp_path, members=[])
    found = issues(lint.run(wiki), "belongs")
    assert any("声称属于 领域A，但不在其成员表" in text for text in found)


def test_old_overview_section_order_is_yellow_not_red(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    answer = "## 对核心追问的回答\n\n回答。\n\n"
    page.write_text(text.replace(answer, "").replace("## 未关闭问题", answer + "## 未关闭问题"), encoding="utf-8")

    result = lint.run(wiki)

    found = [i for i in result["checks"]["contract"]["issues"] if "节序" in i["issue"]]
    assert found and all(i["level"] == "warn" for i in found)
    assert "节序不同的旧图" in found[0]["issue"]


def test_lesson_comes_after_answer_and_looking_back_comes_after_chains(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    order_issues = lambda: [t for t in issues(lint.run(wiki), "contract") if "节序" in t]
    lesson, back = "## 入门：拿甲走一遍\n\n### 第一步　甲是什么（链一）\n\n说甲。\n\n", "## 合起来看\n\n### 涌现\n\n暂无\n\n---\n\n"

    page.write_text(text.replace("## 逻辑总览图", lesson + "## 逻辑总览图").replace("## 未关闭问题", back + "## 未关闭问题"),
                    encoding="utf-8")
    assert order_issues() == []

    page.write_text(text.replace("## 逻辑总览图", back + "## 逻辑总览图").replace("## 未关闭问题", lesson + "## 未关闭问题"),
                    encoding="utf-8")
    found = order_issues()
    assert len(found) == 1 and "对核心追问的回答、入门、逻辑总览图、逻辑链、合起来看、未关闭问题" in found[0]


def footnote_issues(wiki):
    return [t for t in issues(lint.run(wiki), "contract") if "脚注" in t]


def test_overview_claim_footnotes_sit_at_page_end(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("说明。", "说明。[^a1]") + "\n[^a1]: [[前缀-甲]]\n", encoding="utf-8")
    assert footnote_issues(wiki) == []

    # 已有的图把定义放在所在逻辑链一节的末尾，也不报
    page.write_text(text.replace("说明。", "说明。[^a1]\n\n[^a1]: [[前缀-甲]]"), encoding="utf-8")
    assert footnote_issues(wiki) == []

    # 带着成员表节的老页面，页尾的定义同样不报
    page.write_text(text.replace("说明。", "说明。[^a1]") + LEGACY_MEMBERS
                    + "\n[^a1]: [[前缀-甲]]\n", encoding="utf-8")
    assert footnote_issues(wiki) == []


def test_overview_footnotes_pair_up_and_misplaced_ones_are_yellow(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    bad = text.replace("说明。", "说明。[^a1][^a2]").replace("主轴。", "主轴。\n\n[^a1]: [[前缀-甲]]\n\n后文。")
    page.write_text(bad + "\n[^a3]: [[前缀-甲]]\n", encoding="utf-8")
    found = footnote_issues(wiki)

    assert any("[^a2] 没有定义" in t for t in found)
    assert any("[^a3] 没有被引用" in t for t in found)
    assert any("[^a1] 在「地图说明」一节里" in t for t in found)
    assert not any("[^a3] 在" in t for t in found)


def test_last_section_excludes_page_end_footnotes():
    body = "## 相邻但出界\n\n| [[乙]] | 原因 | 别图 |\n\n[^a1]: [[甲]]\n[^a2]: [[丙]]\n    续行\n"

    assert "[[甲]]" not in section(body, "相邻但出界") and "[[乙]]" in section(body, "相邻但出界")
    assert section("## 依据\n\n- 一项\n  - 缩进的子项\n", "依据").endswith("缩进的子项\n")


def test_overview_source_footnotes_are_page_wide(tmp_path):
    wiki = vault(tmp_path)
    page = wiki / "overviews/领域A.md"
    text = page.read_text(encoding="utf-8")
    page.write_text(text.replace("说明。", "说明。[^S1][^S9]") + "\n[^S1]: `raw/digest/甲.md`，全文。\n[^S2]: [[乙[回信选].md|S2]]；完整路径：`raw/digest/乙[回信选].md`。\n", encoding="utf-8")
    found = [t for t in issues(lint.run(wiki), "contract") if "脚注" in t]

    assert found == ["脚注 [^S9] 没有定义"]


FIX_RECORD = """
## 修正记录

- 2026-11-20 · 论断、条件
  - 之前：论断：**这是论断。** 条件：条件。
  - 理由：用户：“这条说得太满，只在甲情况下成立”
  - 现在：论断：甲情况下这是论断。条件：
    - 前提：甲情况。
- 2026-12-01 · 依据
  - 之前：依据。
  - 理由：素材：[[src.md]] 第三段给了反例；矛盾：[[前缀-甲]] 在同一条件下结论相反
  - 现在：新依据。
"""


def fix_record_page(wiki, record, updated="2026-12-01", name="前缀-改过"):
    text = ASSERTION.format(name=name, owners=" []").replace("last_updated: 2026-11-08", f"last_updated: {updated}")
    write(wiki, f"assertions/_inbox/{name}.md", text + record)
    return [i for i in issues(lint.run(wiki), "contract") if "修正" in i]


def test_assertion_with_and_without_fix_record_both_pass(tmp_path):
    wiki = vault(tmp_path)

    assert fix_record_page(wiki, FIX_RECORD) == []
    assert lint.run(wiki)["checks"]["contract"]["status"] == "pass"      # 没有这一节的 前缀-甲 照常通过

    legacy = ('---\ntitle: "前缀-旧"\ntype: assertion\nsources:\n  - "[[src.md]]"\nbelongs_to: []\nlast_updated: 2026-12-02\n---\n\n'
              "## 核心论断\n\n旧论断。\n\n## 逻辑推导\n\n推导。\n\n## 适用边界\n\n边界。\n"
              "\n## 修正记录\n\n- 2026-12-02 · 核心论断\n  - 之前：更旧的论断。\n  - 理由：用户：“不对”\n  - 现在：旧论断。\n")
    write(wiki, "assertions/_inbox/前缀-旧.md", legacy)
    assert lint.run(wiki)["checks"]["contract"]["status"] == "pass"


def test_malformed_fix_record_is_yellow_not_red(tmp_path):
    wiki = vault(tmp_path)

    found = fix_record_page(wiki, "\n## 修正记录\n\n- 改了论断\n  - 之前：甲。\n"
                                  "- 2026-12-01 · 论断、结论\n  - 之前：甲。\n  - 现在：乙。\n"
                                  "- 2026-11-20 · 对手\n  - 之前：甲。\n  - 理由：用户：“不对”\n  - 现在：乙。\n")
    assert any("要以 `- YYYY-MM-DD · 节名` 开头：改了论断" in i for i in found)
    assert any("2026-12-01 这条点名的不是论断的节：结论" in i for i in found)
    assert any("2026-12-01 这条缺 理由" in i for i in found)
    assert any("按日期从早到晚排" in i for i in found)
    assert lint.run(wiki)["checks"]["contract"]["status"] == "warn"

    assert any("里没有条目" in i for i in fix_record_page(wiki, "\n## 修正记录\n\n改过。\n"))


def test_fix_record_must_be_last_section_and_not_newer_than_last_updated(tmp_path):
    wiki = vault(tmp_path)

    found = fix_record_page(wiki, FIX_RECORD + "\n## 关联断言\n\n- `前提` — [[前缀-甲]]，因为：依赖\n", updated="2026-11-25")
    assert any("修正记录 应是页面最后一节" in i for i in found)
    assert any("last_updated（2026-11-25）早于最近一次修正（2026-12-01）" in i for i in found)


CONCEPT = """---
title: "概念甲"
type: concept
sources:
  - "[[src.md]]"
belongs_to:
  - "[[领域A]]"
last_updated: 2026-11-08
---

## 定义与起源

定义。

## 核心要义

要义。

## 实践应用

应用。

## 常见误区

误区。

## 出处

出处。

## 关联连接

[[前缀-甲]]、[[领域A]]
"""


def library_vault(tmp_path):
    """总库：论断和整理稿在 论断库/，图和概念卡在文件夹库「增量库/投资」。"""
    wiki = to_pool(vault(tmp_path))
    write(tmp_path, "论断库/assertions/前缀-散.md", ASSERTION.format(name="前缀-散", owners=" []"))
    write(tmp_path, "增量库/投资/concepts/领域A/概念甲.md", CONCEPT)
    return wiki


def test_pool_passes_and_library_gets_its_own_index(tmp_path):
    wiki = library_vault(tmp_path)
    finish(wiki)

    result = lint.run(wiki)
    assert not [i for c in result["checks"].values() for i in c["issues"] if i["level"] == "fail"], result["checks"]
    assert result["checks"]["log"]["issues"] == [] and "* 2026-11-08" in read_text(tmp_path, "index.md")
    root, own = (read_text(tmp_path, p) for p in ("index.md", "增量库/投资/index.md"))
    assert "[增量库/投资](增量库/投资/index.md) - 一笔钱怎么投？（图 1 张：领域A）" in root
    assert "# 领域" not in root and "论断库]" not in root
    assert "[还没进图的断言](论断库/assertions/index.md) - 1 篇" in root
    assert "断言 2 篇，其中还没进图 1 篇" in root and "Overview 1 张，概念卡 1 张" in root
    assert "[[领域A]]" in own and "[断言目录](assertions/领域A/index.md)" in own
    assert "[概念目录](concepts/领域A/index.md)" in own and "[frame](frame.md)" in own
    assert "前缀-甲" in read_text(tmp_path, "增量库/投资/assertions/领域A/index.md")
    assert "前缀-散" in read_text(tmp_path, "论断库/assertions/index.md")
    assert build_index.stale_files(wiki, build_index.render(wiki)) == []


def test_pool_gives_the_same_result_from_wiki_or_root(tmp_path):
    wiki = library_vault(tmp_path)
    finish(wiki)

    assert build_index.render(wiki) == build_index.render(tmp_path)
    assert lint.run(wiki)["pages"] == lint.run(tmp_path)["pages"] == 4


def test_moving_into_pool_leaves_old_listing_stale(tmp_path):
    wiki = vault(tmp_path)
    finish(wiki)
    to_pool(wiki)

    assert build_index.stale_files(wiki, build_index.render(wiki)) == ["论断库/assertions/领域A/index.md"]


def test_assertion_and_stray_concept_outside_their_place_fail(tmp_path):
    wiki = library_vault(tmp_path)
    write(tmp_path, "增量库/投资/assertions/前缀-乙.md", ASSERTION.format(name="前缀-乙", owners=" []"))
    (tmp_path / "主干库/某人/concepts").mkdir(parents=True)
    (tmp_path / "增量库/投资/concepts/领域A").rename(tmp_path / "主干库/某人/concepts/领域A")

    result = lint.run(wiki)

    assert any("论断只放在 论断库/assertions/，文件夹库里只放指针" in t for t in issues(result, "contract"))
    assert any("没有和 领域A 那张图放在同一个文件夹库" in t for t in issues(result, "belongs"))


def test_pool_digest_paths_are_read_from_member_csv():
    assert digest_paths("论断库/digest/甲/一.md；论断库/digest/乙/二，三.md") == (
        ["论断库/digest/甲/一.md", "论断库/digest/乙/二，三.md"], [])


def test_pool_without_wiki_folder_runs_from_command_line(tmp_path, monkeypatch):
    """总库没有 wiki/ 文件夹：命令行照常跑，默认的 库根/wiki 落到库根目录。"""
    import json
    import shutil
    wiki = library_vault(tmp_path)
    finish(wiki)
    shutil.rmtree(wiki)
    monkeypatch.setattr(sys, "argv", ["lint.py", str(wiki), "--json", str(tmp_path / "out.json")])
    lint.main()
    assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))["pages"] == 4
