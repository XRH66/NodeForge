## 下载

Windows 64 位 · 官方 Unreal Engine 5.3.2

| 文件 | 用途 |
| --- | --- |
| [NodeForge 插件](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/NodeForge-1.2.0-UE5.3.2-Windows.zip) | 普通 UE 插件，无需 Python |
| [NodeForge AI 接入](https://github.com/XRH66/NodeForge/releases/download/v1.2.0/NodeForge-AI-1.2.0-Windows.zip) | 可选，包含连接服务与固定运行环境 |

两个包均为 v1.2.0，请配套使用。

## 更新

- 默认生成到 `/Game/NodeForge`，并自动分类材质、蓝图和材质实例；请求编号改为可读的 `<资产名>_v01` 递增形式。
- NodeForge 生成且有归属回执的资产可用新请求编号原地更新，相关引用与子蓝图会改指并重新编译；无归属回执的既有资产仍受保护。
- 新增“复制选中给 AI”“复制报错给 AI”，报错会附带合法引脚/属性候选；生成并保存的资产可在同一编辑器会话立即读取或导出。

## 升级

- 从 v1.1.2 升级 AI 附加包时，先移除旧 AI 附加文件，再用 v1.2.0 包重新安装；`--upgrade-receipt` 只用于同版本受控更新。
- v1.1.2 时期生成的旧资产没有归属回执。先在 v1.2.0 下用新副本或新路径生成一次，之后才能按回执更新原目标。

## 限制

仅支持 Windows 64 位和官方 UE 5.3.2。节点目录仍为实验支持。

- 默认 OpenWorld 关卡预加载且无受控来源的资源仍会被拒绝；请改用未预加载目标的关卡或独立工程。
- 面板接受部分下划线名称，但 AI 接口按当前目录 schema 会拒绝材质参数、蓝图变量和 Switch case 名中的下划线；交给 AI 时请使用 ASCII 字母和数字。
- 查询、辅助、业务三种真实界面点击测试模式本版未完成完整实际运行；相关原生检查已通过，下一版补齐。

<details>
<summary>附件说明</summary>

- `ReleaseManifest.json`：版本、适用环境和配套文件。
- `Checksums.sha256`：下载校验值。
- `Source code`：源码归档，安装请选插件 ZIP。

</details>
