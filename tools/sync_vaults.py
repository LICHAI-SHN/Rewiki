# -*- coding: utf-8 -*-
"""规则只在本仓库改，再用这个脚本推到各个知识库。

用法（在本仓库根目录运行）：
  python -X utf8 tools/sync_vaults.py check   # 只看：各库的规则文件和本仓库是否一致
  python -X utf8 tools/sync_vaults.py push    # 把本仓库的规则文件覆盖到各库，覆盖前先备份
  python -X utf8 tools/sync_vaults.py push --only .claude/skills CLAUDE.md  # check、push 都可加：只处理这些路径前缀下的文件
  python -X utf8 tools/sync_vaults.py init 名字  # 在上一级的 知识库/ 下新建一个库，文件夹就叫这个名字：空目录骨架 + 当前规则 + 自己的 git 仓库

同步的范围：CLAUDE.md、AGENTS.md、.claude/skills/、.claude/agents/、.claude/scripts/、.claude/workflows/、.claude/contract.md、
pipeline 的三个校验文件（.claude/tests/test_pipeline_models.py、test_pipeline_workflow.py、pipeline_dryrun.js）
里本仓库 git 管理或未忽略的文件（以工作区为准，含未提交改动）；本仓库不是 git 仓库时，取这些路径下的全部文件。
不动：各库的 wiki 页面、raw、README.md、库内独有的 skill 和脚本、.env、cookies.txt、hooks、settings。
push 覆盖和新增之外，也删除本仓库已经删掉的规则文件：只删本仓库 git 历史里在同步范围内出现过、现在没有了的文件
（含已提交的删除、改名留下的旧路径，以及工作区里删掉或 git mv 走、还没提交的），
而且库里那份要和历史上某个版本逐字相同（按本仓库的换行规则比）；库里改过的只列出来不删，库内独有的文件不碰。
删除前和覆盖一样先备份；删完后，只剩 __pycache__ 或已空的目录一并清掉。
各库 .claude/agents/ 里本仓库没有的成员定义会列出来，由人决定。
init 建的 git 只在本地，不设远端；.gitignore 照本仓库的，原始素材不进 git。

知识库 = 有 CLAUDE.md，也有 wiki/ 或 论断库/ 的文件夹，在三个地方找：上一级文件夹自己、上一级里面、上一级的 知识库/ 里面。
规则仓库不算（有 tools/sync_vaults.py 的文件夹，包括本仓库）。
认库只看这两个标志，不看文件夹叫什么，带不带项目名前缀都一样。
别处的文件夹不在内，比如归档。新库建在 知识库/ 下。
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
ROOT = Path(os.environ.get("SYNC_VAULTS_ROOT") or SRC.parent)   # 环境变量只用于测试
sys.path.insert(0, str(SRC / ".claude" / "scripts"))
GROUPS = ["知识库"]      # 上一级里放知识库的分组文件夹
NEW_IN = "知识库"               # init 建在哪个分组里
SKELETON = ["论断库/sources", "论断库/digest", "论断库/assertions", "主干库", "增量库"]
PATHS = [".claude/skills", ".claude/agents", ".claude/scripts", ".claude/workflows", "CLAUDE.md", "AGENTS.md", ".claude/contract.md",
         "wiki/.schema",   # 格式契约早先放在这里：留在范围里，push 时删掉各库的旧副本
         # pipeline SKILL 引用的校验，各库要能自己跑
         ".claude/tests/test_pipeline_models.py", ".claude/tests/test_pipeline_workflow.py", ".claude/tests/pipeline_dryrun.js"]
# init 追加到新库 .gitignore 的规则：知识库的 git 只在本地，原始素材不进 git
VAULT_GITIGNORE = """
# ========================
# 知识库
# ========================
# Claude 会话的 worktree
.claude/worktrees/
"""


def source_files():
    def run(*args):
        out = subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(SRC), *args], capture_output=True)
        return out.stdout.decode("utf-8").splitlines() if out.returncode == 0 else None
    tracked, untracked = run("ls-files", "--", *PATHS), run("ls-files", "-o", "--exclude-standard", "--", *PATHS)
    if tracked is None or untracked is None:      # 不是 git 仓库（比如下载的压缩包）：取这些路径下的全部文件
        files = set()
        for p in PATHS:
            path = SRC / p
            found = [path] if path.is_file() else path.rglob("*") if path.is_dir() else []
            files |= {f.relative_to(SRC).as_posix() for f in found if f.is_file() and "__pycache__" not in f.parts}
    else:
        files = set(tracked) | set(untracked)
    return sorted(f for f in files if (SRC / f).is_file())


def is_vault(path):
    """知识库的标志：有 CLAUDE.md，也有 wiki/（单组图的库）或 论断库/（总库），和文件夹名无关。规则仓库自己也有这两样，靠 tools/sync_vaults.py 认出来排除。"""
    return path.is_dir() and (path / "CLAUDE.md").is_file() and ((path / "wiki").is_dir() or (path / "论断库").is_dir()) \
        and not (path / "tools" / "sync_vaults.py").is_file()


def vaults():
    found = [ROOT] if is_vault(ROOT) else []
    for base in [ROOT] + [ROOT / g for g in GROUPS]:
        if base.is_dir():
            found += [p for p in sorted(base.iterdir()) if p.resolve() != SRC.resolve() and is_vault(p)]
    return found


def git_src(*args):
    out = subprocess.run(["git", "-c", "core.quotepath=false", "-C", str(SRC), *args], capture_output=True)
    return out.stdout.decode("utf-8")


def removed_files(files):
    """本仓库 git 历史里在同步范围内出现过、现在已经没有的文件（改名算删旧加新）。
    HEAD 里还有、工作区里已经删掉或改名走的也算，所以改完不提交就 push 也能清掉旧文件。"""
    log = git_src("log", "--no-renames", "--diff-filter=D", "--format=", "--name-only", "HEAD", "--", *PATHS)
    tracked = git_src("ls-tree", "-r", "--name-only", "HEAD", "--", *PATHS)
    current = set(files)
    return sorted({f for f in log.splitlines() + tracked.splitlines()
                   if f and f not in current and not (SRC / f).exists()})


def history_blobs(rel):
    """这个路径在本仓库历史上出现过的所有内容版本（blob 号）。"""
    blobs = set()
    for line in git_src("log", "--no-renames", "--format=", "--raw", "--no-abbrev", "HEAD", "--", rel).splitlines():
        parts = line.split()
        if line.startswith(":") and len(parts) >= 4:
            blobs.update(b for b in parts[2:4] if set(b) != {"0"})
    return blobs


def blob_of(vault_file, rel):
    """库里文件按本仓库的换行规则算出的 blob 号，用来和历史版本比对。"""
    return git_src("hash-object", f"--path={rel}", str(vault_file)).strip()


def stale(vault, removed, blobs=history_blobs, hash_of=blob_of):
    """返回 (可以删的, 库里改过不删的)。只看库里确实存在的文件。"""
    deletable, kept = [], []
    for rel in removed:
        f = vault / rel
        if f.is_file():
            (deletable if hash_of(f, rel) in blobs(rel) else kept).append(rel)
    return deletable, kept


def prune_dirs(vault, rels):
    """删完文件后，自下而上清掉只剩 __pycache__ 或已空的目录，不越过同步范围的顶层目录。"""
    tops = {(vault / p).resolve() for p in PATHS} | {vault.resolve()}
    for rel in rels:
        d = (vault / rel).parent
        while d.resolve() not in tops and d.is_dir():
            if any(c.name != "__pycache__" for c in d.iterdir()):
                break
            if (d / "__pycache__").is_dir():
                shutil.rmtree(d / "__pycache__")
            d.rmdir()
            d = d.parent


def diff(vault, files):
    missing = [f for f in files if not (vault / f).is_file()]
    changed = [f for f in files if (vault / f).is_file() and (vault / f).read_bytes() != (SRC / f).read_bytes()]
    agents = vault / ".claude/agents"
    extra = sorted(p.name for p in agents.glob("*.md") if f".claude/agents/{p.name}" not in files) if agents.is_dir() else []
    return missing, changed, extra


def init(name, files):
    """新建一个知识库：目录骨架、当前规则、自己的 git 仓库，并做第一次提交。文件夹就叫 name，不加前缀。"""
    vault = ROOT / NEW_IN / name
    clash = [v for v in vaults() if v.name == name]
    if vault.exists() or clash:
        raise SystemExit(f"已经存在，不覆盖：{clash[0] if clash else vault}")
    for d in SKELETON:
        (vault / d).mkdir(parents=True)
        (vault / d / ".gitkeep").write_text("", encoding="utf-8")
    for f in files:
        dst = vault / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SRC / f, dst)
    base = (SRC / ".gitignore").read_text(encoding="utf-8").rstrip("\n")
    (vault / ".gitignore").write_text(base + "\n" + VAULT_GITIGNORE, encoding="utf-8")
    version = re.search(r"规则版本[^0-9]*([0-9.]+[0-9])", (SRC / "CLAUDE.md").read_text(encoding="utf-8"))
    version = version.group(1) if version else "未知"
    (vault / "log.md").write_text(
        "# 操作日志\n\n> 这个库最近发生了什么。新 Agent 读末尾约 30 行即可。格式见 `.claude/contract.md`。\n", encoding="utf-8")
    (vault / "README.md").write_text(
        f"# {name}\n\n这是一个知识库。规则来自规则源库 `{SRC.name}`，装进来时是 {version}，现在的版本看 `CLAUDE.md` 第三行。\n\n"
        "不要在这里改规则：规则在源库改，再用源库的 `tools/sync_vaults.py push` 推过来。\n\n"
        "怎么用：把素材放进 `论断库/sources/`，运行 `/pipeline`；也可以依次 `/digest`、`/ingest`，需要时 `/overview`。\n", encoding="utf-8")

    def run(*args):
        r = subprocess.run(args, cwd=vault, capture_output=True)
        if r.returncode != 0:
            raise SystemExit(f"{' '.join(args[:3])} 失败：\n{r.stderr.decode('utf-8', 'replace')[:600]}")
    run("git", "init", "-q", "-b", "main")
    run(sys.executable, "-X", "utf8", ".claude/scripts/build_index.py")
    run("git", "add", "-A")
    run("git", "commit", "-q", "-m", f"init: 新建知识库，规则 {version}")
    print(f"已新建：{vault}\n规则 {version}，{len(files)} 个同步文件，已做第一次提交（分支 main，没有远程）。")
    print("下一步：把素材放进 论断库/sources/，在这个文件夹里打开 Agent，运行 /pipeline。")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    if mode not in ("check", "push", "init"):
        raise SystemExit(__doc__)
    files = source_files()
    if mode == "init":
        if len(sys.argv) < 3:
            raise SystemExit("用法：python -X utf8 tools/sync_vaults.py init 名字")
        return init(sys.argv[2], files)
    removed = removed_files(files)
    only = sys.argv[sys.argv.index("--only") + 1:] if "--only" in sys.argv else None
    if only is not None:
        if not only:
            raise SystemExit("用法：python -X utf8 tools/sync_vaults.py check|push --only 路径前缀 [路径前缀 ...]")
        keep = lambda fs: [f for f in fs if any(f == p.rstrip("/") or f.startswith(p.rstrip("/") + "/") for p in only)]
        files, removed = keep(files), keep(removed)
        print("只处理：" + "、".join(only))
    print(f"规则源库：{SRC.name}，规则文件 {len(files)} 个")
    backup = ROOT / "归档" / f"规则替换备份-{time.strftime('%Y-%m-%d-%H%M')}"
    for vault in vaults():
        missing, changed, extra = diff(vault, files)
        if only is not None:
            extra = []   # 过滤后的列表里没有 agents，比不出多余的成员定义
        deletable, kept = stale(vault, removed)
        if not missing and not changed and not deletable:
            state = "一致"
        else:
            state = f"不一致：缺 {len(missing)} 个，内容不同 {len(changed)} 个，多余 {len(deletable)} 个"
        print(f"\n{vault.name}：{state}")
        for f in missing:
            print("  缺", f)
        for f in changed:
            print("  不同", f)
        for f in deletable:
            print("  多余（本仓库已删）", f)
        for f in kept:
            print("  本仓库已删、但库里改过，不删", f)
        if extra:
            print("  本仓库没有的成员定义（未处理）：", "、".join(extra))
        if mode == "push" and (missing or changed or deletable):
            for f in changed + deletable:
                dst = backup / vault.name / f
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(vault / f, dst)
            for f in missing + changed:
                dst = vault / f
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(SRC / f, dst)
            for f in deletable:
                (vault / f).unlink()
            prune_dirs(vault, deletable)
            left = diff(vault, files)
            ok = not left[0] and not left[1] and not stale(vault, removed)[0]
            print(f"  已覆盖 {len(missing) + len(changed)} 个，删除 {len(deletable)} 个；复查：{'一致' if ok else '仍不一致'}")
    if mode == "push" and backup.exists():
        print(f"\n被覆盖和删除的旧文件备份在：{backup}")


if __name__ == "__main__":
    main()
