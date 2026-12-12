---
title: "来源甲-追踪模型调用才能看清Agent真实流程"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[验收]]"
chain_role:
  - "链C／核心"
attribution:
  - "「论断」翻开记录才看到每篇短文有两次重要生成，支持链三⑤；缓存使次数变少不等于步骤没有，限定记录怎么读"
last_updated: 2026-11-09
---

# 来源甲-追踪模型调用才能看清Agent真实流程

## 论断

理解Agent项目不能只读概念图：学习路径是先理解基本概念与workflow，再读每个由LLM承担的子环节的prompt，最后用Langfuse核对实际输入输出；追踪显示每个短文有两次重要生成——用实体关系抽取的system/user prompts及示例提取结构，再保留上一轮结果并追加继续抽取的提示，识别遗漏或格式不正确的条目，作self-correction——之后还有对实体、关系、chunks的embedding调用，查询阶段另有关键词提取、检索和最终RAG response，因此不能把流程简化为一次LLM调用；LLM response cache默认启用，重复执行时调用变少不等于逻辑不存在。

## 对手

“只看外层接口名或日志有一条记录就算理解了”的做法。

## 依据

所示版本原生集成Langfuse：检测到public key、secret key和host环境变量后替换为Langfuse包装的OpenAI client；演示本地部署（典型host为localhost:3000），Docker Compose启动，Python示例用langfuse.openai.OpenAI和observe装饰器。讲者认为Agent设计开发与模型训练同样重要，从实用角度甚至更重要。

## 条件

- 演示两个短文，没有展现长文多块切分，调用次数不能直接推广；“Agent设计比训练更重要”是讲者的看法。

## 反证

- 如果其他项目中prompt与trace之间没有可观察差距，这条要改成“概念图已足够”。

## 来源说明

讲者对LightRAG展示版本的追踪演示。
