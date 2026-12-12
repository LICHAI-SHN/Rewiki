---
title: "来源乙-Agent有效输入由运行时组装"
type: assertion
sources:
  - "[[来源乙.md]]"
belongs_to:
  - "[[管记忆]]"
chain_role:
  - "链A／核心"
attribution:
  - "「论断」列出系统、历史、当前用户三部分，支持链一①每一轮现拼一份；「对手」“模型加一个循环”正是①反对的看法；当前用户部分带时间，支持⑤常变的放后面"
last_updated: 2026-11-09
---

# 来源乙-Agent有效输入由运行时组装

## 论断

Agent并非只由模型循环构成，其有效输入由运行时组装：系统部分含操作系统、Python版本、工作目录和行为规范，以及AGENTS（行为规范）、USER（用户信息偏好）、SOUL（个性价值观风格）、TOOLS（工具注意事项）等引导文件；历史部分含用户输入、模型输出、工具结果；当前用户部分还可带运行时时间、时区、channel、chat id及文本／图片内容。保存的信息不等于全部可见上下文。

## 对手

“Agent就是模型加一个循环”的理解。

## 依据

来源以OpenClaw的轻量Python实现nanobot（OpenClaw代码近百万行难读）为例，列出工具（定时任务、文件读写编辑、目录列举、MCP、消息、shell、spawn、网络搜索）、context、memory、skills、sub-agent和Agent loop；memory与skills最终也作为上下文传给模型。web search返回网页标题和URL而非全文，web fetch输入URL再抽取内容。shell有危险命令拦截，但来源未证明构成完备安全隔离。

## 条件

- 未检查nanobot或OpenClaw当前源码；两者细节不完全等同；“可以替换文件”只是讲者提议。
- USER、SOUL、MEMORY等只说明各个文件管什么，没有看过里面的实际内容。

## 反证

- 如果去掉引导文件和运行时信息，Agent行为不变，这条要改成“组装层影响有限”。

## 来源说明

讲者对nanobot架构的剖析。
