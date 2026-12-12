# 给 Claude Code 以外的 Agent

这个库的规则写在 `CLAUDE.md`。先完整读它，再按下面的对应关系做。两处说法冲突时，以 `CLAUDE.md` 为准。

## 命令就是 Skill

规则里的 `/ingest`、`/overview` 这类命令，都是 `.claude/skills/<命令名>/SKILL.md` 里的 Skill，格式是通用的 Agent Skills（frontmatter 加 Markdown 正文）。

- 你的 Agent 能从 `.claude/skills/` 自动发现 Skill 的，直接用。
- 它只从别的目录读 Skill 的，把 `.claude/skills/` 下的文件夹复制或链接过去。
- 都不行时，用户说出某个命令，或说了某个 SKILL.md 的 `description` 里写的触发词，就打开那份 SKILL.md 从头照做。它引用的 `references/` 模板和 `.claude/scripts/` 脚本，按文中写的路径读、按文中写的命令跑。

## Claude Code 专有的写法

| 规则里写的 | 在别的 Agent 里 |
|---|---|
| SKILL.md frontmatter 的 `model`、`effort` | 是推荐档位。用你的 Agent 能用的模型；抽论断、提案和建图用较强的模型 |
| `/pipeline`：Claude Code 的工作流 `.claude/workflows/pipeline.js` | 工作流跑不了，按它的三段手工依次做。第一段：每份新素材做 `/digest`，每份整理稿做 `/ingest`，再做 `/overview` 提案。第二段：用户裁决后建图。第三段：用户确认地图后落位、回填。每一步怎么做看对应的 SKILL.md；`pipeline_prep.py`、`pipeline_check.py` 照样能生成任务单、读取包和核对结果 |
| “另派一个 Agent”，`.claude/agents/*.md` 里的成员定义 | 能派子 Agent 的照派，把那份文件的正文当作它的指令；派不了的，当前 Agent 按那份指令自己做完再往下 |
| 双轨 Team（`.claude/skills/overview/references/proposal-team.md`） | 用同一文件的「单 Agent 执行」 |
| Write、Edit、Glob、WebFetch、WebSearch 这类工具名 | 换成你的 Agent 里作用相同的工具 |
| 问用户、等用户裁决 | 在对话里直接问，停下等回答 |

## 脚本

脚本只用 Python 标准库，要 Python 3.10 及以上。命令统一写成 `python -X utf8 <脚本>`，在库的根目录运行；系统里叫 `python3` 的照换。任何写入 `wiki/` 的流程，结束时追加操作日志 `log.md`（总库在库根目录，单组图的库在 `wiki/`），再运行 `python -X utf8 .claude/scripts/build_index.py`。
