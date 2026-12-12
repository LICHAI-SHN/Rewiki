"""ingest_check.py：收尾的摄入状态、关系图、lint 一次查完，只列这份整理稿的问题。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ingest_check  # noqa: E402
from test_ingest_status import ARCHIVE, GRAPH, PAGE, TARGET, write  # noqa: E402


def test_new_digest_reports_status_and_missing_graph(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, TARGET, ARCHIVE)
    lines, ok = ingest_check.check(tmp_path, [TARGET])
    assert lines[0] == f"{TARGET}：new，论断 0 页"
    assert any(line.startswith("  关系图：") for line in lines)
    assert not ok


def test_only_this_digests_pages_are_listed(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, TARGET, ARCHIVE + GRAPH + "\n**节点索引**\n\n| 编号 | 断言 |\n|---|---|\n| A | [[前缀-甲]] |\n")
    write(tmp_path, "wiki/assertions/_inbox/前缀-甲.md", PAGE)
    # 别的整理稿的坏页：只计个数，不逐条列
    write(tmp_path, "wiki/assertions/_inbox/别处-乙.md", PAGE.replace("[[a.md]]", "[[b.md]]").replace("## 论断\n", ""))
    lines, ok = ingest_check.check(tmp_path, [TARGET])
    assert lines[0].startswith(f"{TARGET}：incomplete，论断 1 页，缺：")
    assert not any("别处-乙" in line for line in lines)
    assert lines[-1].startswith("全库别处另有") and ok


def test_unknown_digest_fails_without_stopping_the_rest(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, TARGET, ARCHIVE)
    lines, ok = ingest_check.check(tmp_path, ["raw/digest/_inbox/没有.md", TARGET])
    assert "无法判断" in lines[0] and lines[1].startswith(TARGET) and not ok
