"""pipeline 工作流里的模型设定和各 SKILL.md frontmatter 一致，手动跑和工作流跑用同一档。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".claude/workflows/pipeline.js"
# 工作流步骤 → 对应的 Skill
SHARED = {"digest": "digest", "ingest": "ingest", "proposal": "overview", "build": "overview"}


def workflow_models():
    block = re.search(r"const MODELS = \{(.*?)\n\}", WORKFLOW.read_text(encoding="utf-8"), re.S).group(1)
    return {k: (m, e) for k, m, e in re.findall(r"(\w+): \{ model: '(\w+)', effort: '(\w+)' \}", block)}


def skill_model(name):
    text = (ROOT / f".claude/skills/{name}/SKILL.md").read_text(encoding="utf-8")
    front = text.split("---")[1]
    get = lambda key: re.search(rf"^{key}: (\S+)$", front, re.M).group(1)
    return get("model"), get("effort")


def test_shared_steps_match_skill_frontmatter():
    models = workflow_models()
    for step, skill in SHARED.items():
        assert models[step] == skill_model(skill), f"{step} 和 {skill} SKILL.md 不一致"


def test_every_skill_declares_model_and_effort():
    for path in sorted((ROOT / ".claude/skills").glob("*/SKILL.md")):
        model, effort = skill_model(path.parent.name)
        assert model in ("opus", "sonnet", "haiku"), path
        assert effort in ("low", "medium", "high", "xhigh", "max"), path
