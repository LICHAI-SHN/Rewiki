"""digest_meta.py：整理稿的作者、系列、发布日期字段的核对、回填，和按它们归位。"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import digest_meta  # noqa: E402
from test_pipeline_prep import write  # noqa: E402
from wikilib import parse_frontmatter, read  # noqa: E402


def digest(root, name, raw, extra="", newline="\n"):
    text = (f'---\ntitle: "x"\ntype: digest\nsource: "[[{raw}|{Path(raw).name}]]"\nraw_path: "{raw}"\n{extra}'
            f'last_updated: 2026-11-24\n---\n\n正文\n')
    path = root / "raw/digest/_inbox" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return path


def test_infer_series_and_date_from_source_name_or_head(tmp_path):
    raw = "raw/sources/2025/04/[某系列][02] 第二讲_2025-04-24_BV1X.md"
    write(tmp_path, raw, "标题\n")
    assert digest_meta.infer(tmp_path, {"raw_path": raw}) == {"series": "某系列", "published": "2025-04-24"}
    write(tmp_path, "raw/sources/访谈.md", "访谈标题\n2024年3月5日\n\n正文\n")
    assert digest_meta.infer(tmp_path, {"raw_path": "raw/sources/访谈.md"}) == {"published": "2024-03-05"}
    write(tmp_path, "raw/sources/无日期.md", "标题\n正文\n")
    assert digest_meta.infer(tmp_path, {"raw_path": "raw/sources/无日期.md"}) == {}
    write(tmp_path, "raw/sources/转写.md", "标题\n2026年08月02日 16:37\n发言人 00:03\n")
    assert digest_meta.infer(tmp_path, {"raw_path": "raw/sources/转写.md"}) == {}  # 带时刻的是转写时间


def test_infer_date_in_brackets_and_chinese_numerals(tmp_path):
    cases = {"（一九二五年十二月一日）  ": "1925-12-01", "(1949年10月1日)": "1949-10-01",
             "（一九四○年二月七日）": "1940-02-07", "（一九三七年八月二十五日）": "1937-08-25",
             "（一九五〇年六月三十日）": "1950-06-30"}
    for i, (line, want) in enumerate(cases.items()):
        write(tmp_path, f"raw/sources/{i}.md", f"标题\n\n{line}\n\n正文\n")
        assert digest_meta.infer(tmp_path, {"raw_path": f"raw/sources/{i}.md"}) == {"published": want}
    for i, line in enumerate(["（一九二七年三月）", "（一九五五年九月、十二月）", "（一九三七年八月二十五日）讲话"]):
        write(tmp_path, f"raw/sources/n{i}.md", f"标题\n{line}\n")
        assert digest_meta.infer(tmp_path, {"raw_path": f"raw/sources/n{i}.md"}) == {}  # 只到月、两个日期、带别的字


def test_fill_with_fixed_author_series_and_field_limit(tmp_path):
    raw = "raw/sources/P01 早期历史_2026-08-02.md"
    write(tmp_path, raw, "x\n")
    a = digest(tmp_path, "P01-早期历史.md", raw)
    plan = digest_meta.fill(tmp_path, author="Crash Course", series="入门40讲", fields=["author", "series"], apply=True)
    assert plan["planned"] == [{"digest": "raw/digest/_inbox/P01-早期历史.md", "author": "Crash Course", "series": "入门40讲"}]
    f = parse_frontmatter(read(a)).fields
    assert (f["author"], f["series"], f.get("published")) == ("Crash Course", "入门40讲", None)  # 文件名里的日期没补


def test_fill_adds_only_missing_fields_and_keeps_crlf(tmp_path):
    raw = "raw/sources/[某系列][02] GRPO_2025-04-24_BV1.md"
    write(tmp_path, raw, "x\n")
    a = digest(tmp_path, "作者乙-021-GRPO.md", raw, newline="\r\n")
    b = digest(tmp_path, "作者甲-001-已填.md", raw, extra='author: "作者甲"\nseries: "别的系列"\n')
    plan = digest_meta.fill(tmp_path, author_prefix=True)
    assert [p["digest"].rsplit("/", 1)[-1] for p in plan["planned"]] == ["作者乙-021-GRPO.md", "作者甲-001-已填.md"]
    assert b"author" not in a.read_bytes()  # 预览不写
    digest_meta.fill(tmp_path, author_prefix=True, apply=True)
    fa = parse_frontmatter(read(a)).fields
    assert (fa["author"], fa["series"], fa["published"]) == ("作者乙", "某系列", "2025-04-24")
    assert b"\r\nlast_updated:" in a.read_bytes() and b"\n\n" not in a.read_bytes().replace(b"\r\n", b"")
    fb = parse_frontmatter(read(b)).fields
    assert (fb["author"], fb["series"], fb["published"]) == ("作者甲", "别的系列", "2025-04-24")  # 已有的不改
    assert digest_meta.fill(tmp_path, author_prefix=True)["planned"] == []


def test_author_prefix_skips_numbered_names(tmp_path):
    write(tmp_path, "raw/sources/012-某篇.md", "x\n")
    digest(tmp_path, "012-某篇.md", "raw/sources/012-某篇.md")
    assert digest_meta.fill(tmp_path, author_prefix=True)["planned"] == []


def test_check_reports_missing_and_mismatch(tmp_path):
    raw = "raw/sources/[veRL] 接线_2025-03-01_BV.md"
    write(tmp_path, raw, "x\n")
    digest(tmp_path, "a.md", raw, extra='author: "作者乙"\nseries: "veRL"\npublished: 2025-03-02\n')
    digest(tmp_path, "b.md", raw)
    out = digest_meta.check(tmp_path)
    assert out["digests"] == 2
    assert out["mismatches"] == [{"digest": "raw/digest/_inbox/a.md", "field": "published",
                                  "have": "2025-03-02", "from_source": "2025-03-01"}]
    assert out["missing_author"] == ["raw/digest/_inbox/b.md"] and out["missing_published"] == ["raw/digest/_inbox/b.md"]


BODY = "\n## 核心洞察\n\nx\n\n## 目录\n\n- [[#1. 一]]\n\n---\n\n## 1. 一\n\nx\n\n---\n\n## 核心结论\n\n1. x\n"


def finished(root, name, raw, extra=""):
    """一份写完的整理稿：frontmatter 齐，固定节都在。"""
    path = digest(root, name, raw, extra)
    path.write_bytes(path.read_bytes() + BODY.encode("utf-8"))
    return path


def test_check_files_reports_only_named_digests_in_plain_lines(tmp_path):
    raw = "raw/sources/[veRL] 接线_2025-03-01_BV.md"
    write(tmp_path, raw, "x\n")
    finished(tmp_path, "好.md", raw, extra='author: "作者乙"\nseries: "veRL"\npublished: 2025-03-01\n')
    finished(tmp_path, "错日期.md", raw, extra='series: "veRL"\npublished: 2025-03-02\n')
    digest(tmp_path, "别的.md", raw, extra="published: 2025-03-09\n")      # 没点名，不报
    lines, ok = digest_meta.check_files(tmp_path, ["raw/digest/_inbox/好.md"])
    assert (lines, ok) == (["raw/digest/_inbox/好.md：通过"], True)
    lines, ok = digest_meta.check_files(tmp_path, ["raw/digest/_inbox/好.md", str(tmp_path / "raw/digest/_inbox/错日期.md")])
    assert not ok and lines == [
        "raw/digest/_inbox/好.md：通过",
        "raw/digest/_inbox/错日期.md：要补",
        "  published 写的是 2025-03-02，按原稿应是 2025-03-01",
        "  没填：author（原稿里认不出就不填）",
    ]


def test_check_files_flags_unfinished_digest_and_missing_file(tmp_path):
    write(tmp_path, "raw/sources/a.md", "x\n")
    # 只写了 frontmatter 和开头：固定节不全，不算写完
    path = digest(tmp_path, "半截.md", "raw/sources/a.md", extra='author: "作者乙"\npublished: 2025-01-01\n')
    path.write_bytes(path.read_bytes() + "\n## 核心洞察\n\nx\n".encode("utf-8"))
    digest(tmp_path, "断链.md", "raw/sources/没有.md")
    write(tmp_path, "raw/digest/_inbox/笔记.md", "随手记\n")
    lines, ok = digest_meta.check_files(tmp_path, [f"raw/digest/_inbox/{n}.md" for n in ("半截", "断链", "笔记", "不存在")])
    assert not ok
    assert lines[:2] == ["raw/digest/_inbox/半截.md：要补", "  缺节：目录、核心结论"]
    assert "  raw_path 指的原稿不存在：raw/sources/没有.md" in lines
    assert lines[-3:] == ["raw/digest/_inbox/笔记.md：要补", "  frontmatter 的 type 不是 digest",
                          "raw/digest/_inbox/不存在.md：找不到这份整理稿"]
    # 没填作者、日期只列出，不算要补
    finished(tmp_path, "无作者.md", "raw/sources/a.md")
    assert digest_meta.check_files(tmp_path, ["raw/digest/_inbox/无作者.md"]) == (
        ["raw/digest/_inbox/无作者.md：通过", "  没填：author、published（原稿里认不出就不填）"], True)


def test_check_files_wants_the_library_spelling_of_a_series(tmp_path):
    for i, tag in enumerate(["LLM+RL", "LLM+RL", "LLM + RL"]):
        raw = f"raw/sources/[{tag}] 第{i}篇_2025-01-0{i + 1}_BV.md"
        write(tmp_path, raw, "x\n")
        finished(tmp_path, f"第{i}篇.md", raw, extra=f'author: "作者甲"\nseries: "{tag}"\npublished: 2025-01-0{i + 1}\n')
    assert digest_meta.known_values(tmp_path) == {"authors": {"作者甲": 3}, "series": {"LLM+RL": "作者甲"}}
    assert digest_meta.check_files(tmp_path, ["raw/digest/_inbox/第0篇.md"])[1]
    lines, ok = digest_meta.check_files(tmp_path, ["raw/digest/_inbox/第2篇.md"])
    assert not ok and lines[1] == "  series 写的是「LLM + RL」，库里这个系列写作「LLM+RL」，照库里的写"


def run_cli(root, *args):
    script = Path(digest_meta.__file__)
    return subprocess.run([sys.executable, "-X", "utf8", str(script), *args, "--root", str(root)],
                          capture_output=True, text=True, encoding="utf-8")


def test_cli_check_prints_text_for_named_digests_and_json_for_the_library(tmp_path):
    raw = "raw/sources/[veRL] 接线_2025-03-01_BV.md"
    write(tmp_path, raw, "x\n")
    finished(tmp_path, "好.md", raw, extra='author: "作者乙"\nseries: "veRL"\npublished: 2025-03-01\n')
    finished(tmp_path, "错.md", raw, extra='author: "作者乙"\npublished: 2025-03-02\n')
    good = run_cli(tmp_path, "check", "raw/digest/_inbox/好.md")
    assert good.returncode == 0 and good.stdout == "raw/digest/_inbox/好.md：通过\n"
    bad = run_cli(tmp_path, "check", "raw\\digest\\_inbox\\错.md")
    assert bad.returncode == 1 and bad.stdout.splitlines()[0] == "raw/digest/_inbox/错.md：要补"
    # 不点名时照旧查全库、输出 JSON
    whole = run_cli(tmp_path, "check")
    data = json.loads(whole.stdout)
    assert whole.returncode == 1 and data["digests"] == 2
    assert set(data) == {"digests", "missing_author", "missing_published", "mismatches", "series_variants"}
    assert run_cli(tmp_path, "place", "raw/digest/_inbox/好.md").returncode == 2    # 只有 check 可以点名


def test_cli_check_task_reads_the_target_from_a_digest_task(tmp_path):
    raw = "raw/sources/[veRL] 接线_2025-03-01_BV.md"
    write(tmp_path, raw, "x\n")
    task = ".claude/staging/pipeline/digest/group-01.json"
    write(tmp_path, task, json.dumps({"items": [{"source": raw, "target": "raw/digest/_inbox/接线.md"}]}, ensure_ascii=False))
    todo = run_cli(tmp_path, "check", "--task", task)
    assert todo.returncode == 1 and todo.stdout == "raw/digest/_inbox/接线.md：找不到这份整理稿\n"   # 还没写
    finished(tmp_path, "接线.md", raw, extra='author: "作者乙"\nseries: "veRL"\npublished: 2025-03-01\n')
    done = run_cli(tmp_path, "check", "--task", task)
    assert done.returncode == 0 and done.stdout == "raw/digest/_inbox/接线.md：通过\n"
    assert run_cli(tmp_path, "check", "--task", "没有这张.json").returncode == 2


def test_infer_can_skip_reading_the_source(tmp_path):
    write(tmp_path, "raw/sources/[讲座] 访谈.md", "访谈标题\n2024年3月5日\n")
    assert digest_meta.infer(tmp_path, {"raw_path": "raw/sources/[讲座] 访谈.md"}, head=False) == {"series": "讲座"}


def test_series_spelling_unified_to_most_common(tmp_path):
    for i, tag in enumerate(["LLM+RL", "LLM+RL", "LLM + RL"]):
        raw = f"raw/sources/[{tag}] 第{i}篇_2025-01-0{i + 1}_BV.md"
        write(tmp_path, raw, "x\n")
        digest(tmp_path, f"作者甲-00{i}-第{i}篇.md", raw)
    plan = digest_meta.fill(tmp_path)
    assert {p["series"] for p in plan["planned"]} == {"LLM+RL"}
    assert plan["series_unified"] == [["LLM+RL", "LLM + RL"]]
    digest_meta.fill(tmp_path, apply=True)
    out = digest_meta.check(tmp_path)
    assert out["series_variants"] == [] and out["mismatches"] == []  # 写法不同但算同一系列，不报对不上


def placed_vault(root):
    """两份同系列（日期倒着建）、一份单篇、一份缺作者；断言和成员表 CSV 引用它们。"""
    raws = {"b": "raw/sources/[RL] 第二_2025-02-01_BV.md", "a": "raw/sources/[RL] 第一_2025-01-01_BV.md",
            "c": "raw/sources/杂谈_2025-03-01_BV.md", "d": "raw/sources/无名_2025-04-01_BV.md"}
    for raw in raws.values():
        write(root, raw, "x\n")
    digest(root, "作者乙-第二.md", raws["b"], extra='author: "作者乙"\nseries: "RL"\npublished: 2025-02-01\n')
    digest(root, "作者乙-第一.md", raws["a"], extra='author: "作者乙"\nseries: "RL"\npublished: 2025-01-01\n')
    digest(root, "作者乙-杂谈.md", raws["c"], extra='author: "作者乙"\npublished: 2025-03-01\n')
    digest(root, "无名.md", raws["d"])
    write(root, "wiki/assertions/_inbox/作者乙-断言.md",
          '---\ntype: assertion\nsources:\n  - "[[作者乙-第一.md]]"\n  - "[[作者乙-杂谈.md]]"\n---\n\n见 [[作者乙-第二|第二篇]]，'
          '以及 `前作者乙-第一.md` 这种不是引用的写法。\n')
    write(root, "wiki/overviews/图.csv", "断言,链与角色,来源,归因依据\n作者乙-断言,链一／核心,raw/digest/_inbox/作者乙-第一.md；raw/digest/_inbox/作者乙-杂谈.md,x\n")
    write(root, "wiki/log.md", "* **Ingest**: [[作者乙-第一.md]]\n")


def test_place_moves_numbers_and_rewrites_refs(tmp_path):
    placed_vault(tmp_path)
    plan = digest_meta.place(tmp_path)
    assert {m["to"] for m in plan["moves"]} == {"raw/digest/作者乙/RL/01-作者乙-第一.md", "raw/digest/作者乙/RL/02-作者乙-第二.md",
                                                "raw/digest/作者乙/单篇/作者乙-杂谈.md"}
    assert plan["unplaced"] == ["raw/digest/_inbox/无名.md"] and not plan["applied"]
    out = digest_meta.place(tmp_path, apply=True)
    assert out["applied"] and out["pages_updated"] == 2
    page = read(tmp_path / "wiki/assertions/_inbox/作者乙-断言.md")
    assert '"[[01-作者乙-第一.md]]"' in page and '"[[作者乙-杂谈.md]]"' in page and "[[02-作者乙-第二|第二篇]]" in page
    assert "`前作者乙-第一.md`" in page  # 前面紧挨着别的字，不是引用，不改
    csv = read(tmp_path / "wiki/overviews/图.csv")
    assert "raw/digest/作者乙/RL/01-作者乙-第一.md；raw/digest/作者乙/单篇/作者乙-杂谈.md" in csv
    assert read(tmp_path / "wiki/log.md") == "* **Ingest**: [[作者乙-第一.md]]\n"  # log 不改
    assert (tmp_path / "raw/digest/_inbox/无名.md").is_file()
    assert digest_meta.place(tmp_path)["moves"] == []  # 再跑一遍没有要动的


def test_place_renumbers_when_earlier_episode_arrives(tmp_path):
    placed_vault(tmp_path)
    digest_meta.place(tmp_path, apply=True)
    raw = "raw/sources/[RL] 第零_2024-12-01_BV.md"
    write(tmp_path, raw, "x\n")
    digest(tmp_path, "作者乙-第零.md", raw, extra='author: "作者乙"\nseries: "RL"\npublished: 2024-12-01\n')
    digest_meta.place(tmp_path, apply=True)
    folder = sorted(p.name for p in (tmp_path / "raw/digest/作者乙/RL").iterdir())
    assert folder == ["01-作者乙-第零.md", "02-作者乙-第一.md", "03-作者乙-第二.md"]
    assert '"[[02-作者乙-第一.md]]"' in read(tmp_path / "wiki/assertions/_inbox/作者乙-断言.md")


def test_series_order_puts_undated_after_name_neighbour():
    rows = [("1975-03-28", "1974.md", "p74"), (None, "1975.md", "p75"), ("1977-03-21", "1976.md", "p76"),
            (None, "1957-1970.md", "p57"), ("1972-03-13", "1971.md", "p71")]
    assert [b for _, b, _ in digest_meta.series_order(rows)] == ["1957-1970.md", "1971.md", "1974.md", "1975.md", "1976.md"]


def test_place_refuses_duplicate_names(tmp_path):
    placed_vault(tmp_path)
    (tmp_path / "raw/digest/某领域").mkdir(parents=True)
    (tmp_path / "raw/digest/某领域/作者乙-杂谈.md").write_bytes((tmp_path / "raw/digest/_inbox/作者乙-杂谈.md").read_bytes())
    plan = digest_meta.place(tmp_path)
    assert len(plan["problems"]) == 1 and "作者乙-杂谈.md" in plan["problems"][0]
    assert all("杂谈" not in m["to"] for m in plan["moves"])
