# Taskuary

[![CI](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml/badge.svg)](https://github.com/ldbumble/taskuary/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/taskuary.svg?cacheSeconds=300&release=0.5.1.68&asof=0.5.1.68-live)](https://pypi.org/project/taskuary/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab.svg)](https://www.python.org/)
[![AGPL-3.0-only](https://img.shields.io/badge/license-AGPL--3.0--only-blue.svg)](https://github.com/ldbumble/taskuary/blob/master/LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/ldbumble/taskuary?style=social)](https://github.com/ldbumble/taskuary)

**消息散落在六个应用里。哪些事真的需要你亲自处理？**

Taskuary 把邮件、聊天和工单整理成一份工作清单。相关消息归入同一任务，普通通知放进 FYI。你认识的人发来的工作，AI 智能体可以先做起来，这项功能可以关闭。

[![供应商通知黄油涨价 9%。Taskuary 算出整个冬季将多花 540 美元，并起草一封请求锁定价格的邮件，由你决定是否发送。](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/taskuary-in-motion.webp)](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/Taskuary.mp4)

**[引导体验](https://taskuary.com/demo/?demo=guided)** · [▶ 观看有声视频 · 18 秒](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/Taskuary.mp4) · [下载 Windows 安装包](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe) · [在本机运行](#在本机运行) · [英文文档](https://taskuary.com/docs/) · [English](https://github.com/ldbumble/taskuary/blob/master/README.md)

[打开案例演示](https://taskuary.com/demo/)，查看使用公开资料的研究任务、图表和工程交接。演示使用预设的智能体会话，无需关联账号或提供 AI 密钥。[打开示例收件箱](https://taskuary.com/demo/?sample=operations)可体验模拟发送。

[⭐ 如果 Taskuary 能帮你理清每天的工作，欢迎在 GitHub 上给项目加星。](https://github.com/ldbumble/taskuary)

## 哪些事交给智能体？

对于你认识的人发来的工作，智能体默认可以自动启动。你可以分别关闭普通任务和编程任务的自动启动。Taskuary 会结合对话上下文、相关任务和你设定的规则判断每条消息的去向。在 **Came from** 里可以查看原因。

| 收到的消息 | Taskuary 如何处理 |
| --- | --- |
| 对方补充了要求或改了截止时间 | 可以归入原任务，保留文件、决定和待办清单。 |
| 智能体可以处理的工作 | 符合条件的任务可以自动启动。你也可以点 **Send to agent** 手动交办。 |
| 需要人来处理 | 留在清单上。如果同事已经接手，点 **Watch it** 跟踪进度。 |
| 简报、致谢或普通通知 | 可以归入 **FYI**，无需新建任务。 |
| 发件人陌生，或内容疑似诱导 AI 执行指令 | 暂停自动启动，等你查看。 |

<details>
<summary>六条消息，三次审批</summary>

在这个例子中，三项任务都自动启动。智能体整理文件、核对差额并起草回复。发送前，你可以逐项审核、修改或取消。

<picture>
  <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage-mobile.png">
  <img src="https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/triage.png" alt="三封邮件合并为一项审计任务。智能体备齐审计文件、查明 4,180 的差额并起草给 Sam 的 WhatsApp 回复。由你决定是否发送。Teams 上的致谢归入 FYI。">
</picture>

</details>

## 打开任务时，你能看到什么？

在[示例收件箱](https://taskuary.com/demo/?sample=operations)中打开 **Reconcile the August GL export**。智能体对比了银行流水和总账导出文件，找到了四笔内部转账，恰好解释了 4,180 的差额。你可以核对结果，再决定怎么回复。

收到 GitHub 问题后，默认由你决定是否启动智能体。你也可以按仓库设置，允许受信任的贡献者触发自动启动。在这个例子里，编程智能体复现了导入故障，修复了代码，跑完了测试，最后问你是否创建拉取请求。

![智能体修复导入错误，通过九项测试，询问是否创建拉取请求。](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-code.png)

同事请你发布一则动态时，你可以一起核对账号、可见范围、文案和图表。其他任务仍然显示在左侧列表中。

![选中一封邮件后，右侧显示 LinkedIn 草稿、可见范围、图表和发布选项。](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/readme/work-post.png)

## 对方明天才回复呢？

智能体可以等待指定人员回复，也可以约好时间回来查看。比如供应商确认已经发货，却没给运单号，智能体可以在原任务里接着跟进，保留之前的要求和指示。

点 **Mark done** 可以关闭任务。之后如果收到新请求，原任务可以重新打开。发送回复和关闭任务是两个独立的操作。

[演示导览](https://taskuary.com/docs/tour) · [消息分流](https://taskuary.com/docs/how-it-works) · [任务与智能体](https://taskuary.com/docs/tasks-and-agents)

<details>
<summary>在 Game 视图里清空你的清单</summary>

打开 **Game**，所有等你处理的事情会在你的办公桌前排成一队，一次一件，都是真实的任务。发送回复、交给智能体，或者标记完成，下一位就会走上前来。每五件为一轮。

[![Taskuary 的 Game 视图：人们在办公桌前排队，回复已发送，任务已完成，一轮结束。](https://raw.githubusercontent.com/ldbumble/taskuary/master/docs/hero.webp?v=line)](https://taskuary.com/demo/)

</details>

## 在本机运行

Taskuary 是在本机运行的开源应用，界面为英文。内置演示使用虚构数据和预先准备的智能体会话，无需账号或 AI 密钥。

使用 [Windows 安装包](https://github.com/ldbumble/taskuary/releases/latest/download/TaskuarySetup.exe)，或者通过 Python 3.10+ 安装。

```bash
pip install taskuary
taskuary --demo
```

运行 `taskuary` 连接自己的收件箱。使用应用专用密码连接 Gmail 最快。Outlook 和 Teams 需要先完成一次 Microsoft 应用注册。可以使用 **Claude Code、Codex、Gemini**、其他 API 服务或本地模型。Windows、macOS 和 Linux 都支持运行智能体；Linux 需先用包管理器安装 `bubblewrap` 和 `slirp4netns`。AI 服务商可能收费。

连接工作账号前，请了解[哪些数据会发给 AI 服务商](https://github.com/ldbumble/taskuary/blob/master/docs/PRIVACY.md)以及[审批和授权机制](https://taskuary.com/docs/security)。回复在你点 **Send** 之前都是草稿。其他步骤可以免去确认：你可以保存授权、把任务设为无需确认，或让报表和例行工作自动发给你指定的收件人。无需确认可自动批准符合条件的任务操作。对已连接仓库的直接操作和定时发送各自遵循相应的权限设置。在你连接的 GitHub 或 GitLab 仓库中，编程智能体可以直接推送、评论、创建和合并拉取请求；如需逐项审批，请在 **Settings → Agent permissions** 中把该连接设为 **read**。你还可以在设置中限制每天的 AI 调用次数，默认不限。已保存的授权可以在 **Settings → Agent permissions** 中撤销。

## 参与开发

[开发指南](https://github.com/ldbumble/taskuary/blob/master/CONTRIBUTING.md) · [适合新手的任务](https://github.com/ldbumble/taskuary/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [发行记录](https://github.com/ldbumble/taskuary/releases) · [行为准则](https://github.com/ldbumble/taskuary/blob/master/CODE_OF_CONDUCT.md) · [报告安全问题](https://github.com/ldbumble/taskuary/blob/master/SECURITY.md)

当前为早期版本 **v0.5.1.68**，1.0 前可能有不兼容的变更。

<details>
<summary>PyPI 每日安装量</summary>

![PyPI 每日安装量，不含镜像流量。](https://raw.githubusercontent.com/ldbumble/taskuary/stats/downloads.svg)

</details>

## 许可证

Taskuary 采用 [GNU Affero 通用公共许可证第 3 版（仅限第 3 版）](https://github.com/ldbumble/taskuary/blob/master/LICENSE)。此前按 MIT 许可证发布的代码保留其[原有许可条款](https://github.com/ldbumble/taskuary/blob/master/LICENSE-MIT)。请参阅[版权声明](https://github.com/ldbumble/taskuary/blob/master/NOTICE)和[各版本的源代码](https://github.com/ldbumble/taskuary/releases)。
