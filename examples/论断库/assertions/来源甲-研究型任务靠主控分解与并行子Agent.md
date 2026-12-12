---
title: "来源甲-研究型任务靠主控分解与并行子Agent"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链四／核心"
attribution:
  - "论断：支持①，开放的研究由主控拆开、子助手各有窗口各查各的；90.2% 比的是什么，在⑤里细说"
last_updated: 2026-11-09
---

# 来源甲-研究型任务靠主控分解与并行子Agent

## 论断

Anthropic的多智能体研究系统靠关注点分离获益：deep research是开放式问题，难以预先定义步骤、很难hard code固定路径，研究通常是动态、路径依赖的；lead agent分解任务并动态spawn子agent，每个子agent有独立工具、提示词、上下文窗口和探索轨迹，避免路径依赖、可独立完成调研；博客称内部评估显示该系统在广度优先、需同时追求多个独立方向的查询上卓越，用Opus 4作lead agent、Sonnet 4作subagent的系统比基于Opus 4的单智能体提升90.2%；讲者归纳其有效的主要原因是极大扩展了可用token（每个subagent各有上下文窗口、只研究自己的subtopic），某种意义上也是test-time scaling，同时要考虑效率和经济性，简单话题不要花太多token。

## 对手

“单个agent加长上下文就够”的看法。

## 依据

博客"How we built our multi-agent research system"；示例query：列出某年某国从事AI智能体的公司，要求至少100家，并提供名称、网站、产品、业务描述等字段；讲者赞赏其用词“搜索的本质是压缩”。

## 条件

- 90.2%等数字来自所读博客，未外部核验；“test-time scaling”是讲者的类比。
- 与[[来源乙-子代理独立上下文不继承主会话]]、[[来源乙-协调者独占创建与派发权限]]相关。

## 反证

- 如果在同样总token预算下单智能体的结果不低于多智能体，这条要改成“多智能体收益主要来自token扩展”。

## 来源说明

讲者的讲解，没有外部核验。
