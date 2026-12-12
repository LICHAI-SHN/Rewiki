"""csv_view.py：把提案的 CSV 打成 Markdown 表。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import csv_view  # noqa: E402
from wikilib import PLACEMENT_COLUMNS, write_csv_table  # noqa: E402

ROWS = [("甲", "领域A", "核心", ""), ("乙", "领域B", "扩展", "和 A|B 都沾边"), ("丙", "领域A", "待定", "")]


def placement(tmp_path):
    path = tmp_path / "placement.csv"
    write_csv_table(path, PLACEMENT_COLUMNS, [dict(zip(PLACEMENT_COLUMNS, r)) for r in ROWS])
    return path


def test_count_groups_in_first_seen_order_and_adds_total(tmp_path, capsys):
    assert csv_view.main([str(placement(tmp_path)), "--count", "候选"]) == 0

    assert capsys.readouterr().out.splitlines() == [
        "| 候选 | 条数 |", "|---|---|", "| 领域A | 2 |", "| 领域B | 1 |", "| **合计** | **3** |"]


def test_where_nonempty_lists_chosen_columns_and_escapes_pipes(tmp_path, capsys):
    assert csv_view.main([str(placement(tmp_path)), "--where", "理由", "--cols", "断言", "理由"]) == 0

    assert capsys.readouterr().out.splitlines() == ["| 断言 | 理由 |", "|---|---|", "| 乙 | 和 A\\|B 都沾边 |"]


def test_where_equals_and_no_match(tmp_path, capsys):
    path = placement(tmp_path)
    assert csv_view.main([str(path), "--where", "角色=待定", "--cols", "断言"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "| 丙 |"

    assert csv_view.main([str(path), "--where", "角色=桥接"]) == 0
    assert capsys.readouterr().out.strip() == "（没有符合的行）"


def test_unknown_column_or_missing_file_exits_1(tmp_path, capsys):
    assert csv_view.main([str(placement(tmp_path)), "--count", "没有这列"]) == 1
    assert "没有「没有这列」这一列" in capsys.readouterr().err
    assert csv_view.main([str(tmp_path / "不存在.csv"), "--count", "候选"]) == 1
