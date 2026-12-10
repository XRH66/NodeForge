# 本版兼容、更新与回退

当前目标版本为 NodeForge-1.2.0 / 1.2.0 / 桥 0.4.4。JSON v2/v3 进入共同 GraphDocument 和原生核心，v1 只保留原固定有限语义。旧资产、原输入、调用、报告、收据和失败历史不自动迁移或改写。

## 普通插件升级

1. 保存并正常关闭使用 NodeForge 的 UE 编辑器。
2. 备份工程 `Content/`、`Config/NodeForgeInstallation.json`、`Saved/NodeForge/` 和客户端配置。
3. 用 v1.2.0 普通插件包替换同位置旧插件，避免工程和引擎中并存两份。
4. 重新打开工程，核对实际 DLL、`NodeForge.uplugin` 和安装 Manifest 身份。

精确旧设置 `/Game/NodeForgeTests` 会在面板载入时迁移到 `/Game/NodeForge` 的内存状态；只有点击应用设置时才持久化。旧根下自定义嵌套路径不自动改写到别处。

## AI 附加包升级

v1.1.2 到 v1.2.0 不支持跨版本 `--upgrade-receipt`。先关闭 UE，读取旧 `AiPackageManifest.json` 的 `files` 列表，只删除其中列出的旧 AI 附加文件；保留插件核心、工程内容、Saved 和用户设置。然后用 v1.2.0 AI 包重新安装，不传旧升级回执。`--upgrade-receipt` 仍只用于同版本、同插件和同引擎身份的受控更新。

## 旧资产归属

v1.1.2 生成的资产没有 `GeneratedTargets` 归属回执。升级后需先用新副本或新路径在 v1.2.0 成功生成一次，这一步会建立新的回执；之后才能用新 `requestId` 更新该目标。直接更新旧资产仍返回 `NFERR-TARGET-EXISTS`。没有回执的普通工程原有资产继续受保护。

## 回退

回退前先保存当前插件、AI、契约、配置和资产身份；确认没有 pending/unknown，正常结束自有编辑器。回退应成套替换插件 DLL、Manifest、ToolContract、AI 运行文件和文档，不要只替换 DLL 或版本字符串。保留新资产、输入、调用、报告、失败和用户后续改动，不用删除历史制造成功。
