"""sync_vaults.py 的删除逻辑：只删本仓库删掉、且库里没改过的文件，删完清掉空目录。"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import sync_vaults  # noqa: E402


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_stale_deletes_only_unmodified_copies(tmp_path):
    write(tmp_path, ".claude/scripts/old.py", "历史版本")
    write(tmp_path, ".claude/scripts/edited.py", "库里改过")
    removed = [".claude/scripts/old.py", ".claude/scripts/edited.py", ".claude/scripts/not_in_vault.py"]
    history = {".claude/scripts/old.py": {"历史版本"}, ".claude/scripts/edited.py": {"历史版本"}}
    deletable, kept = sync_vaults.stale(
        tmp_path, removed,
        blobs=lambda rel: history.get(rel, set()),
        hash_of=lambda f, rel: f.read_text(encoding="utf-8"))
    assert deletable == [".claude/scripts/old.py"]
    assert kept == [".claude/scripts/edited.py"]


def test_prune_removes_dirs_left_with_only_pycache(tmp_path):
    write(tmp_path, ".claude/skills/fetch/scripts/__pycache__/x.pyc", "")
    write(tmp_path, ".claude/skills/keep/SKILL.md", "留着")
    sync_vaults.prune_dirs(tmp_path, [".claude/skills/fetch/scripts/fetch.py", ".claude/skills/fetch/SKILL.md"])
    assert not (tmp_path / ".claude/skills/fetch").exists()
    assert (tmp_path / ".claude/skills/keep/SKILL.md").is_file()
    assert (tmp_path / ".claude/skills").is_dir()  # 同步范围的顶层目录不删


def test_prune_keeps_dirs_with_vault_only_files(tmp_path):
    write(tmp_path, ".claude/skills/fetch/.env", "库里自己的配置")
    sync_vaults.prune_dirs(tmp_path, [".claude/skills/fetch/SKILL.md"])
    assert (tmp_path / ".claude/skills/fetch/.env").is_file()


def test_removed_files_include_deleted_rule_files(tmp_path, monkeypatch):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(tmp_path), *args],
                       check=True, capture_output=True)
    git("init", "-q")
    write(tmp_path, ".claude/scripts/gone.py", "旧脚本")
    write(tmp_path, ".claude/scripts/kept.py", "现行脚本")
    git("add", "-A")
    git("commit", "-q", "-m", "加")
    git("rm", "-q", ".claude/scripts/gone.py")
    git("commit", "-q", "-m", "删")
    monkeypatch.setattr(sync_vaults, "SRC", tmp_path)

    files = sync_vaults.source_files()
    assert files == [".claude/scripts/kept.py"]
    assert sync_vaults.removed_files(files) == [".claude/scripts/gone.py"]


def git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(root), *args],
                   check=True, capture_output=True)


def test_removed_files_cover_committed_and_uncommitted_removals(tmp_path, monkeypatch):
    """改名的 skill 文件夹、删掉的脚本：提交了的和工作区里还没提交的都算本仓库已删。"""
    for rel in [".claude/skills/emergence/SKILL.md", ".claude/skills/output/SKILL.md",
                ".claude/scripts/overview_reflow_check.py", ".claude/scripts/committed_gone.py", "CLAUDE.md"]:
        write(tmp_path, rel, rel)
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "一")
    git(tmp_path, "rm", "-q", ".claude/scripts/committed_gone.py")
    git(tmp_path, "commit", "-q", "-m", "二")
    git(tmp_path, "mv", ".claude/skills/emergence", ".claude/skills/concept")    # 暂存了，没提交
    (tmp_path / ".claude/skills/output/SKILL.md").unlink()                          # 工作区删了，没暂存
    write(tmp_path, ".claude/skills/exam/SKILL.md", "新")
    git(tmp_path, "rm", "-q", ".claude/scripts/overview_reflow_check.py")
    monkeypatch.setattr(sync_vaults, "SRC", tmp_path)

    files = sync_vaults.source_files()
    removed = sync_vaults.removed_files(files)

    assert removed == [".claude/scripts/committed_gone.py", ".claude/scripts/overview_reflow_check.py",
                       ".claude/skills/emergence/SKILL.md", ".claude/skills/output/SKILL.md"]
    assert ".claude/skills/concept/SKILL.md" in files and ".claude/skills/exam/SKILL.md" in files
    vault = tmp_path / "vault"
    write(vault, ".claude/skills/emergence/SKILL.md", ".claude/skills/emergence/SKILL.md")
    deletable, kept = sync_vaults.stale(vault, removed)
    assert deletable == [".claude/skills/emergence/SKILL.md"] and kept == []


def vault_dir(root, rel, wiki=True):
    write(root, f"{rel}/CLAUDE.md", "规则版本：`0.0.0`。")
    if wiki:
        (root / rel / "wiki").mkdir(parents=True, exist_ok=True)
    return root / rel


def test_vaults_found_by_markers_not_folder_names(tmp_path, monkeypatch):
    """文件夹带哪种项目名前缀、带不带前缀都认；没有 wiki/ 的、源库自己不算。"""
    src = vault_dir(tmp_path, "src")
    old = vault_dir(tmp_path, "知识库/【Claude Code】pipeline-毛选")
    new = vault_dir(tmp_path, "知识库/【Rewiki】作者甲")
    top = vault_dir(tmp_path, "投资")
    vault_dir(tmp_path, "知识库/只有说明", wiki=False)
    (tmp_path / "其他").mkdir()
    monkeypatch.setattr(sync_vaults, "ROOT", tmp_path)
    monkeypatch.setattr(sync_vaults, "SRC", src)

    assert sync_vaults.vaults() == [top, old, new]

    # 源库还叫改名前的名字时，同样只排除它自己
    legacy_src = vault_dir(tmp_path, "【Claude Code】pipeline")
    monkeypatch.setattr(sync_vaults, "SRC", legacy_src)
    found = sync_vaults.vaults()
    assert legacy_src not in found and src in found and old in found and new in found


def test_folder_above_can_be_the_vault_and_rule_repos_are_not(tmp_path, monkeypatch):
    """上一级文件夹自己就是总库；旁边的几个规则仓库有 tools/sync_vaults.py，不算知识库。"""
    src, other = vault_dir(tmp_path, "规则"), vault_dir(tmp_path, "另一份规则")
    for repo in (src, other):
        write(repo, "tools/sync_vaults.py", "")
    write(tmp_path, "CLAUDE.md", "规则版本：`0.0.0`。")
    (tmp_path / "wiki").mkdir()
    monkeypatch.setattr(sync_vaults, "ROOT", tmp_path)
    monkeypatch.setattr(sync_vaults, "SRC", src)

    assert sync_vaults.vaults() == [tmp_path]


def test_schema_folder_is_in_sync_scope():
    """契约在同步范围里；wiki/.schema 也在，push 时各库里那里的旧副本跟着清掉。"""
    assert "wiki/.schema" in sync_vaults.PATHS
    assert ".claude/contract.md" in sync_vaults.source_files()


def test_init_names_folder_after_the_library_only(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_vaults, "ROOT", tmp_path)
    for key, value in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(key, value)
    files = ["CLAUDE.md", ".claude/scripts/build_index.py", ".claude/scripts/wikilib.py",
             ".claude/contract.md"]

    sync_vaults.init("新库", files)

    made = tmp_path / "知识库" / "新库"
    assert (made / "index.md").is_file() and (made / ".git").is_dir()
    assert (made / ".claude/contract.md").read_bytes() == (sync_vaults.SRC / ".claude/contract.md").read_bytes()
    assert sync_vaults.vaults() == [made]
    try:
        sync_vaults.init("新库", files)
        raise AssertionError("同名的库应当拒绝覆盖")
    except SystemExit as stop:
        assert "已经存在" in str(stop)
