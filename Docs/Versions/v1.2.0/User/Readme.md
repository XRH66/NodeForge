# 用户手册

NodeForge把JSON构图描述变成可继续编辑的UE材质和蓝图。先选择你要怎样使用，再看对应安装步骤。

## 开始使用

- **[普通插件安装](PluginInstallation.md)**：在 UE 面板手动载入 JSON、检查输入并生成资产，无需 MCP 依赖。
- **[AI 接入安装](AiInstallation.md)**：在普通插件基础上补装固定 AI 运行环境并配置客户端连接。
- **[安装方式对照](Installation.md)**：不确定该选哪种时，从这里开始。

安装后按[开始使用](GettingStarted.md)做第一次输入检查。先了解功能可看[插件介绍](Overview.md)。

## 按任务查阅

- [手动操作](ManualWorkflows.md)：载入输入、读取资源、导出图和生成新副本。
- [使用AI](AiWorkflows.md)：填写客户端、给AI下达任务和查看结果。
- [界面与按钮](InterfaceGuide.md)：按钮用途、可用条件和操作效果。
- [问题处理](Troubleshooting.md)：输入失败、名称冲突、按钮禁用和结果状态。

## 适用版本

本手册对应 NodeForge-1.2.0，插件核心为 1.2.0。默认生成根为 `/Game/NodeForge`；NodeForge 自有且有归属回执的资产可受控更新，没有回执的工程原有资产仍受保护。

详细JSON和调用参数见[AI调用手册](../Ai/Readme.md)；支持范围、发行记录和回退见[本版说明](../Version/Readme.md)。
