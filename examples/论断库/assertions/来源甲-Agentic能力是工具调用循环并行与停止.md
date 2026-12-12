---
title: "来源甲-Agentic能力是工具调用循环并行与停止"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链一／核心"
attribution:
  - "论断：支持①，模型只写出调用、由编排层执行，一次可以提几个互不相干的调用；依据里的演示是正文的例子"
last_updated: 2026-11-09
---

# 来源甲-Agentic能力是工具调用循环并行与停止

## 论断

从工具使用的角度，Agentic Intelligence意味着：善于tool calling和agentic loops——把用户复杂的query或task分解、落到具体工具或function，复杂task很难靠单次工具调用完成，需要循环与外部工具集（环境）交互；效率上，模型可一次生成多个可并行的工具调用且过程要可靠；语言模型不直接执行工具，只生成调用，由编排层负责执行；在循环里要知道什么时候停止。

## 对手

认为复杂任务一次工具调用就能完成，或模型自己直接执行工具的理解。

## 依据

Demo消息流程：用户task以user身份放入chat history；循环中注册tools并生成assistant response，其中可含多个tool calls；追加到消息；没有tool calls就退出，否则用线程池并行执行，每个结果带tool call id以tool身份追加。讲者的Demo任务里有两件互不相干的事，和一件要等前两件做完的事：前两件可同时生成两个tool calls，第三件是下一轮单独的调用，做完后模型停下作答；工具按OpenAI官方function定义。GPT系列的一个小模型按这个次序完成；Kimi K2也完成任务，且在调用前输出解释内容。

## 条件

- 系统提示可显式提示可并行使用多个工具，但讲者认为经工具使用tuned的模型不需要。
- Kimi K2的message.content偶尔不为空，是解释当前要调用哪些工具及原因（据API文档，工具调用可能耗时，提前给用户一段描述性语句并以流式输出减少等待焦虑），GPT此处思考内容为空；讲者认为这类似ReAct风格（acting前有reasoning thoughts）；K2速度应该很慢，是讲者的判断。
- 为讲者依据博客和自写Demo的讲解，未外部核验。

## 反证

- 如果模型能不经编排层直接执行工具，或复杂任务可一次调用完成，这条要改成对应的实际机制。

## 来源说明

讲者的讲解与Demo。
