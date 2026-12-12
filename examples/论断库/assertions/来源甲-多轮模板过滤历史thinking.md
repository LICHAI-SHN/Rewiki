---
title: "来源甲-多轮模板过滤历史thinking"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[管记忆]]"
chain_role:
  - "链B／扩展"
attribution:
  - "「论断」讲R1蒸馏模板去掉上一轮thinking，是②表里最早的一种划线；「对手」排除“历史推理一直都在”"
last_updated: 2026-11-09
---

# 来源甲-多轮模板过滤历史thinking

## 论断

Chat template不只标记身份（user、assistant、tool、system），还决定reasoning模型如何处理历史和启动思考：R1蒸馏模型的模板解析消息历史时，assistant部分普通回复会过滤thinking，第一轮有reasoning、第二轮对话时第一轮的thinking被过滤，这与API中reasoning不进入后续context window一致；千问2.5模板传入工具时先处理工具，system消息取用户内容，否则使用默认提示（自称由阿里云创建的有用助手），没有显式think；QwQ 32B preview有用户system就用用户内容，否则使用默认提示（有用无害的助手、阿里开发的Qwen、应逐步思考），同样没有显式think前缀；Base model如Llama 3.1 8B的chat template为空，千问1.5B base却带chat template但官方不建议用于对话。

## 对手

“历史轮次的思维过程会一直留在上下文里”的假设。

## 依据

讲者格式化后解读R1蒸馏模型的Jinja模板（减号语法会删除空格和换行，模板换行做得不好、非常繁琐）。

## 条件

- 为2025年前后所见tokenizer配置，不是当前版本；讲者在Ollama看到的1.5B模板也没有追加think；QwQ里某句话没有出现，讲者不确定原因；未外部核验。
- 与[[来源甲-思维链保留取决于工具反馈的角色]]、[[来源甲-当前任务内保留推理而历史turn可省略]]相关，后两条是更晚的版本。

## 反证

- 如果该版本的R1模板在多轮中保留了历史thinking，这条要改成对应的模板行为。

## 来源说明

讲者的讲解，没有外部核验。
