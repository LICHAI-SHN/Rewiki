# 脚本目录

项目脚本和自动化工具，存放于 `.claude/scripts/`。所有脚本应可独立运行，在文件头部注明用途和用法。

## 脚本清单

| 脚本 | 用途 | 调用者 |
|------|------|--------|
| `lint.py` | 全库结构检查，十项：contract、links、orphans、belongs、props、mermaid、index、log、inbox、digest，结果写 JSON；contract 含论断 `## 修正记录` 的位置和条目格式（有这一节才查） | `/lint`，各写入 wiki 的流程收尾 |
| `build_index.py` | 生成总目录 `index.md`、每张图的论断目录、还没进图的论断目录和概念卡各子目录的 index | 各写入 wiki 的流程收尾 |
| `sync_member_props.py` | 按各图成员表 CSV 同步已落位论断的 `chain_role`、`attribution`，列表与 `belongs_to` 对位；照 `belongs_to` 填各脉指针表的“图”列；`--check` 只报告不写 | overview「收尾」、`/pipeline` 回填段；lint 的 `props` 项 |
| `csv_view.py` | 把一份 CSV 打成 Markdown 表：按一列分组计数，或列出符合条件的行 | overview 提案的工作文件，见 `.claude/skills/overview/references/proposal-views.md` |
| `fix_array_quotes.py` | 修复 YAML 数组项未加双引号的 wikilink | lint `contract` 报数组项引号时 |
| `wikilib.py` | 各脚本共用的 frontmatter、双链、节和 CSV 的解析 | 被其他脚本和 `tools/sync_vaults.py` 导入 |
| `exam_page.py` | 把 Exam 的题目或汇报数据（JSON）生成单文件 HTML 页面 | `/exam` |
| `deck_check.py` | 只读检查 Core Deck 的 head 模式、非空卡片、背面结构和 Wiki 回源，统计卡／链数量 | `/deck` 当前执行者在合并前运行；不接入全库 lint |
| `deck_build.py` | 按选卡计划把论断卡面（问题、论断、不代表、反证）原样抄成 Deck 卡片，已有卡和 ID 不动；默认只预览，`--apply` 才写 `wiki/decks/` | deck「Core」出卡 |
| `deck_export.py` | 把 `wiki/decks/` 导成 `.apkg` 牌组包给 AnkiDroid：新卡写回 `<!--ID: n-->`，同 ID 重新导出覆盖内容、保留复习进度；只用标准库，不连 Anki；默认只预览，`--apply` 才写 | deck「导出到 AnkiDroid」，用户发起 |
| `query_neighbors.py` | 只读：`concepts` 传入用户的问题原文，拿概念卡的卡名和 `aliases` 去对，列出对上的卡、问题里的写法和这张卡互相链接的论断；`cards` 按读取层打印论断（默认 L2 卡面）；`neighbors` 传入回答引用的论断，列出没引用的前提、分歧、多归属、所在链的跨链连接和所在图的未关闭问题，每条带出处 | query「定位」「深读」「回答」 |
| `recall.py` | 列出挑论断要读的标题，写成清单给 AI 读；超过 2500 条时用本机的向量模型按提案目录的 `questions.md` 捞出意思最近的一批，模型没配好就列全部；只写提案目录的 `recall/` 和 `.claude/staging/recall/` | overview「挑论断」第 2 步 |
| `ingest_status.py` | 只读判断整理稿摄入到哪一步；可一次传多份 | ingest「确认状态」、`/pipeline` |
| `pipeline_prep.py` | 派发前的机械准备和读取包：scan（待 digest 的素材去掉重复的，一份一张任务单，素材转成 md 文本，带上库里已有的作者和系列写法、契约里整理稿字段一节的原文）、groups（要 ingest 的整理稿一份一张 Markdown 任务单）、text（单独把素材转成 md 文本）、existing、pack-members、dedup、status，读取包按读取层出，只写 `.claude/staging/pipeline/` | `/pipeline` 工作流里的 Agent；单独跑 `/digest`、`/ingest` 时用 text 和 existing |
| `card_check.py` | 只读核对 ingest 的产物：整理稿末尾有没有关系图、节点索引点名的论断在不在、核心结论是否逐条有去向、核对单是否逐行处理 | `ingest_check.py` 调用 |
| `ingest_check.py` | 只读，一次跑完 ingest_status、card_check 和 lint，只列这几份整理稿和它们论断页的问题 | ingest「收尾」第 2 步、`/pipeline` 的 ingest Agent |
| `pipeline_check.py` | 只读核对建图结果：漏收、无主、多归属、找不到页面的成员、`frame.md` 状态 | `/pipeline` 建图后、落位前 |
| `digest_meta.py` | 整理稿的作者、系列、发布日期和位置：`check` 只读核对缺的和对不上原稿的，点名整理稿时（直接给路径，或用 `--task` 给 digest 任务单）只查那几份的字段和固定节、打印几行文字；`fill` 从原稿推出系列和日期，作者可按文件名前缀取（`--author-prefix`）或整库指定（`--author`，系列同理 `--series`），`--fields` 限定补哪几个，只补缺的字段；`place` 按作者和系列归位，系列内按日期加序号，并同步 wiki 里的路径和文件名。`fill`、`place` 默认只列计划，`--apply` 才写 | digest 第 6 步、`/pipeline` 的 digest Agent 和 ingest 收尾、lint 的 `digest` 项；给老库回填和归位，用户授权后 |
| `split_signal.py` | 只读：给定几个整体各含哪些候选（读提案的 `placement.csv`）或哪些图（读成员表），数整体之间论断的链接、共用的来源和多归属，作分库提醒的旁证，不下结论 | overview 提案「分库提醒」 |
| `concept_backlink.py` | 概念卡回链：在论断的 `## 依据` 里找卡名、`aliases` 和 `--alias` 给的同义写法，每条论断列第一次出现的一处，已链到这张卡的不列；默认只读出编号清单，按论断归属的第一张图分组给条数和起止编号；`--apply` 只写用户确认过的编号（单个、`起-止`、`all`，`--exclude` 去掉几号），原文对不上就整批不写；`--cards` 只读列出全部概念卡的卡名和 `aliases` | concept「5. 回链」；`--cards` 给 ingest「双链」 |
| `workflow_runs.py` | 只读读运行记录：核对实际模型、盯卡死和限流、续跑时复制记录目录、统计 token 用量、开跑前估用量 | pipeline SKILL「卡死与续跑」「核对实际模型」「开跑前估用量」 |
| `check_active_doc_links.py` | 只读检查规则文档（入口、`changelog`、`.claude/skills`、`.claude/agents`、`.claude/contract.md`）里的本地链接、反引号写出的 `.claude/` 路径，以及规则指针指的文件和节是否存在 | 改规则、移动文件之后 |

