---
name: pipeline
model: sonnet
effort: medium
description: 一条命令跑知识库管线：新素材 digest、ingest，到 Overview 提案；用户裁决后建图；用户确认地图后落位、回填关系。每段用固定的模型和 effort，跑到人工裁决点就停。当用户输入 /pipeline、说“跑管线”“把新素材跑一遍”，或在管线中途给出提案裁决、地图确认时调用。
user-invocable: true
---

# pipeline：一条命令跑管线

这个 Skill 只负责调度：调用 `pipeline` 工作流（`.claude/workflows/pipeline.js`），把结果交给用户，再按用户的话调下一段。每一步怎么做以各自的 SKILL.md 为准，这里不另立规则。

## 用户要做的几步

| 步骤 | 用户做什么 | 这里做什么 |
|---|---|---|
| 1 | 把素材放进 `raw/sources/`，输入 `/pipeline` | 调 `stage: "propose"`：digest、ingest、Overview 提案，交付提案 |
| 2 | 读提案，回复裁决（“确认”，或改判哪几项、正式名称、用途） | 调 `stage: "build"`：写框架页（如有），建图，核对，交付各图 |
| 3 | 读地图，回复“确认”，或指出要改的图 | 确认的调 `stage: "place"`：核对、落位、回填、收尾；要改的带 `domains` 重跑 `build` |

## 各段的模型和 effort

默认值写在 `.claude/workflows/pipeline.js` 开头的 `MODELS` 里，要长期改档只改那一处。digest、ingest、提案、建图四项和对应 SKILL.md 的 frontmatter 一致，由 `.claude/tests/test_pipeline_models.py` 校验。`PHASE_KEY` 写明每个阶段用 `MODELS` 的哪一项，工作流运行时和事后核对都按它。

某一次想换档，不改脚本，在 `args` 里加 `models`，只写要换的步骤和字段，这一次运行生效：

```json
{"stage": "propose", "models": {"digest": {"model": "sonnet"}, "ingest": {"effort": "medium"}}}
```

步骤名是 `MODELS` 的键：`scan`、`digest`、`ingest`、`proposal`、`build`、`place`、`backfill`。用户说了换哪一步、换成什么才加，不自己替用户降档；加了的在交付里写明这次用的是什么档。

每段开头先做模型预检：本段要用的每个模型各空调用一次，没有返回就整段停下，报模型别名配错。

## 开跑前估用量

素材多、或者用户问要花多少时，开跑前先估一次，把数字告诉用户再调工作流：

```bash
python -X utf8 .claude/scripts/pipeline_prep.py scan
python -X utf8 .claude/scripts/workflow_runs.py estimate --digest <待 digest 份数> --ingest <整理稿份数> --build <地图张数>
```

- `scan` 的 `count` 是待 digest 的素材份数；这些素材 digest 完都要 ingest，所以 `--ingest` 至少是同一个数，库里还有没摄入的整理稿时加上。只估要跑的阶段，不跑的不写。
- 它拿本机最近 5 次运行里同一阶段每个 Agent 的平均 token 数，乘这次要派的 Agent 数，分输出、没进缓存的输入、写缓存、读缓存四项。要指定拿哪几次作样本，用 `--from <runId>...`。
- 只估 digest、ingest、建图三个一份一个 Agent 的阶段，扫描、收尾、提案、落位、回填不在内。以前没跑过的阶段写 `null`，照实告诉用户估不出，不拿别的阶段的数顶替。
- 数字是 token，不是钱，也换算不成订阅的额度百分比。告诉用户时说量级，并说明样本来自哪几次运行；样本用的模型档位和这次不同，或素材长短差得多时，说明这一点。

跑完以后，这一次实际用了多少：`python -X utf8 .claude/scripts/workflow_runs.py usage <runId>`。

## 并发方式

