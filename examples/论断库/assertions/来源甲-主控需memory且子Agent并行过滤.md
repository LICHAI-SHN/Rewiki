---
title: "来源甲-主控需memory且子Agent并行过滤"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链四／核心"
attribution:
  - "论断：支持③，主控要把计划存到外面；支持④，子助手先挑一遍、另有一个专找出处"
last_updated: 2026-11-09
---

# 来源甲-主控需memory且子Agent并行过滤

## 论断

Lead agent（Opus 4）接收请求、做任务分解和委派，动态创建subagents各自搜索特定行业或类型的公司，工具包括web search、MCP工具、memory、run subagent和complete task；lead需要memory模块防止长流程中因上下文窗口限制而丢失信息（例如把最初的研究计划存入memory，后续对话很长也能retrieve，保持连贯性）；subagent并行搜索，博客称可将复杂搜索时间压缩90%，每个subagent内部是自循环——搜索、评估信息质量、决定下一步查询，直到满意，同时充当智能过滤器提炼关键信息；Citation subagent是专门负责把结果关联到原始网页的agent，增加最终报告的严谨性和可信度。

## 对手

认为lead agent只需分发任务、不必保存状态的设计。

## 依据

博客对架构的描述，讲者转述。

## 条件

- 90%为博客数字，未核验；该问题适合广度优先，不意味着所有研究任务都适合并行。

## 反证

- 如果去掉memory后长流程仍能保持连贯，这条要改成“memory非必要”。

## 来源说明

讲者的转述。
