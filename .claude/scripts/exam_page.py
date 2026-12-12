#!/usr/bin/env python3
"""把 Exam 的题目或汇报数据生成单文件 HTML 页面。

用法:
    python .claude/scripts/exam_page.py exams/2026-11-09-领域/round-1.json

在 JSON 同目录写出同名 .html。数据格式见
.claude/skills/exam/references/exam-record.md「页面数据」。
"""
import json
import random
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "skills" / "exam" / "references" / "page.html"
PLACEHOLDER = "__EXAM_DATA__"
REQUIRED = {
    "round": ("id", "title", "questions"),
    "report": ("title", "ready", "gaps", "next", "relations"),
}
SNAP = "snap"  # 直觉对照题


def snap_problems(i, q):
    def blank(value):
        return not isinstance(value, str) or not value.strip()

    errors = []
    options = q.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= 4 or any(blank(o) for o in options):
        errors.append(f"第 {i} 题要有 2 到 4 个选项")
    else:
        if len(set(options)) != len(options):
            errors.append(f"第 {i} 题的选项有重复")
        if type(q.get("answer")) is not int or not 0 <= q["answer"] < len(options):
            errors.append(f"第 {i} 题的 answer 要写正确选项排第几个，从 0 数起")
    if not isinstance(q.get("trap"), bool):
        errors.append(f"第 {i} 题的 trap 要写 true 或 false")
    errors += [f"第 {i} 题缺 {key}" for key in ("why", "useful", "source") if blank(q.get(key))]
    if q.get("trap") is True and blank(q.get("lure")):
        errors.append(f"第 {i} 题第一反应会错，缺 lure")
    return errors


def problems(data):
    kind = data.get("kind")
    if kind not in REQUIRED:
        return ["kind 必须是 round 或 report"]
    errors = [f"缺字段 {key}" for key in REQUIRED[kind] if key not in data]
    if kind == "round":
        questions = data.get("questions") or []
        if not questions:
            errors.append("questions 不能为空")
        errors += [f"第 {i} 题缺 id 或 text" for i, q in enumerate(questions, 1) if not q.get("id") or not q.get("text")]
        for i, q in enumerate(questions, 1):
            if q.get("type") == SNAP:
                errors += snap_problems(i, q)
            elif "type" in q:
                errors.append(f"第 {i} 题的 type 只能是 {SNAP}")
        snaps = [q for q in questions if q.get("type") == SNAP]
        traps = sum(q.get("trap") is True for q in snaps)
        if len(snaps) >= 4 and abs(2 * traps - len(snaps)) > 2:
            errors.append(f"第一反应会错的题要占一半左右，现在 {len(snaps)} 道里有 {traps} 道")
    return errors


def shuffle_snaps(data):
    """打乱直觉对照题的选项，正确的那个在各个位置上出现得一样多；同一份数据每次打乱的结果相同。"""
    rng = random.Random(data["id"])
    bags = {}
    questions = []
    for q in data["questions"]:
        if q.get("type") == SNAP:
            options, answer = q["options"], q["answer"]
            bag = bags.setdefault(len(options), [])
            if not bag:
                bag.extend(rng.sample(range(len(options)), len(options)))
            place = bag.pop()
            mixed = [o for i, o in enumerate(options) if i != answer]
            rng.shuffle(mixed)
            mixed.insert(place, options[answer])
            q = dict(q, options=mixed, answer=place)
        questions.append(q)
    return dict(data, questions=questions)


def render(data):
    if data["kind"] == "round":
        data = shuffle_snaps(data)
    # JSON 放在 <script> 里，转义 < 防止内容提前闭合标签
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace(PLACEHOLDER, payload)


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    source = Path(argv[1])
    data = json.loads(source.read_text(encoding="utf-8"))
    errors = problems(data)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    target = source.with_suffix(".html")
    target.write_text(render(data), encoding="utf-8", newline="\n")
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
