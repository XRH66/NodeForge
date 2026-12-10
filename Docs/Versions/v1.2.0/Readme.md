# NodeForge文档

将JSON构图描述转换为可编辑的UE材质和Actor蓝图。支持Windows x64、官方UE5.3.2；具体节点和配置以当前目录为准。

## 先选一种使用方式

- **[普通插件](User/PluginInstallation.md)**：在 UE 面板里载入 JSON、检查并生成。v1.2.0 普通插件包可直接安装，无需 Python 或 MCP 环境。
- **[AI 使用](User/AiInstallation.md)**：让 AI 发现节点、读取资源并提交任务。v1.2.0 AI 接入包自带固定 Python 环境和安装工具。

[安装方式对照](User/Installation.md)说明两者区别。安装完成后，从[第一次使用](User/GettingStarted.md)开始。

## 使用时查什么

- [用户手册](User/Readme.md)：安装、界面、手动操作与问题处理。
- [AI调用手册](Ai/Readme.md)：合法输入、正式调用与结果恢复。
- [完整JSON例子](Reference/Examples.md)：材质、蓝图及需要真实父依赖的实例配方。
- [功能与限制](Reference/FeatureMap.md)：支持的资产、操作与范围。

## 版本和开发

当前插件1.2.0、桥0.4.4；本资料版次NodeForge-1.2.0。71材质类、327蓝图签名/8类，22个MCP工具。节点目录仍experimental，具体已验范围见[发行说明](Version/ReleaseNotes.md)。

本版新增默认 `/Game/NodeForge` 分类目录、可读请求编号、自有资产受控更新、面板智能补齐、复制给 AI 和同会话受控来源登记。版本身份、迁移及回退见[版本资料](Version/Readme.md)；维护源码和扩展见[原理与开发](Developer/Readme.md)。

## 查节点和调用细节

[材质节点索引](Reference/MaterialNodeIndex.md) · [蓝图节点索引](Reference/BlueprintNodeIndex.md)

AI先调用nodeforge_docs_index确认客户端实际载入的版次，再按pageId读取AiQuickStart、AiPreparation及任务所需页面。网页更新不会自行更新客户端连接；不要仅凭本页版号判断已载入同版MCP资料。