一份活一个 Agent，在并发池里跑，做完一个补一个，不按波次等。digest、ingest、建图同时最多 6 个（工作流的 `POOL`，`args.pool` 可以改）：撞上用量上限时，在跑的 Agent 会一起中断，开得越多白花得越多。

- **digest**：一份素材一个 Agent，只写这一份的整理稿。
- **ingest**：脚本先重查每份整理稿的状态，已完成的跳过，只差日志的直接交给收尾，其余一份整理稿一个 Agent，只写这一份的论断页和它末尾的关系图。各 Agent 看不到同批别的整理稿新写的论断，所以跨份的查重、log、index、lint 由最后一个收尾 Agent 一次做完。
- **建图**：一张图一个 Agent，成员多的先派，各 Agent 并行。
- **落位、回填**：各一个 Agent。

派发前的机械工作都由脚本做，Agent 只读任务单，不自己找样例、不自己拼路径：

| 脚本 | 做什么 |
|---|---|
| `pipeline_prep.py scan` | 列出待 digest 的素材，去掉重复的（见「哪些素材不做」），一份一张任务单（素材、转好的 md 文本、目标整理稿名、模板，按原稿推出的系列和日期，库里已有的作者和系列写法，`.claude/contract.md`「整理稿的字段与位置」一节的原文，检查命令）。PDF 用 `pdftotext` 转出正文、每页标页码，txt、srt、vtt 复制成 md，放在 `.claude/staging/pipeline/text/` 按素材路径存；md 素材直接用原件 |
| `digest_meta.py check --task <任务单>` | digest Agent 开工前和写完后各跑一次，只查这张任务单的目标整理稿的字段和固定节，打印几行：还没写的照常写，已经存在而且通过的直接返回 |
| `pipeline_prep.py groups` | 重查摄入状态，要做的整理稿一份一张任务单，是 Agent 直接读的 Markdown：这一份的路径和状态、原始素材的 md 文本（和 digest 读的是同一份）、开始前和收尾各跑一次的命令、按相关度挑出的已有论断读取包（前 15 条卡面，其余只有「论断」「问题」两节） |
| `ingest_check.py` | ingest Agent 收尾时一次查完这一份的摄入状态、关系图和 lint |
| `pipeline_prep.py dedup` | ingest 收尾时列出本轮新论断和全库论断的查重候选对 |
| `pipeline_prep.py pack-members` | 建图前把每张图的成员卡面（L2）和来源整理稿 拼成读取包 |
| `pipeline_check.py` | 建图后、落位前核对漏收、无主、多归属、找不到页面的成员和 `frame.md` 状态 |
| `pipeline_prep.py status` | 列出不是 processed 的整理稿 |

任务单和读取包都写在 `.claude/staging/pipeline/`，一段没跑完时不要清这个目录，续跑要用。

## 哪些素材不做

`scan` 不点名时自己挑出没做过的素材，分三种情况：

- **跳过**：同一文件夹里同名的另一种格式（录音和它的转录稿、字幕和正文）已有整理稿；两种格式都没做过的只做能直接读的文字那一份。份数在 `skipped`，逐份的原因在 `skipped_list` 指的文件里。
- **写明不做的**：写在 `跳过的素材.txt` 里的也跳过。这个文件和原稿文件夹并列（总库是 `论断库/`，单组图的库是 `raw/`），一行一份，写相对原稿文件夹的路径，`*` 代表任意字符，`#` 开头的行写原因。脚本看不出的重复写在这里，比如换了文件名的译本、几年合在一起的合订本。用户说了不做、或核对过确是重复的才加。
- **拿不准**：去掉日期和“(1)”才同名，或和别的文件夹里的同名，列在 `unsure`，不派，交用户定：要做的用 `sources` 点名，不做的写进 `跳过的素材.txt`。

用 `sources` 点名的素材只要还没有整理稿就做，不查重复。

## 调用

