"""exam_page.py：题目和汇报数据生成单文件页面。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import exam_page  # noqa: E402

ROUND = {
    "kind": "round",
    "id": "2026-11-09-领域-round-1",
    "title": "领域 · 第 1 轮",
    "questions": [{"id": "Q1", "text": "问题"}],
}
REPORT = {
    "kind": "report",
    "title": "领域 · 结果",
    "ready": [],
    "gaps": [],
    "next": "只做这一件事",
    "relations": [],
}


def test_data_is_embedded_and_cannot_close_the_script_tag():
    html = exam_page.render(dict(ROUND, title="</script><b>注入"))

    assert exam_page.PLACEHOLDER not in html
    assert "</script><b>" not in html
    assert "\\u003c/script>" in html


def test_page_has_no_external_dependencies():
    html = exam_page.render(ROUND)

    assert "http://" not in html
    assert "https://" not in html


def test_writes_html_next_to_json(tmp_path):
    source = tmp_path / "round-1.json"
    source.write_text(json.dumps(ROUND, ensure_ascii=False), encoding="utf-8")

    assert exam_page.main(["exam_page.py", str(source)]) == 0
    assert "领域 · 第 1 轮" in (tmp_path / "round-1.html").read_text(encoding="utf-8")


def test_report_data_is_accepted():
    assert exam_page.problems(REPORT) == []


def test_bad_data_is_rejected(tmp_path, capsys):
    source = tmp_path / "round-1.json"
    source.write_text(json.dumps({"kind": "round", "id": "x", "title": "t", "questions": [{"id": "Q1"}]}), encoding="utf-8")

    assert exam_page.main(["exam_page.py", str(source)]) == 1
    assert "第 1 题缺 id 或 text" in capsys.readouterr().err
    assert not (tmp_path / "round-1.html").exists()


def test_unknown_kind_is_rejected():
    assert exam_page.problems({"kind": "other"}) == ["kind 必须是 round 或 report"]


def snap(i, trap=False, **changes):
    return dict({
        "id": f"S{i}",
        "type": "snap",
        "text": "场景",
        "options": ["对的", "错的甲", "错的乙"],
        "answer": 0,
        "trap": trap,
        "why": "解释",
        "useful": "管用的",
        "lure": "带偏的",
        "source": "wiki/overviews/领域.md:1",
    }, **changes)


def snap_round(*questions):
    return dict(ROUND, questions=list(questions))


def six(traps):
    return snap_round(*[snap(i, trap=i <= traps) for i in range(1, 7)])


def test_snap_and_plain_questions_share_a_round():
    assert exam_page.problems(snap_round(snap(1), {"id": "Q1", "text": "问题"})) == []


def test_unknown_question_type_is_rejected():
    assert exam_page.problems(snap_round(snap(1, type="quiz"))) == ["第 1 题的 type 只能是 snap"]


def test_snap_needs_two_to_four_options():
    for options in (["一"], ["一", "二", "三", "四", "五"], ["一", " "], None):
        assert exam_page.problems(snap_round(snap(1, options=options))) == ["第 1 题要有 2 到 4 个选项"]
    assert exam_page.problems(snap_round(snap(1, options=["一", "一"]))) == ["第 1 题的选项有重复"]


def test_snap_answer_must_point_at_an_option():
    for answer in (3, -1, True, "0", None):
        errors = exam_page.problems(snap_round(snap(1, answer=answer)))
        assert errors == ["第 1 题的 answer 要写正确选项排第几个，从 0 数起"]


def test_snap_needs_explanation_and_source():
    assert exam_page.problems(snap_round(snap(1, why="", useful=" ", source=None))) == [
        "第 1 题缺 why", "第 1 题缺 useful", "第 1 题缺 source",
    ]


def test_snap_trap_is_stated_and_names_its_lure():
    assert exam_page.problems(snap_round(snap(1, trap=None))) == ["第 1 题的 trap 要写 true 或 false"]
    assert exam_page.problems(snap_round(snap(1, trap=True, lure=""))) == ["第 1 题第一反应会错，缺 lure"]
    assert exam_page.problems(snap_round(snap(1, trap=False, lure=""))) == []


def test_about_half_of_the_snaps_are_traps():
    for traps in (2, 3, 4):
        assert exam_page.problems(six(traps)) == []
    for traps in (0, 1, 5, 6):
        assert exam_page.problems(six(traps)) == [f"第一反应会错的题要占一半左右，现在 6 道里有 {traps} 道"]
    assert exam_page.problems(snap_round(snap(1), snap(2), snap(3))) == []


def test_shuffle_keeps_the_answer_and_spreads_its_position():
    data = six(3)
    mixed = exam_page.shuffle_snaps(data)["questions"]

    assert [q["options"][q["answer"]] for q in mixed] == ["对的"] * 6
    assert all(sorted(q["options"]) == sorted(["对的", "错的甲", "错的乙"]) for q in mixed)
    assert sorted(q["answer"] for q in mixed) == [0, 0, 1, 1, 2, 2]
    assert [q["answer"] for q in data["questions"]] == [0] * 6


def test_shuffle_is_the_same_every_time():
    assert exam_page.shuffle_snaps(six(3)) == exam_page.shuffle_snaps(six(3))


def test_page_embeds_the_shuffled_options():
    html = exam_page.render(six(3))
    payload = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]

    assert json.loads(payload) == exam_page.shuffle_snaps(six(3))


def test_fast_answer_is_limited_to_twenty_seconds():
    assert "const SNAP_SECONDS = 20;" in exam_page.render(six(3))
