---
title: "来源甲-当前任务内保留推理而历史turn可省略"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[管记忆]]"
chain_role:
  - "链B／核心"
attribution:
  - "「论断」讲以最后一条不含工具调用的回答划界，支持②一件活没办完推理就留着"
last_updated: 2026-11-09
---

# 来源甲-当前任务内保留推理而历史turn可省略

## 论断

用户query到assistant最终完成答复算一个turn，中间的推理、工具调用、工具结果循环可含多个step，一步工具执行不是新的用户回合；K2 Thinking的模板以最后一条不含tool calls的assistant消息作为完成分界，此前视作已结束history（其reasoning可省略，K2 instruct模板则不保留所给reasoning字段），之后作为待继续suffix（其中assistant reasoning渲染进think区域供后续工具步骤使用）；所以“同一turn内连续”不等于“所有历史turn都永久保留”。

## 对手

“要保留全部历史CoT”和“按终端显示的assistant气泡数来数turn”的做法。

## 依据

来源构造相同消息历史对比两种模板；工具调用属于assistant消息，返回来自外部执行者。

## 条件

- 该分界锚点是所见K2 Thinking实现的，与其他模型“最后user索引”等实现不能机械混用。
- 与[[来源甲-chat模板只在content为空时解析工具]]同属模板解析细节，各自独立。

## 反证

- 如果该模板在含tool calls的消息之后也把前文reasoning全部丢弃，这条要改成对应的实际规则。

## 来源说明

讲者对模板的对比阅读。
