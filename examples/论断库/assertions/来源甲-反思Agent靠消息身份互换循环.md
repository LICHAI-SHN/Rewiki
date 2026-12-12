---
title: "来源甲-反思Agent靠消息身份互换循环"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链一／核心"
attribution:
  - "论断：支持⑦，一个写一个批，要把对话里的身份换过来；条件写明停的次数只是示例"
last_updated: 2026-11-09
---

# 来源甲-反思Agent靠消息身份互换循环

## 论断

Reflection Agent让generator（学生）和critic（老师）循环：用户问题先生成初稿，批评者给出针对性修改意见（有时调用外部工具得到observations），再修订；实现上最关键的是消息身份转换：共享messages里，调用Reflector前把第一条用户问题保留、其余AI消息转成human、human转成AI，Reflector的AI输出再封装成HumanMessage追加回全局，下次传给Generator；全局列表仍是原始顺序，转换只是临时的；Graph的条件边判断消息列表长度，大于6（大约三轮）结束，否则进入reflect再回generate；讲者认为真正难处理的就是这一步身份互换。

## 对手

“批评者与生成者共用同一视角的消息列表即可”的实现。

## 依据

初次送给Reflector时有两条human消息：任务和第一版作文；State是全局共享的working memory，节点输入都是state，输出追加内容；generator提示词要求五段essay并在有修改意见时返回修订版，模型为GPT-4o-2024-08-06。

## 条件

- 讲者说Reflection Agent是姚顺雨团队2023年3月提出，GPT-4当时尚未发布，未外部核验；“超过6条消息即结束”是示例的终止条件，不是普适设置。
- 长文输出耗时，所以用stream而不是invoke。

## 反证

- 如果不做身份转换而直接共享消息，批评者也能稳定给出针对性意见，这条要改成“身份转换非必需”。

## 来源说明

讲者依据LangGraph官方示例的讲解。
