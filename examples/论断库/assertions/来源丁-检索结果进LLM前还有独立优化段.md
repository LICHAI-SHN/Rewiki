---
title: "来源丁-检索结果进LLM前还有独立优化段"
type: assertion
sources:
  - "[[来源丁.md]]"
belongs_to:
  - "[[接资料]]"
chain_role:
  - "链二／核心"
attribution:
  - "论断：支持⑤，找到以后、交给模型之前还有一段单独的活"
last_updated: 2026-12-10
---

# 来源丁-检索结果进LLM前还有独立优化段

## 问题

改进 RAG 效果，除了优化索引和改写查询，检索结果送进模型之前还能做什么？

## 论断

Advanced RAG 在检索前的索引优化、查询优化之外，还有一段独立的检索后优化：位于向量库返回结果之后、上下文送入 LLM 之前，处理已检索到的文档如何重排、压缩后再交给模型。

## 条件

- 前提：基于向量库检索、再由 LLM 生成回答的 RAG 流程
- 不代表：归在这一段的技术都只在检索之后动手，RAG-Fusion 也扩写查询
- 没讲：各项检索后技术的效果、代价和选用条件
- 没讲：上下文压缩具体怎么做

## 对手

提升 RAG 效果只能在检索前下功夫，检索结果拿到后原样拼进提示词即可。

## 反证

- 如果对检索结果重排或压缩对回答质量没有可测的影响，改成：检索后环节只是可选的整理步骤，不构成独立的优化段。

## 依据

一张 Advanced RAG 总览图把优化分成三段，检索后一段被单独高亮：

| 阶段 | 位置 | 列出的技术 |
|---|---|---|
| 检索前：优化索引 | 原始数据（数据库、文档、网页）进入向量库之前 | Chunk optimization、Enhancing data granularity、Multi-representation indexing、Self-querying retrieval、Parent document retrieval |
| 检索前：优化查询 | 用户查询进入 Retriever 之前 | Multi query、Step-back、Decomposition、Semantic routing、HyDE、Routing with classifier |
| 检索后 | 向量库输出之后、进入 LLM 之前 | Re-ranking、Context compression、CrossEncoder reranking、RAG-Fusion |

查询的流向是：用户 → Query → 查询优化 → Retriever → 向量库 → 检索后技术 → LLM（同时接收 Prompt）→ Response 返回用户。原始 Query 另有一条线绕过检索直通 LLM，所以模型生成时同时看到原始问题和经过检索后处理的上下文。

检索后四项里，RAG-Fusion 和 CrossEncoder reranking 又归在重排序技术之下；RAG-Fusion 的机制见 [[来源丁-RAG-Fusion靠倒数排名合并多路检索]]。CrossEncoder reranking 没有可用的说明内容。

来源只有示意图，没有文字说明，也没有给出任何效果数据或对比实验；这条判断说的是流程中存在这样一段、它处理什么，不包含“做了检索后优化效果一定更好”的结论。

## 另见

- [[来源丁-RAG-Fusion靠倒数排名合并多路检索]]：检索后一段里唯一给出机制图的技术
