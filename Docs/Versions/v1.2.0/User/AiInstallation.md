# AI接入安装

让AI通过MCP查询节点、读取资源、编辑草稿并提交生成任务。AI接入是普通插件之外的可选步骤；只在UE面板操作的用户可以跳过本页。

## v1.2.0 AI 接入包

v1.2.0 AI 包自带固定 Python 3.12.4、依赖和离线手册，不需要另装 Python、创建虚拟环境或执行 `pip`。它只补装 AI 附加文件；普通插件核心仍是另一个同版 ZIP。

### 1. 准备

1. 下载 `NodeForge-AI-1.2.0-Windows.zip` 和同版普通插件 ZIP。
2. 保存并关闭使用该插件的 UE 编辑器。
3. 解压 AI 包到新的临时目录，确认其中有 `Scripts/InstallNodeForgeAi.ps1`、`Tools/NodeForgeMcp/Runtime/python.exe` 和 `Docs/Versions/v1.2.0`。

### 2. 安装

在 PowerShell 中把占位路径替换为真实值：

```powershell
& '<AI包目录>/Scripts/InstallNodeForgeAi.ps1' `
  -EngineRoot '<官方 UE 5.3.2 引擎目录>' `
  -Project '<工程.uproject>' `
  -PluginZip '<同版普通插件 ZIP>' `
  -ClientConfig '<客户端配置文件>' `
  -ClientFormat mcp-json
```

Codex TOML 客户端把 `-ClientFormat` 改为 `codex-toml`。已有已安装插件且明确指定安装目录时，可传 `-PluginDirectory`。客户端配置路径必须由用户明确给出，安装器不会猜 Claude、Cursor 或其它客户端的私有路径。

安装成功后，原结果会给出 `receipt`、用户级 `Installation.json`、MCP 启动命令和 stdio 检查结果。工具不会自动启动 UE。

### 3. 从 v1.1.2 升级

本版不支持跨版本 `--upgrade-receipt`。先关闭 UE，读取旧插件目录 `AiPackageManifest.json` 的 `files` 列表，只删除其中列出的旧 AI 附加文件；保留插件 `Binaries/`、`.uplugin`、工程 `Content/`、`Saved/` 和用户设置。然后用 v1.2.0 包按上面的命令重新安装，不传旧升级回执。

### 4. 确认连接

让 AI 先读取 `docs_index` 和 `docs_read`，确认载入的是 v1.2.0；再打开工程并执行 `nodeforge_connect`。能读取离线手册和能连接当前编辑器是两项不同确认。

面板状态只描述现有连接：

- **未连接**：当前工程尚未启动编辑器控制服务，仅 Codex 菜单项显示。
- **服务就绪**：服务存在，但没有 Codex bridge presence；不表示客户端已配置。
- **已连接**：至少一个 Codex bridge presence 存续，不检查最近心跳，也不代表调用成功。
- **未检测**：DeepSeek、Claude 和自定义客户端当前始终显示此项。

面板生成的 Codex 服务名是大写 `NodeForge`，安装器默认 `-ServerName nodeforge` 为小写。服务名字符串区分大小写；保留已有注册名，并确保同一客户端中只有一个 NodeForge 条目。

AI 安装默认 `readRoots` 是 `/Game/NodeForge`、`/Engine/EngineResources`、`/Engine/Functions/Engine_MaterialFunctions02`。产品读取器对项目已保存资源的实际只读范围是整个 `/Game`；`/Game` 外仍不开放。

## 常见问题

- **AI能读手册，但不能生成：** 检查当前编辑器是否按本次准备命令启动并完成连接。
- **找不到 Python 或依赖：** 重新解压 v1.2.0 AI 包并把 `Tools/NodeForgeMcp/Runtime` 保留完整；不要改用系统 Python 覆盖固定运行环境。
- **参数填哪里：** 安装结果和面板配置中的每个命令/参数分别填写，不要拼成一整行；见[填写示例](AiWorkflows.md)。
- **调用等待或结果未知：** 让AI查询原调用和报告，先停后续写入；见[结果与恢复](../Ai/ResultsAndRecovery.md)。
