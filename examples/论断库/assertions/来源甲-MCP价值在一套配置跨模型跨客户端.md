---
title: "来源甲-MCP价值在一套配置跨模型跨客户端"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链一／扩展"
attribution:
  - "论断：支持⑥，统一格式省掉逐个重接；条件写明是个人经验和预测"
last_updated: 2026-11-09
---

# 来源甲-MCP价值在一套配置跨模型跨客户端

## 论断

讲者认为MCP的价值是一套server配置可跨模型（DeepSeek、千问、OpenAI、Anthropic等）、跨client复用：Cursor的MCP JSON配置可原样放到Gemini CLI中；模型自主性依赖base model的推理能力，自动化依赖外部SDK、API或浏览器MCP；MCP定义client与外部工具如何调用及消息格式，主要协议有stdio（本地进程间通信）和HTTP（远程网络），启动方式有uvx／uv run、npx、Docker。

## 对手

“每换一个模型或客户端就要重做一套工具接入”的做法。

## 依据

讲者体验：用Gemini CLI在命令行里完成一个网站的开发与部署；又配置浏览器MCP server，在已登录账号前提下让模型自己打开浏览器，取一个现成模板、改好配置并提交，几分钟内上线。

## 条件

- 为个人体验与判断（“生态会越来越丰富”是预测）；讲者自称对HTTP协议了解有限。
- 与[[来源乙-MCP服务传输方式须与客户端匹配]]相关，那条强调传输方式须匹配。

## 反证

- 如果同一份配置在不同client中常常无法直接复用，这条要改成“复用需逐个适配”。

## 来源说明

讲者的使用经验。