## Deck 检查器用法

```bash
python .claude/scripts/deck_check.py --path wiki/decks/<领域名>.md --wiki-root wiki
python .claude/scripts/deck_check.py --no-strict --path wiki/decks/<领域名>.md --wiki-root wiki
```

`deck_check.py` 的 CLI **默认即严格模式**：要求至少一张真实卡片、合法结构、Wiki 存在且非空，以及回源双链目标存在。4—8 张只是现行 deck Skill 首次提案的负担软预算，不是 CLI 卡数上下限，也不执行逐链配额。`--strict` 显式写法继续兼容；`--no-strict` / `--diagnostic` 只用于排查半成品，保留结构与可用 Wiki 的回源检查，Wiki 缺失或为空时仅告警。

它是只读检查：不修改文件、不读取或写入 `raw/`、不接入全库 lint，也不导出 Anki。卡片标题带“为什么”“如何”这类问词，或以问号结尾，都算问题式标题。

## 捞论断用的向量模型

可选。不装，overview「挑论断」把标题全部读一遍。

模型用 Qwen3-Embedding 系列，在本机跑，论断不会传出去。按显存选：

| 模型 | 文件大小 | 适合 |
|---|---|---|
| Qwen3-Embedding-4B | 8 GB | 显存 8 GB 左右，放不下的部分自动放进内存 |
| Qwen3-Embedding-0.6B | 1.2 GB | 显存更小，或没有独立显卡 |

1. 备一个装了 CUDA 版 torch、transformers、accelerate、numpy 的 Python。
2. 下载模型：

   ```bash
   <venv>/Scripts/python.exe -m modelscope.cli.cli download --model Qwen/Qwen3-Embedding-4B --local_dir <模型目录>
   ```

3. 在库的 `.claude/` 里放一个 `rewiki.local.json`。也可以放在库根目录或它的任一级上级文件夹，几个库共用一份的，放在它们共同的上级：

   ```json
   {"embed_model": "<模型目录>", "embed_python": "<venv>/Scripts/python.exe"}
   ```

