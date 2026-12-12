---
title: "来源甲-chat模板只在content为空时解析工具"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链一／核心"
attribution:
  - "论断和依据：支持⑥“对话怎么拼回去”一行，漏拼调用造成反复调用；也是本链洞见的主要例子"
last_updated: 2026-11-09
---

# 来源甲-chat模板只在content为空时解析工具

## 论断

DeepSeek V3的chat template只在assistant的content为空时才解析tool calls begin和end，而模型调用工具时content往往不为空，于是tool call被丢掉，模型看不到自己已调用过工具、只看到tool output，就觉得自己没调用过而重复调用工具；V3-0324改为只要assistant存在tool calls且不为空就解析，不再关注content，修复了重复调用；讲者认为不应仅靠修改模板解决V3的工具使用问题，但原始模板至少有严重bug。

## 对手

认为重复调用工具只是模型能力问题的看法。

## 依据

函数调用的基本流程：system prompt告诉模型有哪些工具及参数，user提出与工具相关的query，模型输出调用哪个函数和参数，用户执行后把结果放进tool消息，模型据此生成最终回答（OpenAI function calling文档图示也是这样）。Issue中用户查询纽约天气，模型返回content为空、tool calls含调用纽约天气的assistant消息，用户贴回tool消息，模型又问一次并持续重复；讲者构造的合成消息（其中assistant消息同时含tool call和content）经V3模板解析后assistant部分没有tool call，V3-0324则有。完整模板结构：tool calls begin／end外层包多个tool call begin／end，模型可一次生成多个；tool outputs同理。

## 条件

- 讲者也试过把content改成其他形式，难以构造出空，除非没有content属性；V3-0324官方说明对function calling有大改动。
- 未外部核验。

## 反证

- 如果在内容为空与不为空时模板都能保留tool call，这条要改成“模板不是重复调用的原因”。

## 来源说明

讲者依据模板和issue的讲解。
