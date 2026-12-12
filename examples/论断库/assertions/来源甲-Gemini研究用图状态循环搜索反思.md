---
title: "来源甲-Gemini研究用图状态循环搜索反思"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接资料]]"
chain_role:
  - "链三／核心"
attribution:
  - "论断：支持①④⑤⑥，另一套独立的循环，给出轮数设定、缺什么就再问什么，并支持③的带着出处走"
last_updated: 2026-11-09
---

# 来源甲-Gemini研究用图状态循环搜索反思

## 论断

Gemini开源的全栈Deep Research（前端React和Vite，后端LangGraph）用共享状态组织循环：generate query→并行web search→reflection→判断信息是否足够，不足时生成新的query继续搜索、足够或research loop超过最大值时生成答案；全局状态含messages、search query、web search结果、来源及原始URL、初始query数量、max research loops（后两者由前端传入）；默认模型配置——query generator用Gemini 2.0 Flash，reflection model可由前端传入，answer model用2.5 Pro（用最强模型生成最终answer），即按环节搭配不同模型；Generate query的结构化输出query list及理由，并行搜索用LangGraph的Send机制；Web search没有用LangChain model而是用Google自己的SDK，因为LangChain client不返回grounding metadata——metadata含grounding chunks（网页来源）和grounding supports（对应内容段，含起止位置），示例中十几个chunks对上几十个supports，处理包括把长URL转成短URL映射以节省后续token、取segment对应的citation并插入response相应位置；Reflection用reasoning model判断搜索内容是否足够并结构化输出是否足够、knowledge gap与follow up queries；Effort选项映射参数：medium默认都是3，high初始5个query、最大loop 10。

## 对手

认为Deep Research必须是复杂多Agent系统的看法。

## 依据

讲者运行make dev启动前后端（前端5173，后端LangGraph接口2024），并用Anthropic博客的复杂研究query测试；他建议带着问题读源码，从提示词工程、工作流和数据流三个角度学习。

## 条件

- 讲者认为实际跑起来结构和数据流很清晰；默认模型和参数是所读版本，后续版本可能不同；未外部核验。
- 与[[来源甲-固定并行意图路由动态分派各不相同]]相关。

## 反证

- 如果所读版本的默认模型或最大loop不同，这条要改成该版本的配置。

## 来源说明

讲者对开源项目的导读。
