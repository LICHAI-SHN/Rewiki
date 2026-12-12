---
title: "来源甲-LATS以消息历史为状态LLM扮演MCTS"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链一／扩展"
attribution:
  - "论断：支持⑦，给出模型自己出走法、自己打分的实例；用在小题上偏重，限定它的适用"
last_updated: 2026-11-09
---

# 来源甲-LATS以消息历史为状态LLM扮演MCTS

## 论断

LATS（Language Agent Tree Search）让语言模型扮演MCTS的环节：消息历史就是状态，Selection基于UCB综合探索与利用选当前层节点，Expansion让模型generate N个响应、各为子节点，Evaluate用reflection打分直接得value而不roll到终局（没有显式simulation），BP与经典MCTS相同沿父节点更新平均值；节点保存messages和reflection，实例化节点时自动触发BP；讲者认为用在演示的那类小计算题上偏重，只是为更好消化MCTS；模型能力直接影响效果，reflection的分数与文本直接决定评估质量。

## 对手

“用LLM agent做MCTS必然是搜索的好办法”的看法。

## 依据

讲者感觉所试的reasoning model在工具调用时机、指令跟随、reflection推理上好于非推理模型，但两组类型不同，不好直接比；有的模型能一次生成多个候选但解比较差，有的一次只生成一个，讲者认为接口可能不支持一次生成N个，示例中因每次只有一个子节点而UCB都一样，形成一条线，最终得到评为满分的解。

## 条件

- 解是否正确存疑；演示中途换过模型。
- 讲者认为所用示意图里的第三、四步其实合在一起；什么问题适合MCTS求解，他没有定论。
- 未外部核验。

## 反证

- 如果在同一任务上用普通多次采样加打分得到同样好的解，这条要改成“树搜索结构无额外收益”。

## 来源说明

讲者依据LATS论文和LangGraph官方实现的改造演示。

## 关联断言

- `佐证` — [[来源甲-树搜索的有效性取决于评分与剪枝]]，因为：LATS 靠模型反思打的分决定往哪条路走，分数直接决定评估质量，支持“关键在评分”
  ﹂来源：2026-12-12 overview 搭流程 链一
