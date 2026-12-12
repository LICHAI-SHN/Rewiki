---
title: "来源甲-同名ReAct接口历史表示不同"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[管记忆]]"
chain_role:
  - "链A／扩展"
attribution:
  - "「论断」比较一段文字和消息列表两种摆法，支持①“都带着历史，差别在怎么摆”；「对手」排除“前者没有记忆”"
last_updated: 2026-11-09
---

# 来源甲-同名ReAct接口历史表示不同

## 论断

示例中`langchain.agents.create_react_agent`与`langgraph.prebuilt.create_react_agent`同名但实现不同：LangChain版本把解析后的Thought／Action／Observation不断写回scratchpad并每次重新渲染模板，历史被组织在下一次模型请求的文本正文中；LangGraph版本维护HumanMessage、带`tool_calls`的AIMessage、各ToolMessage直至最终AIMessage的结构化消息列表，并由agent节点上的条件边决定继续去tools还是结束；总结不是“LangChain没有记忆、LangGraph才有记忆”，而是历史的表示与控制方式不同；两种实现里实际工具调用都由编排层完成，模型只产生动作名称与参数；这些属于所展示的版本，不能推广成框架永久性质。

## 对手

“同名接口就是同一实现”和“前者没有记忆”的理解。

## 依据

LangSmith trace：LangChain例子首次模板已有工具描述和用户问题但scratchpad为空，模型输出Thought、Action及Action Input，编排层执行搜索，下一轮把已有思考、动作和Observation拼入Human消息正文；LangGraph trace表现为多轮角色消息；示例问某赛事当前冠军的家乡是什么，使用gpt-4.1-nano，演示输出不作为体育事实。

## 条件

- 配置LangSmith需项目级API凭证并开启`LANGCHAIN_TRACING_V2=true`与项目名；接口行为限于示例所用的版本。
- 与[[来源甲-追踪模型调用才能看清Agent真实流程]]相关，那条是LightRAG的追踪案例。

## 反证

- 如果新版本中两个入口使用同一种历史表示，这条要改成对应版本的实现。

## 来源说明

讲者的讲解，没有外部核验。