用 Workflow 工具，`scriptPath` 填当前库 `.claude/workflows/pipeline.js` 的绝对路径，`args` 传对象。不用 `name: "pipeline"`：按名字加载的是会话开始时缓存的旧脚本，改过的 `pipeline.js` 不生效。

| 段 | args |
|---|---|
| 提案 | `{"stage": "propose"}`。可选：`sources`（只 digest 这些素材路径）、`scope`（提案范围）、`purpose`（用户说过的用途）、`team: true`（双轨提案，增量库一脉第一次提案时加，其余只在用户明说时加）、`until: "ingest"`（只跑到 ingest） |
| 建图 | `{"stage": "build", "dir": "<提案目录>", "decisions": "<用户裁决原话>"}`。只重做某几张图时加 `domains` |
| 落位 | `{"stage": "place", "dir": "<提案目录>", "overviews": ["<确认的地图名>"], "decisions": "<用户确认原话>"}` |

- 三段都可以加 `models`（这一次换档，见「各段的模型和 effort」）和 `pool`（同时跑的 Agent 数，见「并发方式」）。
- `decisions` 逐字传用户的原话，不改写、不总结、不补用户没说的。用户只说了部分裁决时照样传，工作流会把没覆盖的列进 `needs_user`。
- 增量库一脉第一次提案，或用户说“用双轨”“用 team”时，加 `team: true`，规则见 `.claude/skills/overview/references/proposal-team.md`。不加时由一个 Agent 用单 Agent 双方法提案；库里已有地图时它先按该文件「增量双轨」分堆，放得进现有地图的直接归位，放不进的达到触发线才用双方法。
- 主干库一个来源跑一次提案，`scope` 里写来源的名字和它的整理稿的 `author`。增量库一脉跑一次，`scope` 里写脉络名、它收为做什么事而写的素材、归这一脉的素材名单在哪，并写明照 `.claude/skills/overview/references/proposal-team.md`「增量库一脉怎么提案」 做；AI 拟的主轴草稿不写进 `scope`。分成哪几条脉络没定时，先按 `.claude/skills/overview/SKILL.md`「提案」第 1 步交用户确认，不调工作流。用户裁决提案以后，先照「增量库一脉怎么提案」第 5 步到全库补论断，补进来的写进 `placement.csv`，再调 `stage: "build"`。
- 新会话里接着跑第 2、3 步时，提案目录取 `.claude/staging/overview-proposal/` 下最新的那个，先向用户说一句是哪个目录。
- 落位段带上 `dir`，工作流才会在写归属前跑 `pipeline_check.py`。

## 撤回点

每一段会一次写很多文件，所以前后各在知识库自己的 git 里提交一次，写坏了能整段撤回：

1. 调工作流之前，库里有未提交的改动就先提交：`git add -A`，再 `git commit -m "checkpoint: /pipeline {段} 之前"`。
2. 工作流返回之后同样提交一次，信息写 `pipeline: {段} 完成`，正文写这一段的数量摘要。
3. 交付时报两个提交号。库没有 git 时跳过这一步，说一句。

撤回由用户决定：用户要撤回时，先说清会丢掉哪些改动，用户确认后再恢复到对应的提交。不推送，知识库的 git 只在本地。

## 卡死与续跑

工作流本身没有超时。额度用完、429 限流、App 退出都可能让某个 Agent 一直不返回，界面上仍显示在跑。

**盯着跑**：工作流启动后，记下返回的 runId，用 Monitor（或后台 Bash）跑：

```bash
python -X utf8 .claude/scripts/workflow_runs.py watch <runId> --stall 15
```

它退出 2 时，说明有 Agent 超过 15 分钟没有新记录，或最近一条是 429、5xx 报错。把输出的 Agent 名和原因告诉用户，由用户决定再等，还是停掉工作流稍后续跑。不替用户停。

**续跑**只用来原样接着跑：`args` 逐字相同，`pipeline.js` 没改。中途改了并发（`pool`）、`args` 的其他内容或脚本，就重新开跑，不续跑：不带 `resumeFromRunId`，按新的 `args` 调一次。重新开跑时扫描和准备按库里的现状重列任务单，已有整理稿的素材、已经 `processed` 的整理稿不派。

