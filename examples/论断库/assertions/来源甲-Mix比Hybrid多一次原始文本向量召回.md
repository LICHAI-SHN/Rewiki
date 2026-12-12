---
title: "来源甲-Mix比Hybrid多一次原始文本向量召回"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接资料]]"
chain_role:
  - "链二／扩展"
attribution:
  - "论断：细化③，分清关系网查法和再加一路原文查法"
last_updated: 2026-11-09
---

# 来源甲-Mix比Hybrid多一次原始文本向量召回

## 论断

按来源描述，Naive对query和原始chunk做embedding、按向量余弦相似度检索文本；Hybrid结合local和global图谱信息，不另行直接对原始文本chunk做向量召回；Mix是Hybrid加Naive，在图谱召回之外再加一次原始文本向量检索；Hybrid仍使用实体和关系向量，不等于完全不用向量，也不等于最终context不能带回图谱关联的原文。

## 对手

把Hybrid与Mix当作同一条路径的混用。

## 依据

来源以三栏表对比三种模式的召回路径，并建议自己比较不同模式。

## 条件

- 来源没有给出胜负或评测数字；未查看源码。

## 反证

- 如果查看源码发现Hybrid同样做了原始chunk的向量召回，这条要改成相应实现。

## 来源说明

讲者对展示版本的描述。

## 关联断言

- `前提` — [[来源甲-双层关键词对应具体实体与宽泛主题]]，因为：Hybrid 就是把那一页讲的 local 和 global 两路合起来，Mix 在它上面再加一路
  ﹂来源：2026-12-12 overview 接资料 链二
