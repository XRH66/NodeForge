# 版本身份与资料

## 当前版本

当前目标 NodeForge-1.2.0 / 1.2.0 / 桥 0.4.4 / SDK 2.3.0 / ABI 1。目录包含 71 个材质类和 327 个蓝图签名；节点目录状态仍为 experimental。

v1.2.0 新增默认 `/Game/NodeForge` 分类目录、可读请求编号、NodeForge 自有资产受控更新、面板智能补齐、复制给 AI，以及生成后同会话受控来源登记。

## 版本表

| 项目 | 当前值 |
| --- | --- |
| 资料包 | NodeForge-1.2.0 |
| MCP 桥 | 0.4.4 |
| UE 核心 | 1.2.0 |
| 引擎 | 5.3.2-29314046+++UE5+Release-5.3 |
| 目录适配器 | NodeForge-UE532-Graph-3 |
| 图协议 | Graph v2 / v3，共同描述 |
| Editor API | 1.0 / nodeforge.editor.v1 |

Manifest 绑定每页与数据的 SHA 和实际来源；页面与节点数量以本包 Manifest 为准。

## 按需要查阅

- [发行说明](ReleaseNotes.md)：本版新增、行为变化、升级、限制与验证说明。
- [兼容、迁移与回退](CompatibilityAndMigration.md)：普通插件、AI 附加包和旧资产的升级边界。
- [已知限制](KnownIssues.md)：平台、节点、资源读取和验证分层。

**DLL SHA：** `45b1bae41f2ee92529ec59fc76316cdbe48e2ff55ba5dd71a940c4f303d56855`

**CatalogDigest：** `5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00`

磁盘资料、当前运行实例和已安装插件可能不同。客户端必须实际读取确认，文件写入不能被称为已经加载。