第一次要给每条论断算向量，4B 在 8 GB 显存上每千条约一分钟；算过的存在 `.claude/staging/recall/`，以后只算新增和改过的。

## JSON 输出的固定字段

Agent 按这里写的字段读，不猜结构。

| 脚本 | 结构 |
|---|---|
| `lint.py --json <路径>` | `{pages, overall, checks: {检查名: {status, issues: [{level, file, issue}], …}}}`；`level` 和 `status` 取 `pass` / `info` / `warn` / `fail` |
| `ingest_status.py <一份>` | `{status, assertions, missing, relation_graph, logged}`；`status` 取 `new` / `incomplete` / `processed` |
| `ingest_status.py <多份>` | 上面的对象组成的列表，每项多一个 `digest`；判断不了的那份只有 `digest` 和 `error` |
| `pipeline_prep.py` 各子命令 | 见脚本里各函数的文档字符串；出错时只输出 `{error}`，退出码 1 |
| `pipeline_check.py` | `{maps, missed, orphans, multi, unresolved, broken_links, frame, blocking}`，`maps` 每项带 `csv_problems`（成员表 CSV 读不了的原因）；`blocking` 为真时退出码 1 |
| `digest_meta.py check` | `{digests, missing_author, missing_published, mismatches, series_variants}`；有 `mismatches` 时退出码 1 |
| `digest_meta.py check <整理稿...>`、`check --task <任务单>` | 纯文本：每份整理稿一行“通过”或“要补”，要补的几项和没填的作者、日期缩进列在下面；有“要补”的或找不到文件时退出码 1 |
| `digest_meta.py fill` | `{digests, planned, unchanged, failed, series_unified, applied}`；有 `failed` 时退出码 1 |
| `digest_meta.py place` | `{moves: [{from, to}], unplaced, problems, applied}`，执行时多 `pages_updated`；有 `problems`（文件名不唯一）时退出码 1 |
| `sync_member_props.py` | `{pages, missing, pointers, problems, applied}`，`missing` 每项 `{assertion, domain}`（CSV 里没有、属性里占了空位），`pointers` 是“图”列要改的指针表；`--check` 时有要改的页或指针表、有 `missing` 或 `problems` 退出码 1 |
| `split_signal.py` | `{source, groups, pairs, unmatched, unassigned}`；`groups` 每项带论断数、来源数和其中与别的整体共用的来源数，`pairs` 每对带链接、共用来源、多归属的计数和至多 5 个例子；只有参数或文件读不了时输出 `{error}`、退出码 2 |
| `card_check.py` | `{digests: [{digest, rows, by_kind, problems}], ok}`；`ok` 为假时退出码 1 |
| `ingest_check.py` | 纯文本：每份整理稿一行状态，下面是它的关系图问题和红灯、黄灯，最后一行是全库别处的红灯个数；整理稿出错、关系图有问题或有红灯时退出码 1 |
| `workflow_runs.py models` | `{run, agents, mismatches, interrupted, api_errors, by_phase}`；有 `mismatches` 时退出码 1 |
| `workflow_runs.py usage` | `{run, total, by_phase}`；每个阶段有 `agents`、`output`、`input`、`cache_write`、`cache_read`、`per_agent` |
| `workflow_runs.py estimate` | `{based_on, phases, total, note}`；`phases` 的键是 `digest`、`ingest`、`build`，没有样本的阶段 `per_agent` 和 `total` 是 `null` |

## 规则文档链接检查

```bash
python .claude/scripts/check_active_doc_links.py .
```

扫描入口文档（`CLAUDE.md`、`AGENTS.md`、根 `README.md`）、`changelog`、`.claude/skills`、`.claude/agents`、`.claude/contract.md` 中的本地 Markdown 链接，入口文档与 `.claude/**` 里反引号写出的 `.claude/` 路径，以及 `路径`「节名」这样的规则指针。运行/生成层（`wiki/`、`raw/` 等）按设计排除。退出码 1 表示存在断链。

## 约定

- **语言**：脚本注释和输出使用中文
- **位置**：所有脚本统一存放于 `.claude/scripts/`，`$PSScriptRoot` 向上两级到项目根
- **入口**：所有脚本应接受参数并可从命令行直接调用，而非硬编码路径
- **编码**：文件读写始终显式指定 UTF-8，避免 Windows 环境下中文乱码；从命令行跑一律 `python -X utf8`
