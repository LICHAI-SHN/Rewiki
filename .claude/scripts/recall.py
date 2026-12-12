"""overview「挑论断」用：列出要读的论断标题。论断太多时，用本机的向量模型按问题捞出意思最相近的一批。
只读 wiki，只写提案目录和 `.claude/staging/recall/`。在库根目录运行。

  python -X utf8 .claude/scripts/recall.py <提案目录> [--top 2500] [--author 作者]

读提案目录的 questions.md：一问一行，写成 `1. ……`。一次给几张图挑的，每张图的问题放在各自的 `## 图名` 下，
每张图各捞 --top 条，合在一起去重。--author 只在这位作者的论断里捞（看 sources 指向的整理稿的 author）。
清单写进提案目录的 recall/01.md、02.md……，一行一条论断。捞过的按排位从近到远，带它最接近的是第几问；
范围里的论断不超过 --top 条，或模型没配好、没跑成时，不捞，清单是范围里的全部标题。

模型配在 rewiki.local.json，放在库的 .claude/ 里；也可以放在库根目录或任一级上级文件夹，几个库共同的上级里那份大家都能用到。
从库根目录一级级往上找，每一级先看 .claude/ 里，再看这一级本身：
  {"embed_model": "模型文件夹", "embed_python": "装了 torch、transformers、accelerate 的 Python"}
模型用 Qwen3-Embedding 系列（0.6B、4B、8B），装法见 .claude/scripts/README.md「捞论断用的向量模型」。
论断的向量存在 .claude/staging/recall/，论断没改就不重算。
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "rewiki.local.json"
TOP = 2500
CHUNK = 12000  # 一份清单的字符上限，留在单次 Read 以内


# ---------- 主程序：只用标准库 ----------

def find_config(root):
    """从 root 往上找 rewiki.local.json，每一级先看 .claude/ 里，返回 (配置, 问题)。"""
    for path in (p for folder in (root, *root.parents) for p in (folder / ".claude" / CONFIG, folder / CONFIG)):
        if path.is_file():
            try:
                conf = json.loads(path.read_text(encoding="utf-8-sig"))
            except ValueError as e:
                return None, f"{path} 读不了：{e}"
            for key in ("embed_model", "embed_python"):
                if not conf.get(key):
                    return None, f"{path} 里没写 {key}"
                if not Path(conf[key]).exists():
                    return None, f"{path} 里 {key} 指的位置不存在：{conf[key]}"
            return conf, ""
    return None, f"没找到 {CONFIG}"


def parse_questions(text):
    """questions.md → [(图名, [问题])]。没写 `## 图名` 的归在 "" 下。"""
    groups = []
    for line in text.splitlines():
        head = re.match(r"^##\s+(.+?)\s*$", line)
        item = re.match(r"^\s*\d+[.、．]\s*(.+?)\s*$", line)
        if head:
            groups.append((head.group(1), []))
        elif item:
            if not groups:
                groups.append(("", []))
            groups[-1][1].append(item.group(1))
    return [g for g in groups if g[1]]


def load_assertions(root, author=None):
    """返回 [(论断名, 拿去比的文字, 在不在范围里)]。文字是标题加「问题」「论断」两节。"""
    import wikilib
    authors = {}
    if author:
        for path in wikilib.digest_dir(root).rglob("*.md"):
            authors[path.stem] = str(wikilib.parse_frontmatter(wikilib.read(path)).fields.get("author") or "")
    out = []
    for path in sorted(wikilib.assertions_dir(root / "wiki").rglob("*.md")):
        if path.name in wikilib.RESERVED:
            continue
        page = wikilib.parse_frontmatter(wikilib.read(path))
        text = re.sub(r"\*\*[^*]+\*\*：", "", wikilib.layer(page, 1))
        text = path.stem.split("-", 1)[-1] + "。" + re.sub(r"\s+", " ", text).strip()
        sources = [wikilib.page_name(wikilib.ref(s)) for s in wikilib.as_list(page.fields.get("sources"))]
        out.append((path.stem, text, not author or any(author == authors.get(s) for s in sources)))
    return out


def merge(rankings, top):
    """rankings：每一问一份 [(论断编号, 分数)]，从近到远。一条论断取它在各问里最靠前的名次。
    返回 [(论断编号, 最接近的是第几问，从 1 数)]，至多 top 条。"""
    best = {}
    for q, ranking in enumerate(rankings, 1):
        for place, (i, score) in enumerate(ranking):
            key = (place, -score, q)
            if i not in best or key < best[i]:
                best[i] = key
    return [(i, best[i][2]) for i in sorted(best, key=lambda i: best[i])[:top]]


def run_worker(conf, root, texts, scope, questions):
    """用配好的 Python 算向量，返回每一问的 [(论断编号, 分数)]。"""
    cache = root / ".claude" / "staging" / "recall"
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        job, out = Path(tmp) / "job.json", Path(tmp) / "out.json"
        job.write_text(json.dumps({
            "model": conf["embed_model"], "cache": str(cache / f"{Path(conf['embed_model']).name}.npz"),
            "texts": texts, "scope": scope, "questions": questions, "out": str(out)}, ensure_ascii=False), encoding="utf-8")
        done = subprocess.run([conf["embed_python"], "-X", "utf8", str(Path(__file__).resolve()), "--worker", str(job)])
        if done.returncode or not out.exists():
            raise RuntimeError("向量模型没跑成，原因见上面的报错")
        return json.loads(out.read_text(encoding="utf-8"))


def write_lists(folder, lines):
    """按字符上限分份写，返回份数。"""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("[0-9][0-9].md"):
        old.unlink()
    parts, size = [[]], 0
    for line in lines:
        if parts[-1] and size + len(line) > CHUNK:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line) + 1
    for n, part in enumerate(parts, 1):
        (folder / f"{n:02d}.md").write_text("\n".join(part) + "\n", encoding="utf-8", newline="\n")
    return len(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("proposal", help="提案目录")
    parser.add_argument("--top", type=int, default=TOP, help=f"每张图捞多少条，默认 {TOP}")
    parser.add_argument("--author", help="只在这位作者的论断里捞")
    parser.add_argument("--root", default=str(ROOT), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    root, proposal = Path(args.root).resolve(), Path(args.proposal)

    path = proposal / "questions.md"
    if not path.is_file():
        print(f"没有 {path}，先把问题写进去")
        return 1
    groups = parse_questions(path.read_text(encoding="utf-8-sig"))
    if not groups:
        print(f"{path} 里没有 `1. ……` 这样的问题")
        return 1

    found = load_assertions(root, args.author)
    scope = [i for i, a in enumerate(found) if a[2]]
    if args.author and not scope:
        print(f"没有论断的来源作者是“{args.author}”，看看整理稿的 author 是怎么写的")
        return 1
    folder = proposal / "recall"

    def list_all(why):
        parts = write_lists(folder, [f"- {found[i][0]}" for i in sorted(scope, key=lambda i: found[i][0])])
        print(f"{why}。全部 {len(scope)} 条的标题分 {parts} 份写在 {folder.as_posix()}/")
        return 0

    if len(scope) <= args.top:
        return list_all(f"范围里的论断不超过 {args.top} 条，不用捞")
    conf, problem = find_config(root)
    if problem:
        return list_all(f"没法捞：{problem}")
    try:
        rankings = run_worker(conf, root, [a[1] for a in found], scope, [q for _, qs in groups for q in qs])
    except RuntimeError as e:
        return list_all(f"没法捞：{e}")

    picked, at = {}, 0  # 论断编号 → 最接近的问题，几张图都捞到的并在一行
    for name, questions in groups:
        for i, q in merge(rankings[at:at + len(questions)], args.top):
            picked.setdefault(i, []).append(f"{name}第 {q} 问" if name else f"第 {q} 问")
        at += len(questions)
    parts = write_lists(folder, [f"- {found[i][0]}｜{'、'.join(near)}" for i, near in picked.items()])
    print(f"范围里有 {len(scope)} 条论断，捞了 {len(picked)} 条，分 {parts} 份写在 {folder.as_posix()}/")
    return 0


# ---------- 算向量：由 embed_python 跑 ----------

def worker(job_path):
    import os
    os.environ["HF_HUB_OFFLINE"] = os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    folder = Path(job["model"])
    prompts = folder / "config_sentence_transformers.json"
    ask = json.loads(prompts.read_text(encoding="utf-8")).get("prompts", {}).get("query", "") if prompts.exists() else ""

    tok = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    tok.padding_side = "left"
    opts = {"local_files_only": True, "trust_remote_code": False}
    if torch.cuda.is_available():
        # 显存给模型留七成，剩下的给计算；放不下的层由 accelerate 放进内存
        from accelerate.utils import get_max_memory
        room = get_max_memory()
        room[0] = int(torch.cuda.mem_get_info(0)[0] * 0.7)
        model = AutoModel.from_pretrained(folder, dtype=torch.bfloat16, device_map="auto", max_memory=room, **opts)
    else:
        model = AutoModel.from_pretrained(folder, dtype=torch.float32, **opts)
    model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"

    @torch.inference_mode()
    def encode(texts):
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out, at, size, told = [None] * len(texts), 0, 32, 0
        while at < len(order):
            ids = order[at:at + size]
            try:
                x = tok([texts[i] for i in ids], padding=True, truncation=True, max_length=512, return_tensors="pt").to(device)
                v = torch.nn.functional.normalize(model(**x).last_hidden_state[:, -1].float(), dim=1).cpu().numpy()
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                if size == 1:
                    raise
                size = max(1, size // 2)
                continue
            for i, e in zip(ids, v):
                out[i] = e
            at += len(ids)
            if at - told >= 1000:
                told = at
                print(f"算了 {at}/{len(order)} 条", file=sys.stderr, flush=True)
        return np.stack(out)

    cache, texts = Path(job["cache"]), job["texts"]
    keys = [hashlib.sha1(t.encode("utf-8")).hexdigest() for t in texts]
    have = {}
    if cache.exists():
        with np.load(cache) as z:
            have = dict(zip(z["keys"].tolist(), z["vectors"]))
    todo = {k: t for k, t in zip(keys, texts) if k not in have}
    if todo:
        print(f"要算 {len(todo)} 条论断的向量", file=sys.stderr, flush=True)
        have.update(zip(todo, encode(list(todo.values()))))
        uniq = list(dict.fromkeys(keys))
        np.savez(cache, keys=np.array(uniq), vectors=np.stack([have[k] for k in uniq]).astype(np.float16))
    scope = job["scope"]
    vectors = np.stack([have[keys[i]] for i in scope]).astype(np.float32)
    scores = encode([ask + q for q in job["questions"]]) @ vectors.T
    if not np.isfinite(scores).all():
        raise SystemExit("算出来的分数有坏数")
    result = [[(scope[j], round(float(row[j]), 4)) for j in np.argsort(-row)] for row in scores]
    Path(job["out"]).write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2])
    else:
        sys.exit(main())
