---
title: "来源甲-容器kernel与client分管三种职责"
type: assertion
sources:
  - "[[来源甲.md]]"
belongs_to:
  - "[[接工具]]"
chain_role:
  - "链二／扩展"
attribution:
  - "论断：支持⑦，容器、运行的程序、联络程序各管一样，光有容器留不住变量"
last_updated: 2026-11-09
---

# 来源甲-容器kernel与client分管三种职责

## 论断

`agent.py`负责Agent loop，向模型提供execute-code与finish等工具并接收调用、执行、回传结果（讲者认为finish也可由“不再需要工具”的完成判断替代）；`kernel.py`负责容器及kernel生命周期、通信和执行接口；Docker image是构建模板、container是运行实例，Jupyter kernel是持续执行Python、持有变量的后端进程，宿主侧`jupyter_client`发送代码、接收输出而不代替kernel执行；容器提供隔离还不够——如果容器内每次仍运行全新Python脚本，变量也不会跨调用保留，长期状态需要明确谁拥有、何时启动、何时清理；启动流程：确认镜像（不存在则构建）→启动container并运行kernel launcher→通过连接配置JSON和端口建立client连接→等待ready→执行代码，冒烟测试用KernelManager启动内核、创建client、等待就绪并打印标记，finally停止channels并关闭kernel；实例化成功、通信就绪和代码执行成功是不同检查点；讲者借此区分IPython单体交互与Jupyter console客户端（后者可连接已有kernel，输入显示与实际执行分开，来源称使用ZeroMQ通信）。

## 对手

“有了容器就有状态”的假设。

## 依据

原项目的Dockerfile在讲者的电脑上不能直接运行，讲者另写了一个轻量版本；完整示例展示容器启动、代码返回预期结果、最后停止并移除容器。

## 条件

- API key、base URL和模型由外部环境配置，来源没有给出足以安全复现全部网络绑定的细节。
- 与[[来源甲-镜像容器挂载与源码安装分管不同状态]]相关。

## 反证

- 如果不经kernel而仅靠容器也能保持跨调用变量，这条要改成相应的机制。

## 来源说明

讲者的解读。

## 关联断言

- `前提` — [[来源甲-持久kernel使增量代码保留变量]]，因为：变量归 kernel 管，所以有了容器还不够，要另外管好 kernel 的启动和清理
  ﹂来源：2026-12-12 overview 接工具 链二
