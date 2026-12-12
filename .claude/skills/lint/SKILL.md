---
name: lint
model: sonnet
effort: medium
description: 知识库全局结构检查。扫描 wiki/，检查页面契约、结构性断链、归属与目录、Overview 成员表、断言的派生属性、index 是否过期、log 格式、inbox 积压和整理稿落位。当用户输入 /lint、/scan、/health 或要求"检查知识库状态"、"检查健康"时调用。
user-invocable: true
---

# lint：结构检查

运行 `python -X utf8 .claude/scripts/lint.py`，读 `.claude/scripts/lint_result.json`（字段见 `.claude/scripts/README.md`「JSON 输出的固定字段」），向用户报告。检查只看结构，内容是否充实、语义是否忠实不归它管。

## 检查项

规则的权威都是 `.claude/contract.md`，脚本只负责实现。

| 项 | 查什么 | 问题级别 |
|---|---|---|
| `contract` | YAML 能否解析，必填字段，`type` 与目录，强制节，数组项引号；论断有 `## 修正记录` 时，它是不是页面最后一节、每条有没有日期、节名和之前、理由、现在三项、是否按日期从早到晚、`last_updated` 是否不早于最近一条（没有这一节的论断不查，见 `.claude/contract.md`「修正记录」）；Overview 同名的成员表 CSV 存在且能读、没有重复成员，已有页面留着的成员表节只放查询块；Overview 的节序和论断脚注（引用和定义一一对应，定义在页尾，已有的图在各逻辑链一节里也算对；标来源的脚注只查有没有定义），3.4 之前建的图节序不同，只报黄灯 | 结构错 `fail`，格式 `warn` |
| `links` | 必须能到达的链接：frontmatter 里的引用、`## 关联断言`、成员表 CSV 的论断、嵌入；成员表 CSV 来源列的整理稿路径（每份从整理稿文件夹起到 `.md` 止，文件名里的空格、逗号照常认）和分隔符（只用 `；`） | 论断和引用 `fail`，整理稿路径和分隔符 `warn` |
| `orphans` | 既无入链也无出链的页面 | `warn` |
| `belongs` | 论断的 `belongs_to` 和成员表 CSV 双向一致，不看论断放在哪个文件夹；概念卡的归属与目录一致，和它的图在同一个文件夹库；指针表指到的论断都在、不重复、“把握”写法对，见 `.claude/contract.md`「指针表」 | 目录错、指针表的论断不在 `fail`，其余 `warn` |
| `props` | 论断的 `chain_role`、`attribution` 和各图成员表 CSV 一致，按图汇总，CSV 里缺成员、属性里占了空位的另报；指针表的“图”列和论断的 `belongs_to` 一致。见 `.claude/contract.md`「论断」「指针表」 | `warn`，修法是运行 `sync_member_props.py` |
| `mermaid` | 节点标签能不能画出来（没加直双引号的标签里有括号、花括号、竖线或直双引号就画不出来），wiki 页面和 `.claude/skills/` 里的示例图都查；wiki 里没用直双引号定界的标签全库合成一条；Overview 的边都有标签。写法见 `.claude/contract.md`「Mermaid」 | 画不出来 `fail`，其余 `warn` |
| `index` | `wiki/index.md` 和子目录 index 存在且未过期 | `warn` |
| `log` | 日期分组合法，条目格式和动作词符合契约 | 日期错 `fail`，其余 `warn` |
| `inbox` | 还没进任何一张图的论断数量，超过 30 天的数量 | `info` |
| `digest` | 填了作者的整理稿在不在按作者、系列定的位置，规则见 `.claude/contract.md`「整理稿的字段与位置」；没填作者的只计数 | 不在位置上 `warn`，没填作者 `info` |

`props` 的修法是运行 `python -X utf8 .claude/scripts/sync_member_props.py`，它只按 CSV 同步两个派生属性、填指针表的“图”列，不改知识内容；不带 `--check` 时会写文件，用户确认后再跑。CSV 里缺成员造成的空位，要先定这条论断归不归那张图，再改 CSV 或 `belongs_to`。整理稿不在位置上的修法：先运行 `python -X utf8 .claude/scripts/digest_meta.py place` 看计划，用户确认后加 `--apply`。

正文里指向未建页面的 `[[双链]]` 只计数，不算问题：早先的 ingest 给概念词打的双链会指向还没建的概念卡。

## 报告

按红、黄、蓝列出问题，附文件路径；再给总览（页面数、inbox 数）和建议的修复顺序。分清哪些是本次操作造成的，哪些是历史遗留。

## 修复

报告前不改任何文件。用户确认后才修复，关键修复按 `.claude/contract.md`「操作日志 log.md」记一条 `Fix`。index 过期直接运行 `build_index.py`。

lint 只修结构。用户说某条论断的内容不对，走 `.claude/skills/ingest/SKILL.md`「修正」。
