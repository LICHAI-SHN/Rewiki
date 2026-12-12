<div align="center">

# Rewiki

**把多源、多维度的材料，重新编译成一张看得见主轴的知识地图，帮你修正直觉**

*Recompiles multi-source, multi-angle material into one falsifiable map with a visible main line, and helps you correct your intuition — an LLM-maintained Markdown wiki.*

[![License: MIT](https://img.shields.io/badge/rules-MIT-blue?style=flat-square)](LICENSE)
[![Examples: CC BY-NC-SA 4.0](https://img.shields.io/badge/examples-CC%20BY--NC--SA%204.0-lightgrey?style=flat-square)](examples/LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square)](https://www.python.org/)
[![Tests](https://img.shields.io/github/actions/workflow/status/LICHAI-SHN/Rewiki/test.yml?label=tests&style=flat-square)](.github/workflows/test.yml)

[两种库](#两种库) · [论断库](#论断库两种库共用) · [主干库](#主干库单一来源范围固定) · [增量库](#增量库全部论断持续输入) · [快速开始](#快速开始) · [示例库](#示例库) · [English](#english)

</div>

你有没有遇到过这种情况：围绕一个题目读了很多材料，越读越觉得它们相似，你中有我，我中有你。来源多，角度也多，各讲各的一面；碎片堆在一起，看不清主轴，也看不出这个问题是沿着怎样的路径一步步追问下来的。

读得多了，人会生出直觉：遇到新情况，还没细想，判断就先到了。直觉来得快，却是从读过的东西里压缩出来的。材料有偏，或者自己记岔了，判断就跟着偏，而且很难察觉。

Rewiki 解决的就是这个问题。它是一套给 AI Agent 用的规则、Skill 和脚本：你把多个来源、多个角度的材料放进一个文件夹，Agent 把它们拆开，重新编译成一个纯 Markdown 的知识库，你在关键处做裁决。材料不是一份一份各写一篇摘要，而是融合进同一批论断和同一张地图。

编译好的库还有一个用处：反过来修正直觉。库里每个主张都写明在什么条件下成立、反对的是哪种说法、遇到什么情况就该改。凭直觉下了判断，就回到库里核对：它依据哪个主张，条件满不满足，该改的情况出现了没有。

| 读的时候 | 编译之后 |
|---|---|
| 同一个意思在不同材料里反复出现 | 同一个主张只有一页，各处的依据和来源并在一起 |
| 每份材料都只讲了一部分 | 一份缺的环节由另一份补上；都没讲到的，列成未关闭问题 |
| 碎片很多，看不清主轴 | 主张排成逻辑链，每张地图回答一个核心追问 |
| 看不出问题是怎样一步步展开的 | 地图按由来、现状、走向作答，链上每一步写明凭什么推到下一步 |

**[在浏览器里读示例库 →](https://lichai-shn.github.io/Rewiki/)**（不用安装）

![一张地图：资本配置与留存检验](.github/assets/site-overview.png)

## 两种库

论断是库里最小的单位：一页写一个判断，要立得住，也要驳得倒。论断只存一份，地图分两种库来建。区别在论断的范围：

| | 主干库 | 增量库 |
|---|---|---|
| 收哪些论断 | 单一来源：一位作者、一部书、一档访谈 | 全部论断，不限来源 |
| 会不会增加 | 范围固定，通常不再增加 | 新素材持续输入，一直增加 |
| 主轴照什么排 | 来源自己的体系 | 做一件事的步骤 |
| 一组图是什么 | 一个来源一组 | 一件事一组，叫一条脉络 |
| 说法不一时 | 看前后哪里变了 | 看几家各凭什么 |
| 示例 | 巴菲特股东信、毛选 | 做智能体 |

范围固定，就照来源自己的体系排。来源不断增加，哪一家的体系都装不下，就用做事的步骤当主轴。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/flow-dark.svg">
  <img src=".github/assets/flow-light.svg" alt="原稿经 /digest 成整理稿，经 /ingest 成论断，都在论断库；单一来源的论断建主干库，全部论断建增量库">
</picture>

原稿、整理稿、论断放在论断库，两种库共用，到建图才分开。

同一条论断，两种库都可以收。巴菲特说买喜诗糖果时，最要紧的是看出它还能提价：在股东信那组图里，它讲什么生意值得拥有；在讲投资的图里，它讲一家公司值多少钱。文件只有一份，改一处，两边都更新。

## 论断库：两种库共用

素材不管以后进哪种库，都先走同样三步：

| 环节 | 做什么 | 关键设计 |
|---|---|---|
| **原稿** `论断库/sources/` | 收素材 | **只读。** 不改、不删、不移动，后面每一步都能回到原文核对 |
| **整理稿** `/digest` | 一份素材写一份结构化笔记 | **压缩语言，不丢证据。** 照原文顺序，保留案例、数字、限定和讲者的分歧，不添加解释 |
| **论断** `/ingest` | 一个驳得倒的主张写一页 | **每项重要主张都有去处。** 新建一页、已有页覆盖、并进某条论断的依据，或写明为什么不建 |

后面的环节都在整理稿上工作，这里丢掉的很难补回来，所以整理稿不写成摘要。

漏掉的主张不会报错，所以 `/ingest` 先列清单，拿整理稿的「核心结论」逐条核对，再写页面。每条的去向记在整理稿末尾，由脚本检查。

### 一段话变成一条论断

巴菲特 1983 年致股东的信里，有一条讲留存收益：

> We feel noble intentions should be checked periodically against results. We test the wisdom of retaining earnings by assessing whether retention, over time, delivers shareholders at least $1 of market value for each $1 retained. To date, this test has been met. We will continue to apply it on a five-year rolling basis. As our net worth grows, it is more difficult to use retained earnings wisely.

编译成：

```markdown
## 问题
公司把盈利留着不分，怎么判断这样做对股东是明智的？

## 论断
留存收益是否明智要用结果检验：一段时间内每留存 1 美元，是否为股东带来至少 1 美元市值；
净资产越大，越难明智使用留存收益。

## 条件
- 前提：按滚动五年检验，不看单年
- 不代表：达标就说明每一笔留存都用得好
- 没讲：检验不达标时是否改为分红

## 对手
盈利留在公司里再投资，天然就为股东增加价值，不需要检验。

## 反证
- 如果市值长期与内在价值脱节、让检验误判留存效果，改成：以内在价值增长检验留存。
- 如果净资产大幅增加后留存回报不降，改成：规模不妨碍明智使用留存收益。
```

每条论断写明五样：问题、主张、条件、对手、反证。“没讲”记原文留下的空白。后面还有依据，指到哪一年的信。[看完整的一页](<examples/论断库/assertions/资本配置与留存检验/1983-留存收益须每1美元换回1美元市值.md>)

同一个主张只有一页。新素材讲到同一主张，就并入依据和来源；说法不同，新建一页；明显否定旧论断，停下来问你。

## 主干库：单一来源，范围固定

以巴菲特股东信为例：57 封信，编成 1116 条论断、8 张地图，另有概念卡和一份全库框架。

### 从论断到地图

上面那条论断是一条 5 步逻辑链的起点，箭头写明凭什么推到下一步：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/chain-dark.svg">
  <img src=".github/assets/chain-light.svg" alt="① 留存用结果检验，分别推到 ② 受限收益不在检验之内、③ 整体回报会掩盖逐笔失败、④ 配置越关键 CEO 越没练过、⑤ 压低当期利润的支出也按每美元算">
</picture>

这条链收了 12 条论断，出自 9 封信。它属于地图[《资本配置与留存检验》](<examples/主干库/巴菲特股东信/overviews/资本配置与留存检验.md>)：10 条链，157 条论断，出自 48 封信。地图开头直接回答核心追问，并注明材料有多大把握：

| 追问 | 回答 | 材料有多大把握 |
|---|---|---|
| 留还是分 | 按留存检验：留存资本的增量回报不低于股东自己在外面能拿到的回报才留，不达标就分配或回购；维持经济地位必须留下的受限收益不在可选之列 | 同一讲者 1981–1984 年反复论证，2012 年用算例补上“分红不如自行卖股”；没有独立来源 |
| 投到哪里 | 跨行业比较，把再投资机会有限的业务的现金调出去；整购和部分股权按比例价格比较，股价低于内在价值时回购，回购排在前两条路之后，分红排在最后 | 同一讲者多年一致；芒格 2014 年一章也肯定了综合企业形式和收购方法的作用；回购的排序到 2021 年才明说 |

### 主干库的三处关键设计

**1. 分图：照来源自己的体系分。** 一个 Agent 先后用两种方法各分一遍：归纳从论断之间的关系往上聚，演绎从总框架往下放。两份分法逐条比对，争的是原文，回原文定；争的是用途，交你裁决。分歧和依据都写进 `disputes.md`。

**2. 前后对照：矛盾和空白都留着。** 1980 年和 1984 年的信说低价回购是最确定的资本用途，2021 年的信却把它排在扩大控股企业、买入部分股权之后。前者讲把握，后者讲机会的规模，两句都成立，地图把它们并排写清。所有信都没回答的，列进「未关闭问题」，写明出现什么材料、要改哪一步。

**3. 全库框架：拼出整套想法。** [`frame.md`](<examples/主干库/巴菲特股东信/frame.md>) 写这个来源总的在回答什么、几张图怎么排、从哪读起，还有单看一张图得不到的判断。例如：

> 浮存金只有同时满足三个条件，才转化为每股内在价值：承保纪律让它的成本低于其他融资渠道；财务实力保证逆境中不会被迫变现；资本配置按留存检验把它投到价格相对价值最便宜的地方。

这句由四张图合起来得到，标「审阅合成」，并注明依据都来自同一讲者。

## 增量库：全部论断，持续输入

素材一直往里装。装进来的东西能帮你做成哪几件事，就冒出哪几条脉络；每条脉络照做事的步骤建图。

| 层 | 是什么 | 例子 |
|---|---|---|
| **论断库** | 装进来的全部论断，不分来源 | 11707 条 |
| **脉络** | 这些论断能帮人做成的一件事 | 投资、写软件、做智能体等八条 |
| **图** | 这件事的一步 | “做智能体”七步七张图：定活、接资料、接工具、搭流程、管记忆、验收、改进 |

### 一条脉络怎么长出来

以“做智能体”为例：库里 11707 条论断，最后有两百多条进了它的七张图。

**1. 装。** 只装你认可的素材，来源不限。脉络不用事先定，你装什么，以后就冒出什么。

**2. 冒。** 每份素材问同一句：照着它做完，手里多了什么？答案相同的聚成一条脉络。库里有一批素材都在教人搭助手，做完手里多了一个能干活的助手，“做智能体”就这样冒了出来。排不出步骤的，比如一些看问题的方法，先堆着，照样能提问查到。

**3. 定步骤。** 两个 Agent 独立出稿。一个想象有人把这件事从头做到尾，排出步骤：每一步要交出一样东西，后一步要用得上前一步交出的。另一个不知道有步骤这回事，只看论断自己怎么聚成团。两边一对，聚成了团、步骤里却没有位置的，就查是不是漏了一步，“改进”就是这样补上的。最后由你定。规则见 [proposal-team.md](.claude/skills/overview/references/proposal-team.md)。

**4. 找。** 这条脉络自己的论断直接拿来。再拿每一步的问题，到别的脉络和主干库里找用得上的，由 AI 逐条挑。库太大时，可以先用 RAG 缩小范围；图写完，再查一遍漏。

**5. 建图。** 一步一张图。几家说法不同，并排写清各凭什么。比如“资料查准了，回答就没问题了吗”：

| | 一种说法 | 另一种说法 |
|---|---|---|
| 判断 | 查找做好了，回答通常问题不大 | 查到了，回答照样可能没有根据 |
| 讲的是 | 先修哪里 | 修好以后还剩什么 |

地图不替你选边。它写明两边次序上不冲突，争的是剩下的毛病有多少；也写明怎样分高下：把资料查对了的题单独挑出来，看还答错几道。

哪一步没有材料，就留着空位，标「缺材料」，不拿模型的常识补。

几张图由一份全库框架串起来：每一步的回答按先后连成完整的答案，再加上单看一张图得不到的判断，例如：

> 开工前写下的“怎样算合格”，后面三步都要拿来用：搭流程靠它决定什么时候停，验收靠它出题判分，改进靠它比新旧两版。

## 快速开始

### 需要什么

| 工具 | 版本 | 用途 | 检查 |
|---|---|---|---|
| AI Agent | Claude Code；其他 Agent 见 [AGENTS.md](AGENTS.md) | 执行规则和 Skill | `claude --version` |
| Python | 3.10 及以上，只用标准库 | 索引、检查脚本 | `python --version` |
| Obsidian | 可选，推荐 | 读编译好的库 | — |

### 建你的第一个库

```bash
git clone https://github.com/LICHAI-SHN/Rewiki.git my-wiki
cd my-wiki
```

仓库本身就是一个空库：

```text
论断库/
  sources/       原稿，只读
  digest/        整理稿
  assertions/    论断，两种库共用
主干库/{来源}/   一个来源一组图
增量库/{脉络}/   一件事一组图
index.md         总目录，脚本生成
log.md           操作日志
```

每组图的文件夹里有框架页 `frame.md`、地图 `overviews/` 和概念卡 `concepts/`，建图时才出现。仓库里的 [examples/](examples) 就是照这个结构排好的一个库，装着三组图。

把书、文章、访谈文字稿存成 Markdown 或纯文本，放进 `论断库/sources/`；也可以用 `/research` 联网找，你勾选后才收。然后在这个文件夹里打开 Agent：

```text
/pipeline
```

1. 它整理素材、抽论断，交给你一份分图方案。回复“确认”，或改判其中几项。
2. 它建图。读完地图回复“确认”，它把论断归位、补上论断之间的关系。
3. 用 `/query <问题>` 提问。

**建增量库多一步。** 论断抽完以后，Agent 先提出素材分成哪几条脉络，你确认了，再一条一条地出分图方案。

想先看现成的库，打开 [examples/](examples)。要在里面用 `/query`，把根目录的 `.claude/`、`CLAUDE.md` 和 `AGENTS.md` 复制进去。

### 多个库共用一套规则

规则在一个仓库里改，用 `tools/sync_vaults.py` 推到旁边的多个库：

```bash
python -X utf8 tools/sync_vaults.py init 新库名   # 在上一级的 知识库/ 下建一个新库
python -X utf8 tools/sync_vaults.py check         # 看各库的规则是否一致
python -X utf8 tools/sync_vaults.py push          # 把规则推到各库，先备份
```

## 命令一览

| 命令 | 做什么 |
|---|---|
| `/pipeline` | 从新素材一路跑到分图提案，裁决后建图，确认后落位 |
| `/research` | 按一张图的未关闭问题，或一个问题，联网找候选素材；点名的候选可以打开全文核对 |
| `/digest` | 素材写成结构化整理稿 |
| `/ingest` | 整理稿编译成论断 |
| `/overview` | 提出边界，创建或修订领域逻辑地图 |
| `/concept` | 从逻辑链提概念候选，你筛选后建卡 |
| `/query` | 向库提问，答案带出处 |
| `/deck` | 从地图选论断出 Anki 卡，导出 `.apkg` |
| `/exam` | 出题检验理解和迁移，也练直觉 |
| `/lint` | 全库结构检查 |

总纲在 [CLAUDE.md](CLAUDE.md)，页面格式在 [contract.md](.claude/contract.md)，每个命令的步骤在 `.claude/skills/<命令>/SKILL.md`。

## 常见问题

**为什么不直接问 AI？** 只想要几个答案，把原文交给 AI 就够了。建库不是为了让 AI 答得更准，是给你自己读和用：

- 直接问，得到的是一段答案，问完就散；库里是一张图，从头读到尾，看得见来龙去脉。
- 答案对不对，难核对；库里每句话点得开依据，也写明什么情况下不成立。
- 同样的错，下次问还会再犯；库里改一处，以后都照改过的来。
- 几家说法不一，每次都得重新问清；库里并排留着，写清各凭什么。

**跑一遍要多少钱？** 看素材多少和模型档位。先拿两三份素材试一次，看实际用量。想省钱，把整理、抽论断换成便宜的档，建图留在强模型上；模型写在各 SKILL.md 的 frontmatter 和 `.claude/workflows/pipeline.js` 的 `MODELS`。

**某条论断不对怎么办？** 告诉 Agent 哪一条、错在哪、该怎样。它复述一遍，你确认后才改，原因记进这一页的「修正记录」。牵到地图、整理稿或要删整条的，它只列出来，等你定。

**只能用中文吗？** 规则要求用简体中文写作。换语言要改 `CLAUDE.md` 里那一句和各模板的节名，检查脚本认节名，要一起改。

**用什么读？** 推荐 [Obsidian](https://obsidian.md/)：双链、脚注、逻辑图直接显示，不用装插件。其他编辑器也能读，只是 `[[双链]]` 不能点。

## 示例库

[examples/](examples) 是一个装着三组图的库：两组主干库，一组增量库，共用一个论断库。

| 库 | 素材 | 内容 |
|---|---|---|
| [巴菲特股东信](examples/主干库/巴菲特股东信)（主干库） | 巴菲特 1957—2026 年的信，57 封（英文） | 整理稿、论断、地图、概念卡、全库框架；原信不附，见伯克希尔官网 |
| [毛选](examples/主干库/毛选)（主干库） | 《毛泽东选集》一至四卷和第五卷，229 篇 | 整理稿、论断、地图、概念卡；原文不附 |
| [做智能体](examples/增量库/做智能体)（增量库） | 讲怎样搭 AI 助手的视频和笔记 | 论断、地图、全库框架；整理稿和原文不附 |

示例库是 AI 编译的学习笔记，记的是原文主张了什么、依据是什么，不代表编者的立场。原文里的数字和史实没有逐条外部核验。

在线的示例库从巴菲特股东信带起：可以从全库框架读起，也可以挑一张图，顺着逻辑链点进论断，再点到整理稿。成员表是同名 CSV，站上不显示，在[仓库](examples/主干库/巴菲特股东信/overviews)里看。

| 首页 | 一条论断：1983 年的留存检验 |
|---|---|
| ![展示站首页](.github/assets/site-home.png) | ![论断页](.github/assets/site-assertion.png) |

## 许可证

规则、Skill 和脚本按 [MIT](LICENSE) 许可。`examples/` 下的示例库内容按 [CC BY-NC-SA 4.0](examples/LICENSE) 许可，原素材的权利归原作者。

## 作者

[LICHAI-SHN](https://github.com/LICHAI-SHN) 设计并维护。问题和建议请提 [Issue](https://github.com/LICHAI-SHN/Rewiki/issues)。

## English

Read enough about one topic and the sources start to blur: they come from many places and many angles, each covers one side of the picture, and the fragments never add up to a main line or a path of questions.

Reading a lot also gives you intuition, a fast judgment before any reasoning. But intuition is compressed from what you have read; when the sources are skewed or you misremember them, it drifts without your noticing.

Rewiki is a set of rules, skills and scripts for AI coding agents (Claude Code first; see [AGENTS.md](AGENTS.md) for others) that recompiles such material. Drop books, articles or transcripts from any number of sources into `论断库/sources/`, and the agent compiles them into a plain-Markdown wiki: each source becomes a structured digest, each important claim becomes an assertion card with its question, conditions, opposing view and falsifiers, and assertions are chained into domain maps that you approve. Sources are fused rather than summarised one by one: the same claim from different sources lands on one card, a gap in one source is filled by another, and each map answers one core question, states how far the material supports the answer, and lists the open questions the material cannot settle, including places where sources written years apart disagree.

The compiled wiki then turns back on your intuition. Every claim records the conditions under which it holds, the view it opposes, and what would prove it wrong. After judging by intuition, check against the wiki: which claim backs the judgment, whether its conditions are met, whether a falsifier has turned up. You can also query the wiki and export Anki decks.

There are two kinds of map sets, and one wiki can hold both. They differ in which claims they cover and whether that set keeps growing. A **trunk set** (主干库) covers a single source, such as an author, a book or an interview series. Its scope is fixed, its claims rarely grow once compiled, and its maps follow the source's own system. An **incremental set** (增量库) is open to every claim in the wiki, whatever the source, and keeps taking in new material. No single source's system can hold that, so its maps follow the steps of doing a task.

The rules and all generated pages are written in Simplified Chinese. The main example compiles 57 of Warren Buffett's letters (1957–2026) into 1,116 assertions and 8 maps: [examples/主干库/巴菲特股东信](examples/主干库/巴菲特股东信), also readable in the browser as a [live example](https://lichai-shn.github.io/Rewiki/). A second example compiles 229 texts from *Selected Works of Mao Tse-tung* into 1,521 assertions and 14 maps: [examples/主干库/毛选](examples/主干库/毛选). A third, organised around the task of building an AI agent, draws on public videos and notes: [examples/增量库/做智能体](examples/增量库/做智能体).
