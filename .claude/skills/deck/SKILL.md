---
name: deck
model: opus
effort: medium
description: 从 Overview 选论断出 Anki Core Deck（卡面字段直接成卡），或消费已验收的 Exam Gap Report 生成自适应制卡候选；用户要时导出 .apkg 牌组包到 AnkiDroid 复习。触发词：/deck、制卡、Anki、AnkiDroid、apkg、间隔重复、重复。
user-invocable: true
---

# deck：可被情境调用的卡片

卡片要训练的是从线索调用机制、关系和边界，不是背答案。正面是论断回答的问题，背面是「论断」一节连同它的边界：不能推出什么、什么情况下要改判。

| 模式 | 入口 | 来源 | 写到哪 |
|---|---|---|---|
| Core | `/deck <领域名>` | Overview 及选中的论断、概念卡 | `decks/{领域名}.md`，和图在同一个文件夹里 |
| 候选卡 | `/deck --adaptive --from-exam <记录路径>` | 已完成对照的 Exam 记录 | 只追加到该记录的 `## 候选卡` |

用户说“制卡”时，本次 Exam 有 Gap 就用候选卡模式，否则用 Core。

## Core

**前置**：`overviews/{领域名}.md` 存在且含逻辑链，否则提示先 `/overview`，本次不生成。

**一张卡就是一条论断**：正面是论断的「问题」，背面是「论断」、「条件」里的“不代表”和「反证」，原样抄自卡面，由 `deck_build.py` 抄，模型不改写。卡面写法见 `.claude/contract.md`「论断」。

**选卡**：读 Overview 全文，从成员论断里挑会改变判断的，优先主干判断、跨链桥接处的论断、容易误用边界的论断和有价值的竞争解释。不按节点或链平均配卡。首次通常 4–8 张，这只是复习负担的软预算。说明优先覆盖了什么、暂未覆盖什么。卡面既没有“推不出”也没有「反证」的论断出不了卡，换一条或报告。

**写计划**：写到 `.claude/staging/deck/plan.json`，格式见 `.claude/scripts/deck_build.py` 文件头，链名用 Overview 的逻辑链名。旧结构的论断没有「问题」节，由模型在计划里补一句 `question`，写法同卡面的「问题」：读者会遇到的疑问或情境，不是把「论断」一节改成问号，50 字以内。

**出卡**：先跑 `python .claude/scripts/deck_build.py .claude/staging/deck/plan.json` 看预览，没问题再加 `--apply` 写进 `decks/{领域名}.md`。文件结构见 `references/deck-overview.md`。

**更新已有文件**：

- 计划里只放新入选的论断，已经有卡的论断脚本会跳过。
- 旧 Deck 里由模型按 Overview 写的卡、用户的手工卡和手工改动、`<!--ID: n-->` 一律保留。
- 论断卡面改了以后要不要重抄那张卡，报告给用户定，不自动覆盖。

**收尾**：运行 `python .claude/scripts/deck_check.py --path {Deck 路径}`，追加 log，运行 `python .claude/scripts/build_index.py`。交给用户审阅，生成文件不等于已进 Anki。

## 候选卡

**前置**：记录在 `exams/{YYYY-MM-DD}-{领域}/record.md` 或用户指定的路径，已完成对照并有 `## Gap`。只读本次授权的记录，用户原文是误差数据，不是知识来源。

**选 Gap**：对领域或现实任务重要、能靠关系重建或变式练习修复、`知识状态` 为可靠或有条件、有明确回源。存疑或冲突的转为知识库疑点，不制卡。

**写候选**：格式见 `.claude/skills/exam/references/exam-record.md`「候选卡」。背面以 Overview 和论断为事实依据，不抄用户的错误答案。一张卡只处理一个缺口。

用户确认后才合并进正式 Deck：缺口对应一条论断的，把这条论断放进计划用 `deck_build.py` 出卡；对应不到单条论断的，按候选卡原文追加到对应的链下。

## 导出到 AnkiDroid

Deck 导成 `.apkg` 牌组包，用户拿到手机上的 AnkiDroid 导入后复习。导出由用户发起。

- 预览：`python .claude/scripts/deck_export.py`（全部 Deck）或加文件路径，列出每张卡是新增还是按 ID 更新，不写文件。
- 导出：用户要时加 `--apply`：没有 ID 的卡先写回 `<!--ID: n-->`，再生成 `.claude/staging/deck/{牌组名}.apkg`，多份 Deck 合成一个包，以库名命名。追加 log 一条 `Deck`，写导出了几张、新写回几个 ID。
- 牌组是 `领域::链名`，`###` 标题是正面，下面到下一个 H1–H3 之前是背面，`相关:` 里的双链只显示页面名。
- 同一张卡重新导出，AnkiDroid 按 ID 覆盖内容、保留复习进度，所以 ID 行不要删，也不要抄到别的卡上。Deck 文件里删掉的卡，要在 AnkiDroid 里手工删。

## 暂停点

| 场景 | 行为 |
|---|---|
| 覆盖与复习负担有实质取舍 | 给出优先集合，等用户裁决 |
| 候选卡的记录没有完成对照 | 先完成 Exam，暂不制卡 |

## 完成标准

- 每张新卡对应一条论断，正面是问题，背面是「论断」一节、不代表、反证和回源，和卡面一致。
- 卡片按判断价值选出，说明了未覆盖项。
- 用户已有的卡片和 ID 都在。
- `deck_check.py` 通过；用户没说，不跑 `deck_export.py --apply`。
