# 实际源码地图

公开副本中的请求、目标、进程、会话及来源报告身份为虚构示例；历史产品结论保持，原始证明由维护者内部保留。实际调用须使用本次分配和返回的完整原 text/sourceRef，示例身份与零摘要不能作为来源证明。

交付包的原生受测源码在PluginStage/NodeForge/Source，正式工具在Scripts。先核InstallationManifest、ReleaseManifest和同版资料Manifest的产品字节/目录/工具身份，再沿[Architecture](Architecture.md)读相关模块。下面原生路径已映射交付包；维护库源码相应位于Plugins/NodeForge/Source。标注“维护库专用”的测试台账、原报告、文稿维护源和渲染工具不随安装包交付，不能作为安装运行依赖。继续完整产品开发须取得准确维护库及新授权，不靠旧聊天或公开历史示例恢复执行权。

| 职责/输入输出 | 文件与关键入口 | 调用关系/契约 |
| --- | --- | --- |
| 原生操作、目录与图入口 | PluginStage/NodeForge/Source/NodeForgeEditor/Private/NodeForgeControlOperations.cpp; PluginStage/NodeForge/Source/NodeForgeEditor/Private/NodeForgePrototype.cpp; PluginStage/NodeForge/Source/NodeForgeEditor/Private/NodeForgeMaterialGraph.cpp; PluginStage/NodeForge/Source/NodeForgeEditor/Private/NodeForgeBlueprintGraph.cpp；NodeForgeControlOperations::Definitions/Describe; NodeForgePrototype::Execute; native catalogs | Catalog/Operations/规则与正式 commandlet/Editor 共享入口 |
| 正式 CLI 与 MCP 桥 | Scripts/NodeForgeControl.py; Scripts/NodeForgeMcp.py; Scripts/NodeForgeMcpBridge.py; Tools/NodeForgeMcp/ToolMetadata.json；CLI; NodeForgeMcpBridge.serve; ToolContract projection | 用户与 AI 调用公共入口，不改变原生目录或工具数 |
| 手册生成与渲染 | Scripts/BuildNodeForgeUsageDocs.py; Scripts/RenderNodeForgeDocs.mjs; Docs/PluginControl/内部作者源/Pages.json（维护库专用，不随安装包交付）; Docs/PluginControl/内部作者源/NodeDocumentation.json（维护库专用，不随安装包交付）; Docs/PluginControl/内部作者源/Controls.json（维护库专用，不随安装包交付）；publish_release; graph_request_schema; renderer | 由输入 Manifest/页面/目录生成版本化文档 |
| 有界查询/精确纹理检查/引用资格 | PluginStage/NodeForge/Source/NodeForgeEditor/Private/NodeForgeResourceSource.h、.cpp；QueryArgumentsSchema/EffectiveQueryArguments/Query/InspectTexture/QualifyTexture/FCapture | 原安装读取根与AssetRegistry元数据查询不加载对象；精确检查建立当前saved/clean证明；普通Texture引用沿MaterialGraph同一生产资格，列表不升级来源 |


本表不是新API承诺。原理见[Architecture](Architecture.md)；三类扩展及发布见DeveloperNodeExtension/OperationExtension/VersionRelease；现行进度见根五文件，原报告提供限定历史证据。
