"""ingest_status.py：从文件本身判断摄入进度。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ingest_status  # noqa: E402

ARCHIVE = '---\ntitle: "x"\ntype: digest\nraw_path: "raw/sources/a.md"\nlast_updated: 2026-11-08\n---\n\n正文\n'
GRAPH = "\n## Ingest 关系图 (2026-11-08)\n"
PAGE = """---
title: "前缀-甲"
type: assertion
sources:
  - "[[a.md]]"
belongs_to: []
last_updated: 2026-11-08
---

## 论断

x

## 对手

x

## 依据

x

## 条件

x

## 反证

x

## 来源说明

x
"""
TARGET = "raw/digest/_inbox/a.md"


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def base(tmp_path, digest=ARCHIVE):
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, TARGET, digest)
    return tmp_path


def test_new_when_nothing_exists(tmp_path):
    assert ingest_status.status(base(tmp_path), TARGET)["status"] == "new"


def test_incomplete_lists_what_is_missing(tmp_path):
    root = base(tmp_path)
    write(root, "wiki/assertions/_inbox/前缀-甲.md", PAGE)

    result = ingest_status.status(root, TARGET)

    assert result["status"] == "incomplete"
    assert result["missing"] == ["整理稿关系图", "日志"]


def test_processed_when_all_outputs_exist(tmp_path):
    root = base(tmp_path, ARCHIVE + GRAPH)
    write(root, "wiki/assertions/_inbox/前缀-甲.md", PAGE)
    write(root, "wiki/log.md", "## 2026-11-08\n\n* **Ingest**: 摄入 [[前缀-甲]]。\n")

    result = ingest_status.status(root, TARGET)

    assert result["status"] == "processed"
    assert result["assertions"] == ["assertions/_inbox/前缀-甲.md"]


def test_digest_name_starting_with_bracket_is_matched(tmp_path):
    name = "[bert] 02 注意力.md"
    write(tmp_path, "raw/sources/a.md", "原文")
    write(tmp_path, f"raw/digest/_inbox/{name}", ARCHIVE + GRAPH)
    write(tmp_path, "wiki/assertions/_inbox/前缀-甲.md", PAGE.replace("[[a.md]]", f"[[{name}]]"))
    write(tmp_path, "wiki/log.md", "## 2026-11-08\n\n* **Ingest**: 摄入 [[前缀-甲]]。\n")

    result = ingest_status.status(tmp_path, f"raw/digest/_inbox/{name}")

    assert result["status"] == "processed"


def test_duplicate_digest_name_is_refused(tmp_path):
    root = base(tmp_path)
    write(root, "raw/digest/领域/a.md", ARCHIVE)

    try:
        ingest_status.status(root, TARGET)
    except ValueError as error:
        assert "不唯一" in str(error)
    else:
        raise AssertionError("应当拒绝同名整理稿")


def test_missing_raw_source_is_refused(tmp_path):
    write(tmp_path, TARGET, ARCHIVE)

    try:
        ingest_status.status(tmp_path, TARGET)
    except ValueError as error:
        assert "raw_path" in str(error)
    else:
        raise AssertionError("应当拒绝缺失的原始素材")


def test_raw_path_with_hash_in_file_name_is_found(tmp_path):
    raw = "raw/sources/受访者甲：某公司｜某播客 #4_原文.md"
    write(tmp_path, raw, "原文")
    write(tmp_path, TARGET, ARCHIVE.replace("raw/sources/a.md", raw) + GRAPH)
    write(tmp_path, "wiki/assertions/_inbox/前缀-甲.md", PAGE)
    write(tmp_path, "wiki/log.md", "## 2026-11-08\n\n* **Ingest**: 摄入 [[前缀-甲]]。\n")

    assert ingest_status.status(tmp_path, TARGET)["status"] == "processed"
