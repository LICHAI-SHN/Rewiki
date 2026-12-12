"""Exam Skill 的轮次约定：一轮的定义、默认和上限、五轮顺序、提前结束、不用 Team。

检查的是 exam SKILL「轮次」一节的现行写法。改写这一节时同步改这里，但约定本身不能丢。
"""

import re
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills" / "exam" / "SKILL.md"
TEXT = SKILL.read_text(encoding="utf-8")


def rounds_section():
    match = re.search(r"^## 轮次\s*$(.*?)(?=^## )", TEXT, re.S | re.M)
    assert match, "exam SKILL 缺「## 轮次」节"
    return match.group(1)


def test_round_definition_and_budget():
    section = rounds_section()
    assert "一轮是模型一次给出本阶段全部问题，用户一次回答" in section
    assert "默认 3 轮内完成，最多 5 轮" in section
    assert "不逐题追问" in section


def test_five_rounds_in_order():
    rows = re.findall(r"^\|\s*(\d)\s*\|\s*([^|]+?)\s*\|", rounds_section(), re.M)
    assert [n for n, _ in rows] == ["1", "2", "3", "4", "5"]
    names = [name for _, name in rows]
    assert names[0] == "基础问答"
    assert "深入问答" in names[1]
    assert "Gap" in names[2] and "裁决" in names[2]
    assert "变式" in names[3]
    assert "收束" in names[4]


def test_no_forced_redraft_and_early_stop():
    section = rounds_section()
    assert "用户跳过、拒绝重写或要求看答案时，记录下来继续，不追问" in section
    assert "用户没要求就不强迫重答" in section
    assert "流程完成或用户喊停就提前结束" in section


def test_exam_runs_without_team_roles():
    for role in ("Lead", "Worker", "Reviewer", "--team", "Workflow Team"):
        assert role not in TEXT
