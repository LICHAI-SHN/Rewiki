"""pipeline_prep.py 的 source_text：素材在准备段统一转成 md 文本，digest 和 ingest 读同一份。"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pipeline_prep  # noqa: E402

OUT = ".claude/staging/pipeline"


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_md_source_is_used_as_is(tmp_path):
    write(tmp_path, "raw/sources/a.md", "原文")
    assert pipeline_prep.source_text(tmp_path, "raw/sources/a.md", OUT) == ("raw/sources/a.md", None)
    assert not (tmp_path / OUT / "text").exists()


def test_txt_source_is_copied_to_md_beside_its_path(tmp_path):
    path = write(tmp_path, "raw/sources/信/1998.txt", "")
    path.write_bytes("第一行\r\n第二行\r\n".encode("utf-8"))
    text, problem = pipeline_prep.source_text(tmp_path, "raw/sources/信/1998.txt", OUT)
    assert problem is None
    assert text == f"{OUT}/text/raw/sources/信/1998.txt.md"
    body = (tmp_path / text).read_text(encoding="utf-8")
    assert body.startswith("<!-- 由 raw/sources/信/1998.txt 转出") and "第一行\n第二行\n" in body


def test_same_stem_different_suffix_do_not_collide(tmp_path):
    write(tmp_path, "raw/sources/1998.txt", "甲")
    write(tmp_path, "raw/sources/1998.srt", "乙")
    a = pipeline_prep.source_text(tmp_path, "raw/sources/1998.txt", OUT)[0]
    b = pipeline_prep.source_text(tmp_path, "raw/sources/1998.srt", OUT)[0]
    assert a != b


def test_other_formats_are_left_to_the_agent(tmp_path):
    write(tmp_path, "raw/sources/a.mp3", "x")
    assert pipeline_prep.source_text(tmp_path, "raw/sources/a.mp3", OUT) == (None, None)


def test_pdf_without_pdftotext_reports_a_problem(tmp_path, monkeypatch):
    write(tmp_path, "raw/sources/a.pdf", "%PDF")
    monkeypatch.setattr(pipeline_prep.shutil, "which", lambda name: None)
    text, problem = pipeline_prep.source_text(tmp_path, "raw/sources/a.pdf", OUT)
    assert text is None and "pdftotext" in problem


def test_pdf_pages_are_marked(tmp_path, monkeypatch):
    write(tmp_path, "raw/sources/a.pdf", "%PDF")

    class Done:
        returncode = 0
        stdout = "第一页\n\f\f第三页\n".encode("utf-8")
        stderr = b""

    monkeypatch.setattr(pipeline_prep.shutil, "which", lambda name: "pdftotext")
    monkeypatch.setattr(pipeline_prep.subprocess, "run", lambda *a, **k: Done())
    text, _ = pipeline_prep.source_text(tmp_path, "raw/sources/a.pdf", OUT)
    body = (tmp_path / text).read_text(encoding="utf-8")
    assert "<!-- 第 1 页 -->\n\n第一页" in body and "<!-- 第 3 页 -->\n\n第三页" in body
    assert "第 2 页" not in body


def test_converted_text_is_reused_until_the_source_changes(tmp_path, monkeypatch):
    src = write(tmp_path, "raw/sources/a.txt", "旧")
    text = pipeline_prep.source_text(tmp_path, "raw/sources/a.txt", OUT)[0]
    (tmp_path / text).write_text("手改过", encoding="utf-8")
    assert (tmp_path / pipeline_prep.source_text(tmp_path, "raw/sources/a.txt", OUT)[0]).read_text(encoding="utf-8") == "手改过"
    os.utime(src, (src.stat().st_mtime + 10, src.stat().st_mtime + 10))
    assert "旧" in (tmp_path / pipeline_prep.source_text(tmp_path, "raw/sources/a.txt", OUT)[0]).read_text(encoding="utf-8")


def test_scan_and_groups_hand_the_same_text_to_digest_and_ingest(tmp_path):
    write(tmp_path, "raw/sources/a.txt", "原文")
    scan = pipeline_prep.scan(tmp_path, OUT)
    text = scan["to_digest"][0]["text"]
    assert text == f"{OUT}/text/raw/sources/a.txt.md" and scan["text_problems"] == []
    task = json.loads((tmp_path / scan["tasks"][0]).read_text(encoding="utf-8"))
    assert task["items"][0]["text"] == text

    write(tmp_path, "raw/digest/_inbox/a.md",
          '---\ntitle: "x"\ntype: digest\nsource: "[[raw/sources/a.txt|a.txt]]"\nraw_path: "raw/sources/a.txt"\n'
          'last_updated: 2026-12-10\n---\n\n正文\n')
    groups = pipeline_prep.groups(tmp_path, OUT)
    task = (tmp_path / groups["tasks"][0]).read_text(encoding="utf-8")
    assert f"- 原文的 md 文本（text）：`{text}`，对照原文读这一份\n" in task
