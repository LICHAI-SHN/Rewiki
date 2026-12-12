---
title: "来源甲-加required字段可迫使模型结构化输出"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链一／扩展"
attribution:
  - "论断：支持⑤，设成必填就会写出来；条件写明没有比较填写率，也管不住内容"
last_updated: 2026-11-09
---

# 来源甲-加required字段可迫使模型结构化输出

## 论断

Sequential Thinking默认required只有4个字段；讲者克隆代码后修改index.ts，把branch id、branch from thought、is revision、revises thought也加入required，用Docker本地部署（在servers仓库根目录构建镜像，按README把docker run配置为stdio MCP server），list tools确认required多了四个字段，运行后模型的thought含branch和是否修订（false）等字段，达到预期；把想要的信息放进required就能强制模型显式结构化输出这些信息。

## 对手

“字段设成可选模型也会自觉填写分支和修订”的假设。

## 依据

讲者的改造演示，工具调用由人手动允许。

## 条件

- 只演示一个旅行规划任务，未比较required与可选字段下的实际填写率。
- 讲者建议多搜集适配自己工作的MCP server，属于个人建议。

## 反证

- 如果required字段加入后模型仍常填占位值，这条要改成“required只保证存在不保证内容有效”。

## 来源说明

讲者的改造演示。
