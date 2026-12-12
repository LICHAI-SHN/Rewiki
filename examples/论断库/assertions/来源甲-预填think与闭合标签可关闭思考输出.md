---
title: "来源甲-预填think与闭合标签可关闭思考输出"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链一／扩展"
attribution:
  - "论断：支持⑥最后一行，模板结尾决定输出里有没有思考；只借接口这一点"
last_updated: 2026-11-09
---

# 来源甲-预填think与闭合标签可关闭思考输出

## 论断

R1 1.5B的chat template在add generation prompt为true时会自动在后面加think开始标记，不加时只到assistant之前，DeepSeek团队设计上默认以think开始（Ollama的chat template也没有放think）；自定义chat template时若末尾不加think，模型输出里会包含think开始和思考内容，若在前缀中直接放think和闭合think，即已经“think完了”，response里就没有think内容、只有answer；在Ollama上也可以定义非推理模型：把chat template拷贝过去，核心处加上think和“我会直接输出答案”之类的内容，运行“9.11和9.9哪个更大”没有think，而原模型有think。

## 对手

“推理模型的思考输出无法通过模板关闭”的理解。

## 依据

讲者的演示，参考了他人对千问的处理。

## 条件

- 加入的具体内容是“我会直接输出答案”之类（具体措辞存疑）；演示中普通R1的显示也没输出think，讲者说无所谓；模型内部仍否思考不由此证明，只是输出里不再显示。

## 反证

- 如果预填think与闭合标签后模型仍输出思考内容，这条要改成“关闭效果依赖模型”。

## 来源说明

讲者的演示。