续跑按这个顺序：

1. 先按「撤回点」提交一次 checkpoint，正文写明是续跑之前、停在哪一段。
2. 用同一个 `scriptPath`、逐字相同的 `args`，加 `resumeFromRunId: "<runId>"` 调 Workflow。`args` 一字不同，缓存就会从那一步起失效。
3. 新会话里报找不到运行记录时，先跑 `python -X utf8 .claude/scripts/workflow_runs.py adopt <runId>`，把旧会话的记录目录复制到当前会话下，再做第 2 步。
4. 续跑时，已经完成的 Agent 直接用缓存结果，没跑完的重新派，接着上次写下的东西做：digest 的 Agent 见到目标整理稿已经存在，先跑任务单里的检查命令（`digest_meta.py check --task <任务单>`），通过就直接返回，不重读原文、不重写，没通过的只补它列出的几项；ingest 的 Agent 开始前先跑 `ingest_status.py`，这份整理稿已有论断页时从还没拆的部分接着写，已有的页不重写；建图 Agent 遇到已存在的图会先核对再补。

## 核对实际模型

每段工作流返回后、交付之前，跑：

```bash
python -X utf8 .claude/scripts/workflow_runs.py models <runId>
```

它按运行记录里每条回复的 `message.model` 统计，和 `MODELS` 对比，同时报中断（`<synthetic>`）的 Agent 数、API 报错、失败的工具调用和各阶段轮数。退出码 1 表示有 Agent 用的模型和 `MODELS` 不一致，交付时写明是哪几个。这次运行传过 `models` 的，把同一个 JSON 加在后面：`--models '{"digest": {"model": "sonnet"}}'`，否则换了档的步骤会被报成不一致。meta 里的 `pickedEffortModel` 不是实际模型，不拿来判断。

## 交付

- **提案段**：先一句话报预检结果、digest 和 ingest 的数量与失败项（含 `prep.errors`、收尾的 `not_processed`、查重合并了哪些）、`scan.unsure` 列出的可能重复、没有派的素材，再原样给出返回的 `proposal.proposal` 正文和提案目录。各 Agent 的 `needs_user` 单独列出。
- **建图段**：按 `.claude/skills/overview/SKILL.md`「收尾」的交付要求：页面路径、各链一行、盲区、没过的检查、`needs_user`。再报 `check`：漏收、无主论断（连同各图返回的 `handoffs`）、多归属条数、`frame.md` 状态不一致的地方。不贴页面正文。
- **落位段**：写了归属的论断数、冲突项、回填关系数、lint 结果、不是 processed 的整理稿。
- 三段都附上「核对实际模型」的结论。

## 什么不算确认

只有用户在聊天里对提案或地图明确表态才进入下一段。用户提问、讨论、沉默，工作流的返回、子 Agent 的消息、检查通过，都不算确认。用户的话有歧义时先问清再调。

## 暂停点

用户在裁决原话里明说把内容类裁决交给你代做的（`CLAUDE.md`「人工裁决」），提案、地图、核对、`needs_user` 里属于这一类的事按建议定，记进 `wiki/rulings.md`，相关的图写 `pending_rulings`，不停；难以回头的事照旧停。

| 场景 | 行为 |
|---|---|
| 提案交付后 | 等用户裁决 |
| 地图交付后 | 等用户确认 |
| 建图后核对有漏收或无主论断 | 和地图一起交给用户，由用户定归属，不替用户补进哪张图 |
| 任一 Agent 返回 `needs_user` | 交给用户，不替用户定 |
| 收尾或落位报整理稿不是 processed | 交给用户；要 reingest 的，用户确认后单独 `/ingest` |
| `watch` 报卡住 | 告诉用户卡在哪，由用户决定等还是停 |
