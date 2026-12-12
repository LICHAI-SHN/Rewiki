---
title: "来源丁-工具节点接END拿不到最终回答"
type: assertion
sources:
  - "[[来源丁.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链一／核心"
attribution:
  - "论断：支持①，结果不送回模型，用户只拿到工具的原始返回；依据里的 1+1 和巴黎天气是对照表的两行"
last_updated: 2026-12-10
---

# 来源丁-工具节点接END拿不到最终回答

## 问题

图里模型调了工具，为什么最后拿到的只是工具的原始返回值？

## 论断

工具节点直接连到 END 时，一次运行只得到工具返回值，没有模型据此写出的回答；把工具节点用固定边连回模型节点、让消息累积，构成“模型—工具”循环，模型才会读到工具结果并生成最终回答，直到它不再请求工具为止。

## 条件

- 前提：状态以拼接方式累积消息，模型能看到工具结果
- 不代表：只有搭图才能做这种往返，执行器也能做
- 没讲：循环不终止时的步数上限和工具出错处理

## 对手

模型调用工具后，结果会自然被整合成回答，图的连线只影响执行顺序、不影响最终输出的内容。

## 反证

- 如果工具节点接 END 时框架也自动补一轮模型回答，改成：循环只在需要多轮工具调用时才必要。

## 依据

工具节点接 `END` 的情形：条件支线示例里 `calculator` 节点连到 `END`。输入 "What is 1 + 1?" 时消息序列是 HumanMessage → AIMessageChunk（内容为空，只含对 `calculator` 的调用）→ ToolMessage（内容 "2"），运行到此结束，输出里没有模型基于 "2" 的再次回答。用户拿到的答案只是工具的原始返回值。

连回模型的情形：cycle graph 示例用 `StateGraph`，`messages` 通道的合并方式是 `(x, y) => x.concat(y)`，默认空数组，每个节点返回的新消息都拼到已有消息后面。节点 `agent`（`callModel`：system 提示 "You are a helpful assistant." 加 `MessagesPlaceholder("messages")`，管道接绑定了工具的模型）和 `action`（`callTool`：取出最后一条消息的函数调用，交给 `ToolExecutor` 执行，结果包成 `FunctionMessage`）。连线为入口 `agent`；`agent` 条件边 `continue → action`、`end → END`；`action` 用固定边 `addEdge("action", "agent")` 回到 `agent`。`shouldContinue` 在最后一条消息没有 `function_call` 时返回 `"end"`，这是循环唯一的出口。

输入 "what is the weather in paris" 的输出是四条消息：

1. HumanMessage。
2. AIMessageChunk：内容为空，调用 `tavily_search_results_json`，参数 `{"input":"current weather in Paris"}`（token 86/21/107）。
3. FunctionMessage：Tavily 返回 weatherapi.com 的 JSON，`temp_c` 15.0、"Light rain"、风速 16.9 kph WNW、气压 1010.0 mb、湿度 72、云量 75、能见度 10.0 km、UV 3.0。
4. AIMessageChunk：模型把这份 JSON 整理成巴黎天气清单（15.0°C / 59.0°F、小雨、风、气压、湿度、云量、能见度、UV），附 weatherapi.com 链接（token 537/104/641）。

第四条消息的 prompt token 从第一轮的 86 涨到 537，说明工具返回的整段 JSON 经由累积的消息回到了模型输入。模型这一轮没有再发出函数调用，`shouldContinue` 返回 `"end"`，循环结束。

两张图的差别只在工具节点的出边：接 `END` 时停在工具结果，接回 `agent` 时多出一轮模型回答。证据是这两个示例各运行一次，没有涉及多轮工具调用、循环不收敛或工具报错的情形。

## 另见

- [[来源丁-条件边按模型是否调工具分流]]：分流决定是否进入工具节点，这一条处理进入之后怎么回到模型
- [[来源丁-路由须读与绑定方式对应的字段]]：循环示例的 `shouldContinue` 读的是 `function_call`
- [[来源丁-AgentExecutor按工具描述自选工具]]：不搭图时由执行器完成同样的“模型—工具—模型”往返
