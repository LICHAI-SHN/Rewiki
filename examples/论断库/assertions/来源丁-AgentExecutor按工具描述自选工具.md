---
title: "来源丁-AgentExecutor按工具描述自选工具"
type: assertion
sources:
  - "[[来源丁.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链一／扩展"
attribution:
  - "论断和依据：支持④，给出一次照说明挑对、填对参数的运行；条件里的“描述含糊时没讲”限定④"
last_updated: 2026-12-10
---

# 来源丁-AgentExecutor按工具描述自选工具

## 问题

不自己搭图，自定义的工具能不能交给模型自行决定何时调用？

## 论断

自定义工具只给名称、描述和可选的参数 schema，交给 functions agent 和 AgentExecutor，模型就会按描述选工具、填参数，由执行器完成“模型—工具—模型”往返，不必手写路由。

## 条件

- 前提：模型支持 OpenAI functions 调用
- 不代表：能取代图对多步流程分支的显式控制
- 没讲：工具描述含糊或工具很多时模型能否选对

## 对手

自定义工具必须由开发者自己写路由或搭图，模型才能调用它们。

## 反证

- 如果模型常忽略描述选错工具或填错参数，改成：自定义工具还需显式路由或调用示例约束。

## 依据

工具定义：

- `DynamicTool` **FOO**：描述为 "call this to get the value of foo. input should be an empty string."，`func` 直接返回 `"baz"`。
- `DynamicStructuredTool` **random-number-generator**：描述为 "generates a random number between two input numbers"，用 zod schema 定义 `low`、`high` 两个数字参数，各带一句说明（下界、上界），返回 `Math.random() * (high - low) + low` 的字符串。

组装方式：从 Hub 拉取提示 `hwchase17/openai-functions-agent`，用 `createOpenAIFunctionsAgent({ llm, tools, prompt })` 创建 agent，交给 `AgentExecutor({ agent, tools, verbose: true })` 执行。代码里没有节点、边或路由函数。

两次运行：

- "What is the value of foo?" 的输出是 `The value of foo is "baz".`。追踪截图显示 AgentExecutor 共 2.31s、265 token，依次为 OpenAIFunctions（gpt-3.5，1.46s）→ FOO（0.00s）→ OpenAIFunctions（0.85s）。
- "Generate a random number between 1 and 10." 的输出是 "...The number is 4.31."。追踪截图显示 AgentExecutor 共 2.26s、299 token，依次为 OpenAIFunctions（1.23s）→ random-number-generator（0.00s）→ OpenAIFunctions（1.02s）；ChatOpenAI 这一步能看到 FOO 与 random-number-generator 两个工具，AI 输出调用 random-number-generator，参数 low: 1、high: 10。

两次都是模型先选工具、执行器调用工具、模型再据工具结果作答，这个往返和 [[来源丁-工具节点接END拿不到最终回答]] 里图上“模型—工具”循环做的是同一件事，只是由执行器内部完成。第二次运行里模型从自然语言 "between 1 and 10" 填出了结构化参数 low: 1、high: 10。

追踪数据来自两张截图，原文只记录了输入和最终输出。证据是两个问题各运行一次，两个工具名称都与问题字面直接对应，没有测试描述含糊或工具相近时的选择。

## 另见

- [[来源丁-条件边按模型是否调工具分流]]：图上由路由函数显式决定分支，执行器把这一步交给模型和框架
