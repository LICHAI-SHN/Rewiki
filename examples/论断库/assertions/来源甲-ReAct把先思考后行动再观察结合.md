---
title: "来源甲-ReAct把先思考后行动再观察结合"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链一／核心"
attribution:
  - "论断：支持①，区分只想、只做、想一步做一步；条件限定“少出错”没有实验"
last_updated: 2026-11-09
---

# 来源甲-ReAct把先思考后行动再观察结合

## 论断

CoT是回答前先思考，Act-only是动作与环境观察循环，ReAct把两者结合：先思考为何采取动作，再调用工具、接收Observation，继续后续轮次，讲者认为这有助于降低幻觉、让动作更贴近环境反馈；讲者同时将现代模型描述为已学会回答前思考，不必再机械显式要求，仍以传统ReAct模板（`tools`、`tool_names`、`input`、`agent_scratchpad`，Question／Thought／Action／Action Input／Observation／Final Answer约定）说明机制；讲者推测ReAct也可能启发了后来GPT API的function calling，但这是推测。

## 对手

“ReAct只是提示词技巧、与后来的工具调用无关”的看法。

## 依据

讲者强调基础概念和原理的重要性，认为后来的现代Agent设计很多脱胎于早期工作。

## 条件

- “降低幻觉”是讲者看法，未给实验；其把ReAct放在2022年底／2023年初、function calling放在2023年6月，时间未另行核定，两者之间的研发因果没有确认。

## 反证

- 如果现代模型在不显式思考时工具调用质量不低于ReAct模板，这条要改成“显式模板收益有限”。

## 来源说明

讲者的概念讲解。
