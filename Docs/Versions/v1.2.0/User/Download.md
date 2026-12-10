# 下载 NodeForge

**v1.2.0 · 官方 UE 5.3.2 · Windows 64 位。** 普通插件独立使用；AI 接入包是可选补充，没有第二份核心 DLL。

| 使用方式 | 下载 | 下一步 |
| --- | --- | --- |
| UE 面板操作 | [NodeForge-1.2.0-UE5.3.2-Windows.zip](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/NodeForge-1.2.0-UE5.3.2-Windows.zip) | [复制到引擎目录](PluginInstallation.md) |
| AI 操作插件 | [NodeForge-AI-1.2.0-Windows.zip](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/NodeForge-AI-1.2.0-Windows.zip) | [一次接入](AiInstallation.md) |

先保存并关闭使用插件的编辑器。普通用户将 ZIP 中的 NodeForge 文件夹复制到引擎 `Engine/Plugins/Marketplace`，然后在工程启用。AI 包解压到临时目录，按指南指定引擎与客户端；环境补装到同一插件位置。

从 v1.1.2 升级到 v1.2.0 时，AI 附加包不支持跨版迁移；先移除旧 AI 附加文件，再用 v1.2.0 包重新安装，`--upgrade-receipt` 只用于同版本受控更新。

准确大小和 SHA256 以同页 [ReleaseManifest.json](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/ReleaseManifest.json) 与 [Checksums.sha256](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/Checksums.sha256) 为准。GitHub 的 Source code 附件是源码，不能代替插件 ZIP。

仓库和发行附件已公开，无需登录。下载失败时可从 [Release tag v1.2.0](https://github.com/XRH66/NodeForge/releases/tag/v1.2.0) 下载；官网与安装包均可公开访问。
