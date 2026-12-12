---
title: "来源甲-logprobs让输出置信度可量化"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[验收]]"
chain_role:
  - "链B／核心"
attribution:
  - "「论断」接口可返回每个词的概率，支持链二③把握读得出来；分类例子说明只给标签看不出犹豫"
last_updated: 2026-11-09
---

# 来源甲-logprobs让输出置信度可量化

## 论断

OpenAI API设logprobs为true会打印每个output token的log p，top logprobs可额外返回当前位置其他高概率token（上限0到5），P=exp(log p)，log p小于等于0、越接近0概率越接近1；由此可定量感知模型回答的置信度，并可做简单判断（如true的概率小于90%时认为不自信）；模型是自回归的，句子log P(S)是各token log p之和，也可取token平均；分类任务（把新闻标题分为technology、politics、sports、arts）只输出类别时看不出自信程度，设logprobs和top 2可看到分歧：第一个标题technology约100%、第二个politics约100%，第三个标题（同时含体育和艺术词）art与sports有微弱分歧；GPT-4o mini对第三个更不集中（art约98%），GPT-4o给art的概率在99%以上，讲者据此认为GPT-4o预测分布更集中。

## 对手

“模型只输出标签就够，不需要概率”的用法。

## 依据

讲者的演示；工具函数重要参数是logprobs和top logprobs，默认模型GPT-4o-2024-08-06。

## 条件

- GPT-4o mini给art的概率前后说法不一；top logprobs中第二项是前面加空格的同一个词，属tokenization细节；演示为OpenAI API在当时的行为，未外部核验。

## 反证

- 如果logprobs与实际正确率无关系，这条要改成“logprobs不代表置信度”。

## 来源说明

讲者的讲解，没有外部核验。
