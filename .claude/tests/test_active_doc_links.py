#!/usr/bin/env python3
"""规则文档链接检查器测试：既防真实仓库断链，也锁定各类排除规则。"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import check_active_doc_links as checker  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---- 真实仓库回归 ------------------------------------------------------------

def test_real_repo_has_no_broken_links():
    assert checker.scan(str(REPO_ROOT)) == []


def test_main_reports_success_on_real_repo(capsys):
    assert checker.main([str(REPO_ROOT)]) == 0
    assert "通过" in capsys.readouterr().out


# ---- 断链检出 ----------------------------------------------------------------

def test_missing_markdown_target_is_reported(tmp_path):
    write(tmp_path, "changelog/CHANGELOG.md", "见 [这一版](并不存在.md)。\n")

    failures = checker.scan(str(tmp_path))

    assert failures == [("changelog/CHANGELOG.md", "mdlink", "并不存在.md")]


def test_markdown_target_resolves_relative_to_file_dir(tmp_path):
    write(tmp_path, "changelog/CHANGELOG.md", "见 [这一版](1.0.0.md)。\n")
    write(tmp_path, "changelog/1.0.0.md", "# 1.0.0\n")

    assert checker.scan(str(tmp_path)) == []


def test_angle_bracket_target_with_spaces_resolves(tmp_path):
    write(tmp_path, "README.md", "见 [示例](<examples/两个 词.md>)。\n")
    write(tmp_path, "examples/两个 词.md", "# 两个词\n")

    assert checker.scan(str(tmp_path)) == []


def test_missing_angle_bracket_target_is_reported(tmp_path):
    write(tmp_path, "README.md", "见 [示例](<examples/两个 词.md>)。\n")

    assert checker.scan(str(tmp_path)) == [("README.md", "mdlink", "examples/两个 词.md")]


def test_backtick_path_is_checked_in_entry_doc(tmp_path):
    write(tmp_path, "CLAUDE.md", "流程见 `.claude/skills/没有/SKILL.md`。\n")

    failures = checker.scan(str(tmp_path))

    assert failures == [("CLAUDE.md", "path", ".claude/skills/没有/SKILL.md")]


def test_backtick_path_with_line_range_is_checked(tmp_path):
    write(tmp_path, "CLAUDE.md", "见 `.claude/并不存在.md:23-37,84-113`。\n")

    failures = checker.scan(str(tmp_path))

    assert failures == [("CLAUDE.md", "path", ".claude/并不存在.md")]


def test_backtick_path_is_checked_in_skill(tmp_path):
    write(tmp_path, ".claude/skills/a/SKILL.md", "模板见 `.claude/skills/a/references/没有.md`。\n")

    assert checker.scan(str(tmp_path)) == [
        (".claude/skills/a/SKILL.md", "path", ".claude/skills/a/references/没有.md")
    ]


# ---- 排除规则 ----------------------------------------------------------------

def test_fenced_code_block_is_skipped(tmp_path):
    write(
        tmp_path,
        "changelog/CHANGELOG.md",
        "```markdown\n见 [这一版](并不存在.md)。\n```\n",
    )

    assert checker.scan(str(tmp_path)) == []


def test_escaped_link_is_skipped(tmp_path):
    write(tmp_path, "README.md", "示例：\\[名称\\](patterns/名字.md)\n")

    assert checker.scan(str(tmp_path)) == []


def test_external_url_and_anchor_are_skipped(tmp_path):
    write(
        tmp_path,
        "README.md",
        "见 [外部](https://example.com/x) 与 [锚点](#小节)。\n",
    )

    assert checker.scan(str(tmp_path)) == []


def test_placeholder_and_glob_targets_are_skipped(tmp_path):
    write(
        tmp_path,
        "README.md",
        "见 [占位](examples/{领域名}.md) 与 [通配](.claude/skills/*/SKILL.md)。\n",
    )

    assert checker.scan(str(tmp_path)) == []


def test_runtime_layer_targets_are_skipped(tmp_path):
    write(
        tmp_path,
        "README.md",
        "见 [Deck](wiki/decks/领域.md) 与 [Exam](exams/2026-11-09-领域/record.md)。\n",
    )

    assert checker.scan(str(tmp_path)) == []


def test_generated_lint_result_is_skipped(tmp_path):
    """全新检出时 lint_result.json 还没生成，引用它不算断链。"""
    write(
        tmp_path,
        "README.md",
        "结果写入 `.claude/scripts/lint_result.json`。\n",
    )

    assert checker.scan(str(tmp_path)) == []


def test_bare_path_in_code_block_is_checked(tmp_path):
    """入口文档里无反引号的裸路径（哪怕在代码块里）同样校验。"""
    write(
        tmp_path,
        "README.md",
        "```text\n→ .claude/references/协议.md:1-xxx\n```\n",
    )

    assert checker.scan(str(tmp_path)) == [("README.md", "path", ".claude/references/协议.md")]


def test_rule_pointer_must_name_a_real_heading(tmp_path):
    write(tmp_path, ".claude/skills/a/SKILL.md", "# a\n\n## 真实节\n")
    write(tmp_path, "CLAUDE.md", "见 `.claude/skills/a/SKILL.md`「真实节」和「不存在的节」。\n")

    assert checker.scan(str(tmp_path)) == [
        ("CLAUDE.md", "pointer", ".claude/skills/a/SKILL.md「不存在的节」")
    ]


def test_rule_pointer_finds_heading_in_root_file_of_same_name(tmp_path):
    """`.claude/` 下也有一份 CLAUDE.md 时，契约里指到根目录那份的节不误报。"""
    write(tmp_path, "CLAUDE.md", "# 规则总纲\n\n## 人工裁决\n")
    write(tmp_path, ".claude/CLAUDE.md", "# 本库说明\n")
    write(tmp_path, ".claude/contract.md", "见 `CLAUDE.md`「人工裁决」。\n")

    assert checker.scan(str(tmp_path)) == []


def test_rule_pointer_to_missing_file_is_reported(tmp_path):
    write(tmp_path, "CLAUDE.md", "见 `references/没有.md`「某节」。\n")

    assert checker.scan(str(tmp_path)) == [("CLAUDE.md", "pointer", "references/没有.md")]


def test_rule_pointer_in_schema_is_checked(tmp_path):
    write(tmp_path, "CLAUDE.md", "# 规则总纲\n")
    write(tmp_path, ".claude/contract.md", "见 `CLAUDE.md`「不存在的节」。\n")

    assert checker.scan(str(tmp_path)) == [
        (".claude/contract.md", "pointer", "CLAUDE.md「不存在的节」")
    ]


def test_same_target_is_reported_once(tmp_path):
    write(tmp_path, "CLAUDE.md", "见 `.claude/并不存在.md`，以及裸写法 .claude/并不存在.md。\n")

    assert checker.scan(str(tmp_path)) == [("CLAUDE.md", "path", ".claude/并不存在.md")]
