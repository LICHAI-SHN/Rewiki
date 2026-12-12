"""recall.py：按问题从全库论断里捞一批。向量模型用假的代替，不真跑。"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import recall  # noqa: E402


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def assertion(root, folder, title, claim, digest):
    write(root, f"wiki/assertions/{folder}/{title}.md",
          f'---\ntitle: "{title}"\ntype: assertion\nsources:\n  - "[[{digest}.md]]"\nbelongs_to: []\n---\n\n# {title}\n\n'
          f"## 问题\n\n{title}吗？\n\n## 论断\n\n{claim}\n\n## 依据\n\n依据原文。\n")


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "库"
    write(root, "raw/digest/甲/01-稿一.md", '---\nauthor: "甲"\n---\n\n# 稿一\n')
    write(root, "raw/digest/乙/01-稿二.md", '---\nauthor: "乙"\n---\n\n# 稿二\n')
    assertion(root, "_inbox", "投资-安全边际", "价格要低于价值。", "01-稿一")
    assertion(root, "图甲", "投资-护城河", "好利润要有人抢不走。", "01-稿一")
    assertion(root, "图甲", "养猪-盖猪舍", "增长先垫钱。", "01-稿二")
    write(root, "wiki/assertions/图甲/index.md", "# 目录\n")
    write(root, "提案/questions.md", "# 这张图要回答的\n\n1. 什么价格才该买？\n2. 好利润能撑几年？\n")
    return root


@pytest.fixture
def model(vault, monkeypatch):
    """配好模型，worker 换成假的：第 1 问最近的是最后一条论断，第 2 问反过来。"""
    write(vault.parent, recall.CONFIG, json.dumps({"embed_model": str(vault), "embed_python": sys.executable}))
    calls = []

    def fake(conf, root, texts, scope, questions):
        calls.append({"texts": texts, "scope": scope, "questions": questions})
        near = [(i, 0.9 - n / 10) for n, i in enumerate(scope)]
        return [near[::-1] if q % 2 == 0 else near for q in range(len(questions))]

    monkeypatch.setattr(recall, "run_worker", fake)
    return calls


def run(vault, *args):
    return recall.main([str(vault / "提案"), "--root", str(vault), *args])


def picked(vault):
    return "".join(p.read_text(encoding="utf-8") for p in sorted((vault / "提案/recall").glob("*.md")))


def test_questions_plain_and_grouped():
    assert recall.parse_questions("# 标题\n\n核心：问\n\n1. 一？\n2、二？\n") == [("", ["一？", "二？"])]
    assert recall.parse_questions("## 图甲\n\n1. 一？\n\n## 空的\n\n## 图乙\n\n1. 二？\n") == [("图甲", ["一？"]), ("图乙", ["二？"])]


def test_text_is_title_question_and_claim_only(vault):
    name, text, inside = next(a for a in recall.load_assertions(vault) if a[0] == "投资-安全边际")
    assert inside and text == "安全边际。投资-安全边际吗？ 价格要低于价值。"


def test_merge_takes_best_place_then_score():
    first, second = [(7, 0.9), (8, 0.5), (9, 0.1)], [(9, 0.8), (8, 0.7), (7, 0.1)]
    assert recall.merge([first, second], 10) == [(7, 1), (9, 2), (8, 2)]
    assert recall.merge([first, second], 2) == [(7, 1), (9, 2)]


def test_small_range_is_read_in_full(vault, capsys):
    assert run(vault) == 0
    assert "不用捞" in capsys.readouterr().out
    assert picked(vault).splitlines() == ["- 养猪-盖猪舍", "- 投资-安全边际", "- 投资-护城河"]


def test_without_model_falls_back_to_reading_titles(vault, capsys, monkeypatch):
    monkeypatch.setattr(recall, "CONFIG", "没有这个文件.json")
    assert run(vault, "--top", "1") == 0
    assert "没法捞" in capsys.readouterr().out
    assert len(picked(vault).splitlines()) == 3


def test_config_is_found_above_and_checked(vault):
    write(vault.parent, recall.CONFIG, json.dumps({"embed_model": str(vault), "embed_python": sys.executable}))
    assert recall.find_config(vault)[0]["embed_model"] == str(vault)
    write(vault, recall.CONFIG, json.dumps({"embed_model": str(vault / "没有"), "embed_python": sys.executable}))
    conf, problem = recall.find_config(vault)
    assert conf is None and "embed_model" in problem


def test_config_in_claude_folder_comes_first(vault):
    write(vault, recall.CONFIG, json.dumps({"embed_model": str(vault / "没有"), "embed_python": sys.executable}))
    write(vault, f".claude/{recall.CONFIG}", json.dumps({"embed_model": str(vault), "embed_python": sys.executable}))
    assert recall.find_config(vault)[0]["embed_model"] == str(vault)


def test_worker_failure_falls_back(vault, model, capsys, monkeypatch):
    def broken(*_):
        raise RuntimeError("向量模型没跑成")
    monkeypatch.setattr(recall, "run_worker", broken)
    assert run(vault, "--top", "1") == 0
    assert "没法捞" in capsys.readouterr().out
    assert len(picked(vault).splitlines()) == 3


def test_writes_nearest_first_and_replaces_old_lists(vault, model):
    write(vault, "提案/recall/09.md", "旧的\n")
    assert run(vault, "--top", "2") == 0
    lines = picked(vault).splitlines()
    assert len(lines) == 2 and "旧的" not in lines
    assert {l.split("｜")[1] for l in lines} == {"第 1 问", "第 2 问"}


def test_author_limits_range(vault, model):
    assert run(vault, "--top", "1", "--author", "甲") == 0
    call = model[0]
    assert len(call["texts"]) == 3 and len(call["scope"]) == 2
    assert "养猪" not in picked(vault)
    assert run(vault, "--top", "1", "--author", "丙") == 1


def test_each_map_gets_its_own_share(vault, model):
    write(vault, "提案/questions.md", "## 图甲\n\n1. 一？\n\n## 图乙\n\n1. 二？\n")
    assert run(vault, "--top", "2") == 0
    lines = picked(vault).splitlines()
    assert len(lines) == 3
    assert any(l.endswith("｜图甲第 1 问、图乙第 1 问") for l in lines)


def test_lists_are_split_by_size(vault, model, monkeypatch):
    monkeypatch.setattr(recall, "CHUNK", 10)
    assert run(vault, "--top", "2") == 0
    assert len(list((vault / "提案/recall").glob("*.md"))) == 2


def test_questions_missing(vault, capsys):
    (vault / "提案/questions.md").unlink()
    assert run(vault) == 1
