# 已知限制与适用范围

本包对应 NodeForge-1.2.0 / 1.2.0 / 桥 0.4.4。节点目录仍为 experimental；某个签名称可发现、可构造，不代表所有配置、组合、画面或运行都已验证。

## 平台

- 仅支持 Windows 64 位和官方 UE 5.3.2。
- 安装器会核对引擎版本、模块和插件身份；不支持其它 UE 版本或定制引擎。

## 生成范围

- 普通 Material 限当前支持的 Surface 设置和节点目录。
- Actor Blueprint 限普通 Actor 单 EventGraph、已开放事件、函数、变量和对象上下文；不支持多图、数组/循环、新父类、任意函数/属性或额外组件。
- 普通 MaterialInstance 需要真实已保存父材质、实际参数和文件 SHA。
- 默认根为 `/Game/NodeForge`，目标可为 `/Game` 下最多 9 层子目录加资产名；每段 1–64 位 ASCII 字母、数字或下划线。
- 面板会接受材质参数节点 `ParameterName`、蓝图成员/变量名和 Switch case 名中的下划线，但 AI 接口按目录 schema 校验会拒绝这些字段。交给 AI 处理的图表中，请只用 ASCII 字母和数字命名这些字段（变量名和 case 名以字母开头）；目录段、资产名、节点 id 和 requestId 仍可使用下划线。下一版统一。

## 资源读取

- 有界查询支持 Texture2D、MaterialFunction、Material 元数据；结果中的 incomplete/truncated 必须保留，不能把未列出当不存在。
- 已保存 `/Game` 项目资源的只读范围是整个 `/Game`；`/Engine` 按具体类型和支持范围处理。
- 非 NodeForge 已加载对象若无受控来源，返回 `sourceMemoryUnproven`；插件不自动 reload、save 或编译源。
- 默认 OpenWorld 启动关卡可能预加载目标资源，改用不会预加载目标的新空关卡或独立工程。

## 生成后读取

- NodeForge 生成并保存的资产会登记受控来源并同步扫描 AssetRegistry；`sourceOriginRegistration.status=registered`、`reason=""`、`assetRegistry=ready` 时可在同一会话立即读取/导出。
- `failed`、`notReady`、文件变化、对象替换或 dirty 包都会拒绝；同会话读取成功不等于已完成独立重开 Verify。

## 验证边界

查询、辅助、业务三种真实界面点击测试模式本版未完成完整实际运行，相关测试代码问题留到下一版。原生检查、保存重开、材质画面、运行和打包分别属于不同证明层。
