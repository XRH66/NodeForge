# API 参考入口

本页汇总正式 MCP 工具的入口和稳定返回字段。工具、输入与结果 schema 来自本包 `ToolContract`，帮助文字来自 `ToolMetadata`，原生参数定义来自 `Operations`。Graph 请求、RPC 调用、报告引用和连接 handle 是不同身份，不能互换。

## 工具分卷

- [工具分卷 1](AiApiTools1.md)
- [工具分卷 2](AiApiTools2.md)
- [工具分卷 3](AiApiTools3.md)
- [工具分卷 4](AiApiTools4.md)
- [工具分卷 5](AiApiTools5.md)

## 稳定返回字段

所有工具保留 `bridgeVersion` 和 `status`。业务结果同时保留 CLI 退出码、原生摘要、报告引用和未决调用记录；错误结果保留 `errors.code`。`docs`、`connect` 和 `report` 的成功分支分别提供对应字段。

`report_read` 遇到超出单次读取上限的子树时，返回 `navigation` 且 `selectionReturned=false`；`docs_index` 的发现摘要超过 32768 字节时明确拒绝，不截断后冒充完整结果。`unknown`、`pending`、`stopping` 状态都停止后续图操作；`waitingPersistence` 只表示原导入结果尚待持久化确认，不能改写为资产最终通过。

额外原生字段或兼容字段保持原 schema 含义，客户端不自行转换返回值。完整调用顺序见[任务配方](TaskRecipes.md)，结果恢复见[结果与恢复](ResultsAndRecovery.md)。

`/exportedRequest` 是完整导出专用 pointer：原 Graph 最多 65536 个 UTF-8 字节，一次返回 `text`、`value`、`payloadSha256` 和 `sourceRef`，不截断。其它子树仍限 32768 字节。`draft.replace` 和 `draft.loadFile` 只传完整 `text` 或原文件 `path`，以及 `sourceRef` 中的 `exportReportPath` 和 `exportReportSha256` 两项；不能把整个 `sourceRef` 塞入 `arguments`。详见[资产读取](AssetRead.md)。
