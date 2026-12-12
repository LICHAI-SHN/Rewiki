---
title: "来源乙-Skill目录兼定优先级与可见性"
type: assertion
sources:
  - "[[来源乙.md]]"
belongs_to:
  - "[[搭流程]]"
chain_role:
  - "链三／扩展"
attribution:
  - "论断：支持④，放在哪个目录决定谁看得见、同名时听谁的；条件限定在这个产品"
last_updated: 2026-11-09
---

# 来源乙-Skill目录兼定优先级与可见性

## 论断

Clawdbot的Skill从三个位置加载：安装附带、local、workspace，冲突时workspace优先级最高、安装附带最低、local居中；同时目录也决定可见范围：每个Agent的workspace skills只对该Agent有效，local skills对同一台机器上的所有Agent可见。因此选择放置目录既影响冲突时谁生效，也影响谁能使用。

## 对手

“Skill放在哪个目录都一样”的理解。

## 依据

一个完整的Skill通常有说明名称、用途和流程的Markdown，也可有可执行脚本和参考文档。自定义的Skill一般放工作区；多Agent场景下每个Agent有自己的工作空间和skills目录。添加后，聊天时新增的Skill会被自动加入模型上下文，有任务需要时模型读取说明并调用相应工具。

## 条件

- 来源没有给出所有加载和覆盖冲突的测试。
- 这是该产品当时的契约，不对应其他系统的Skill机制。

## 反证

- 如果测试发现同名Skill在local与workspace冲突时并非workspace胜出，或workspace skills对其他Agent可见，这条要改成对应的实际规则。

## 来源说明

讲者对产品目录规则的说明，未做冲突测试。
