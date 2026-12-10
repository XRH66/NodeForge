# 安装：先选你的使用方式

只在UE里载入JSON、检查输入和生成资产，选择普通插件。需要让AI查询节点、读取资源或提交任务，再配置AI接入。

| 我想怎样用 | 从哪里开始 | 当前试用方式 |
| --- | --- | --- |
| 在 UE 面板里手动操作 | [普通插件安装](PluginInstallation.md) | v1.2.0 普通插件 ZIP：复制文件夹、启用插件；不用安装 Python |
| 让 AI 操作插件 | [AI 接入安装](AiInstallation.md) | v1.2.0 AI 包：自带固定运行环境，补装 MCP 与客户端连接 |

## 两种交付的进度

普通插件包支持引擎级或工程级 `Plugins/NodeForge` 安装，实际加载身份以模块和 Manifest 为准。

AI 包已包含固定 Python 3.12.4 和 MCP SDK，不再需要系统 Python 或虚拟环境。普通插件包不包含 MCP 运行环境。

v1.2.0 的产品与安装验证范围见[发行说明](../Version/ReleaseNotes.md)。本版真实界面点击测试仍有三类模式未完成，页面不把它们写成全部通过。

## 安装后做什么

1. 按[开始使用](GettingStarted.md)完成第一次输入检查。
2. 准备 JSON 时参考[完整示例](../Reference/Examples.md)；默认使用 `/Game/NodeForge`，需要更新 NodeForge 自有目标时保留原路径并使用新的 `requestId`。
3. 使用AI的任务步骤见[AI使用说明](AiWorkflows.md)。
