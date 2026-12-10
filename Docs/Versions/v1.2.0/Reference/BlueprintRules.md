# NodeForge Actor 蓝图编写规则（v1.2.0 · UE 5.3.2）

本文规定 NodeForge 生成父类为 Actor 的蓝图时使用的 JSON v3 格式和可用节点，供生成式 AI 按规则编写，也供人核对。

- 适用版本：NodeForge v1.2.0，Unreal Engine 5.3.2（Windows 64 位）。
- 适用资产：父类固定为 `/Script/Engine.Actor` 的蓝图，只含一张 `EventGraph`。
- 不支持：自定义父类、额外组件、多个图、容器、任意结构体、循环、函数库或宏。
- 目录摘要：`catalogDigest` 固定为 `5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00`。

## 1. 一次输出什么

1. 只输出**一个 JSON 对象**，不要数组、不要拆成多份、不要在 JSON 里写注释。
2. 需要解释时，把解释放在 JSON 之外，用普通文字写。
3. JSON 必须能直接被 `JSON.parse` 解析：双引号、无尾逗号、无重复键。
4. 输出前逐项走一遍第 12 节的自检清单。

## 2. 根对象

根对象必须且只能有这七个字段：

| 字段 | 固定值或规则 |
| --- | --- |
| `format` | 固定 `"NodeForgeGraph"` |
| `version` | 固定 `3` |
| `requestId` | 本次请求的唯一编号，`^[A-Za-z0-9_]{1,64}$`；默认推荐 `<资产名>_v01` 递增，每次生成都要使用未使用值 |
| `catalogDigest` | 固定 `"5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00"` |
| `target` | `{"assetPath": "<目标资产路径>"}` |
| `asset` | `{"type": "Blueprint", "parent": {"class": "/Script/Engine.Actor"}, "members": {"variables": [...]}}` |
| `graphs` | 恰好一个元素的数组，见第 3 节 |

不要额外添加字段。

## 3. 目标路径、图与规模

**目标路径** `target.assetPath`：

- 默认根为 `/Game/NodeForge`，也可使用 `/Game` 下明确路径。
- 最多 9 层子目录加资产名；每段 1–64 位 ASCII 字母、数字或下划线。
- 未显式分类时，面板会放入 `Blueprints/<资产名>/<资产名>`。
- 不能有空格、扩展名、反斜线、`.`、`..` 路径段。
- 没有 NodeForge 归属回执的既有路径不能覆盖；有回执目标可用新的 `requestId` 更新。
- 例：`/Game/NodeForge/Blueprints/BPAiPreview/BPAiPreview`。

**图** `graphs` 恰好一个元素：

~~~json
{"id": "EventGraph", "kind": "EventGraph", "nodes": [], "edges": []}
~~~

- `id` 与 `kind` 都必须精确等于 `"EventGraph"`。
- `nodes` 至少 1 个、最多 128 个。
- `edges` 0–256 条。
- 要在运行时触发行为，需要事件节点和 exec 连线；纯数据图可以没有事件。

**文件与嵌套**：UTF-8 无 BOM；1–65,536 字节；嵌套深度不超过 32；不能出现 NUL、重复键、注释、尾逗号或未知字段。节点 `id` 使用 1–64 个 ASCII 字母、数字或下划线。

## 4. 变量

`asset.members.variables` 最多 64 个。每个变量：

~~~json
{"name": "Enabled", "type": {"kind": "Value", "name": "bool"}, "default": true}
~~~

- `name`：`^[A-Za-z][A-Za-z0-9]{0,63}$`；区分大小写书写，但**唯一性按大小写不敏感判断**；不能与 Actor 继承成员同名。
- `type`：固定形状 `{"kind": "Value", "name": "<类型>"}`，类型只能是下面 7 种之一。
- `default`：必填，写精确值，类型见下表。
- `attributes`：可选；一旦写就必须同时给全三个字段（见下）。

| 类型 | default 的 JSON 写法 |
| --- | --- |
| `bool` | `true` / `false` |
| `float` | 数字，绝对值不超过 1,000,000,000,000 |
| `string` | 字符串，最长 4096 |
| `vector` | `[x, y, z]` 三个数字，绝对值不超过 1,000,000,000,000 |
| `int` | 整数，范围 [-2147483648, 2147483647] |
| `name` | 非空名称，1–1023 字符；空名称必须精确写 `"None"`，不能写 `none`、`NONE` 等其它大小写形式（原生拒绝，不自动改写） |
| `rotator` | 对象 `{"pitch": 数字, "yaw": 数字, "roll": 数字}`，单位度，三个分量绝对值不超过 1,000,000,000,000 |

注意：

- `float` 变量在节点上表现为 `real` / `double` 引脚，写整数也可以，但不要写成字符串。
- `vector` 与 `rotator` 都是结构体引脚，不能当数值接。
- `int` 不能写小数，`name` 不能写空字符串。

`attributes`（可选，三个字段必须齐全）：

~~~json
{"instanceEditable": true, "category": "Gameplay", "tooltip": "是否启用"}
~~~

- `instanceEditable`：布尔。
- `category`：1–128 字符，不能以空白开头或结尾，可用 `|` 分层，不能含控制字符。
- `tooltip`：最长 1024 字符。

## 5. 节点类型与 binding

每个节点都必须有 `id`、`class`、`properties`。`properties` 一律是对象。

| 节点种类 | class | binding | properties |
| --- | --- | --- | --- |
| 事件 | `/Script/BlueprintGraph.K2Node_Event` | `{"kind": "Event", "owner": "…", "member": "…"}` | `{}` |
| 函数调用 | `/Script/BlueprintGraph.K2Node_CallFunction` | `{"kind": "Function", "owner": "…", "member": "…"}` | `{}` |
| 变量读取/写入 | `/Script/BlueprintGraph.K2Node_VariableGet` / `…K2Node_VariableSet` | `{"kind": "Member", "name": "<变量名>"}` | `{}` |
| Sequence | `/Script/BlueprintGraph.K2Node_ExecutionSequence` | 不加 binding | `{"outputCount": 2–8 的整数}` |
| Branch | `/Script/BlueprintGraph.K2Node_IfThenElse` | 不加 binding | `{}` |
| SwitchInteger | `/Script/BlueprintGraph.K2Node_SwitchInteger` | 不加 binding | `{"startIndex": 整数, "caseCount": 1–8, "hasDefault": 布尔}` |
| SwitchName | `/Script/BlueprintGraph.K2Node_SwitchName` | 不加 binding | `{"cases": [1–8 个唯一名称], "hasDefault": 布尔}` |

补充：

- `id` 使用 1–64 个 ASCII 字母、数字或下划线。
- `position` 可选，`[x, y]` 两个整数，绝对值不超过 100,000。
- 只有附录 B 里列出的函数可以当函数节点；`owner` 与 `member` 必须与附录 B 完全一致。
- 事件只有 `ReceiveBeginPlay` 与 `ReceiveTick` 两种，每种最多 1 个；纯数据图可以不放事件。

## 6. 引脚

引脚名必须原样使用附录里列出的名称，区分大小写。`input` 方向用于连线目标，`output` 方向用于连线来源。

- **变量节点**：附录里的引脚名 `Value` 是占位符，实际使用时要换成你声明的变量名。例如声明了 `Enabled`，读取节点就输出名为 `Enabled` 的引脚；写入节点输入也叫 `Enabled`，另有 `then` 与 `Output_Get`。
- **事件节点**：开始执行从 `then` 输出；`OutputDelegate` 是委托输出，一般不用连。`ReceiveTick` 另有 `DeltaSeconds` 输出（real/float）。
- **Sequence**：输入 `execute`，输出 `then_0`、`then_1`… 全小写，数量等于 `outputCount`。
- **Branch**：输入 `execute` 与 `Condition`，输出 `then`（条件为真）与 `else`。
- **SwitchInteger**：输入 `execute` 与 `Selection`（int）；`startIndex` 是 int32，`caseCount` 取 1–8 且必须满足 `startIndex + caseCount ≤ 2147483647`；输出是十进制字符串 `"0"`、`"1"`…（从 `startIndex` 起依次递增，**没有 case_ 前缀**）；`hasDefault` 为 true 时才有 `"Default"`。
- **SwitchName**：输入 `execute` 与 `Selection`（name）；`cases` 取 1–8 个，每个以 ASCII 字母开头、后续只能是字母或数字、总长 1–64，且按大小写不敏感唯一；输出名与 `cases` 一一对应；`hasDefault` 为 true 时才有 `"Default"`。`cases` 不能使用保留名：`None`、`Default`、`execute`、`Selection`，以及原生比较函数名。
- 标了 `hidden` 的引脚（例如函数节点的 `self`、`WorldContextObject`）不能作为连线端点，也不能设置默认值，由运行时上下文提供。

## 7. 连线与默认值

每条边是四个字符串：

~~~json
{"from": "Begin", "output": "then", "to": "Check", "input": "execute"}
~~~

- `from` / `to`：节点 id。
- `output` / `input`：附录里精确的引脚名。
- 一个输入最多接一条边；同一输入不能再写默认值。
- **每个 exec 输出最多接一个 exec 输入**；插件只做新增连线（MAKE），不会替换已有边。要串联多个执行步骤时，用 `Sequence` 的不同 `then_i` 输出，或把 `Branch` / `Switch` 的不同输出接到各自后续节点；不要把一个 exec 输出接到多个节点。
- 执行顺序完全由 exec 连线决定，**不按节点数组顺序**；不要用数组顺序表达“先做这个再做那个”。
- 数据引脚按原生类型连接，不做隐式类型转换；类型不符会被拒绝。
- 不允许自连、环路、替换已有连线。

**默认值 `defaults`**（可选对象，键是引脚名）：

- 只有未连接、可见、且标了可写（附录中带 `w`）的输入才能写默认值。
- 值是精确 JSON 类型：`bool` → 布尔；`real` / `float` → 数字；`int` → int32 整数；`string` → 字符串；`name` → 字符串（`"None"` 表示空）；`vector` → `[x, y, z]`；`rotator` → `{"pitch": …, "yaw": …, "roll": …}`。
- 附录里的“UE 默认文本”只是引擎里显示的值（例如 `"Hello"`、`"true"`、`"2.000000"`），**仅供参考**；提交时必须转成上面规定的 JSON 类型，不能照抄成字符串。
- 隐藏引脚和未标可写的引脚不能写默认值。
- 不支持任意对象、容器或自定义结构体默认值。

## 8. self 与组件

- 父类是 Actor，Actor 自身的函数（例如附录 B 中 owner 为 `/Script/Engine.Actor` 的函数）会自动以当前 Actor 作为 `self`，不需要连。
- 需要使用 SceneComponent 家族的节点时，`self` 只能来自同图内 `Actor.K2_GetRootComponent` 的 `ReturnValue`，并且只能有一条这样的直接连线。
- 不支持对象默认值、变量、字面量、cast、reroute、任意外部对象或自定义组件。

## 9. 函数目录与使用方式

附录 B 收录 299 个可调用函数，按 owner 分组：

| owner | 数量 |
| --- | --- |
| `/Script/Engine.KismetMathLibrary` | 240 |
| `/Script/Engine.KismetStringLibrary` | 42 |
| `/Script/Engine.Actor` | 10 |
| `/Script/Engine.SceneComponent` | 6 |
| `/Script/Engine.KismetSystemLibrary` | 1 |

函数节点必须写 `properties` 为空对象，信息全在 `binding`：

~~~json
{"id": "Say", "class": "/Script/BlueprintGraph.K2Node_CallFunction", "properties": {}, "binding": {"kind": "Function", "owner": "/Script/Engine.KismetSystemLibrary", "member": "PrintString"}, "defaults": {"InString": "Hello NodeForge"}}
~~~

附录 B 只列节点定义，不是完整请求；把多条组合起来时自检端口与类型。

## 10. 限制与禁止

- 只允许附录 A/B 中的类；禁止自定义父类、额外组件、多图、函数/宏/事件分发器、容器、任意结构体、循环、延迟节点。
- 不做隐式类型转换，不自动补节点，不自动替换连线。
- 节点数量上限 128、边上限 256、变量上限 64；这是输入规模限制，实际编译结果仍由 UE 决定。
- 纯数据图可以没有事件；不触发运行时行为的图不会产生可见效果。

## 11. 完整格式示例

下面是一份完整的 JSON 格式示例（4 个节点、3 条边）：开始运行后读取布尔变量 `Enabled`，为真时打印一行文字。示例中的 `requestId` 与 `target.assetPath` 是占位值。新目标必须未占用；只有明确更新 NodeForge 自有且有归属回执的目标时，才保留原路径并使用新的、未使用的 `requestId`。

~~~json
{
  "format": "NodeForgeGraph",
  "version": 3,
  "requestId": "BPAiPreview_v01",
  "catalogDigest": "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
  "target": {"assetPath": "/Game/NodeForge/Blueprints/BPAiPreview/BPAiPreview"},
  "asset": {
    "type": "Blueprint",
    "parent": {"class": "/Script/Engine.Actor"},
    "members": {
      "variables": [
        {"name": "Enabled", "type": {"kind": "Value", "name": "bool"}, "default": true}
      ]
    }
  },
  "graphs": [
    {
      "id": "EventGraph",
      "kind": "EventGraph",
      "nodes": [
        {"id": "Begin", "class": "/Script/BlueprintGraph.K2Node_Event", "properties": {}, "binding": {"kind": "Event", "owner": "/Script/Engine.Actor", "member": "ReceiveBeginPlay"}},
        {"id": "HasEnabled", "class": "/Script/BlueprintGraph.K2Node_VariableGet", "properties": {}, "binding": {"kind": "Member", "name": "Enabled"}},
        {"id": "Check", "class": "/Script/BlueprintGraph.K2Node_IfThenElse", "properties": {}},
        {"id": "Say", "class": "/Script/BlueprintGraph.K2Node_CallFunction", "properties": {}, "binding": {"kind": "Function", "owner": "/Script/Engine.KismetSystemLibrary", "member": "PrintString"}, "defaults": {"InString": "Hello NodeForge"}}
      ],
      "edges": [
        {"from": "Begin", "output": "then", "to": "Check", "input": "execute"},
        {"from": "HasEnabled", "output": "Enabled", "to": "Check", "input": "Condition"},
        {"from": "Check", "output": "then", "to": "Say", "input": "execute"}
      ]
    }
  ]
}
~~~

## 12. 自检清单

- [ ] 根对象只有七个字段，`version` 是数字 `3`，`catalogDigest` 完全一致。
- [ ] `requestId` 使用未使用值；新建目标默认位于 `/Game/NodeForge` 分类目录，NodeForge 自有目标更新时保留路径并使用新 `requestId`。
- [ ] `graphs` 只有一张，`id` 与 `kind` 都精确是 `EventGraph`。
- [ ] `asset.parent.class` 是 `/Script/Engine.Actor`。
- [ ] 变量名唯一（忽略大小写）、不与继承成员冲突；`default` 类型与变量类型匹配，`name` 空值写 `"None"`。
- [ ] 每个节点的 `class` 能在附录 A/B 精确找到；binding 形状与该类匹配，`properties` 是该类允许的形状。
- [ ] 函数节点的 `owner` 与 `member` 与附录 B 完全一致。
- [ ] 变量节点的引脚名换成了实际变量名。
- [ ] `output` / `input` 是精确引脚名；Sequence 用 `then_0` 小写；SwitchInteger 分支用十进制字符串，`startIndex + caseCount ≤ 2147483647`。
- [ ] 每个 exec 输出最多接一个 exec 输入，需要多步时用 Sequence / Branch / Switch 的不同输出。
- [ ] 没有自连、环路、隐式转换、隐藏引脚连线、隐藏引脚默认值，也没有把已连线输入再写默认值。
- [ ] 输出是单个 JSON 对象，可直接解析。

## 附录 A · 事件、控制流与变量节点（28 条）

引脚行的读法：名称按原样写入连接端点的引脚字段；category 与 subtype 说明该引脚原生类型；`h` 表示 hidden，原生隐藏引脚，既不能设置默认值也不能作为连线端点（`self` 由上下文自动提供）；`w` 表示 defaultWritable，只有标了 `w` 且未连接的输入才能写 defaults；UE 默认文本是引擎显示值，仅供参考，提交时必须转换成规定 JSON 类型（例如 real/float 写数字、string 写字符串、bool 写 true/false）；范围、整数、最长是该默认值的原生约束。

| 分组 | 条数 | 配置方式 |
| --- | --- | --- |
| 事件 | 2 | binding.kind = Event |
| Sequence | 7 | properties.outputCount |
| Branch | 1 | properties 为空对象 |
| SwitchInteger | 2 | properties.startIndex / caseCount / hasDefault |
| SwitchName | 2 | properties.cases / hasDefault |
| 变量读取 | 7 | binding.kind = Member |
| 变量写入 | 7 | binding.kind = Member |

### 事件

#### ReceiveBeginPlay

- 类 `/Script/BlueprintGraph.K2Node_Event`
- binding `{"kind":"Event","owner":"/Script/Engine.Actor","member":"ReceiveBeginPlay"}`
- properties 固定写 `{}`
- 输出 `OutputDelegate`，category delegate
- 输出 `then`，category exec

#### ReceiveTick

- 类 `/Script/BlueprintGraph.K2Node_Event`
- binding `{"kind":"Event","owner":"/Script/Engine.Actor","member":"ReceiveTick"}`
- properties 固定写 `{}`
- 输出 `OutputDelegate`，category delegate
- 输出 `then`，category exec
- 输出 `DeltaSeconds`，category real / float，UE 默认文本 "0.0"

### 控制流

#### Sequence（outputCount 2）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 2}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec

#### Sequence（outputCount 3）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 3}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec

#### Sequence（outputCount 4）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 4}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec
- 输出 `then_3`，category exec

#### Sequence（outputCount 5）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 5}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec
- 输出 `then_3`，category exec
- 输出 `then_4`，category exec

#### Sequence（outputCount 6）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 6}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec
- 输出 `then_3`，category exec
- 输出 `then_4`，category exec
- 输出 `then_5`，category exec

#### Sequence（outputCount 7）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 7}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec
- 输出 `then_3`，category exec
- 输出 `then_4`，category exec
- 输出 `then_5`，category exec
- 输出 `then_6`，category exec

#### Sequence（outputCount 8）

- 类 `/Script/BlueprintGraph.K2Node_ExecutionSequence`
- binding：无
- properties `{"outputCount": 8}`
- 输入 `execute`，category exec
- 输出 `then_0`，category exec
- 输出 `then_1`，category exec
- 输出 `then_2`，category exec
- 输出 `then_3`，category exec
- 输出 `then_4`，category exec
- 输出 `then_5`，category exec
- 输出 `then_6`，category exec
- 输出 `then_7`，category exec

#### Branch（IfThenElse）

- 类 `/Script/BlueprintGraph.K2Node_IfThenElse`
- binding：无
- properties `{}`
- 输入 `execute`，category exec
- 输入 `Condition`，category bool，w，UE 默认文本 "true"
- 输出 `then`，category exec
- 输出 `else`，category exec

#### SwitchInteger（startIndex 0，caseCount 2，hasDefault false）

- 类 `/Script/BlueprintGraph.K2Node_SwitchInteger`
- binding：无
- properties `{"hasDefault": false, "startIndex": 0, "caseCount": 2}`
- 说明：分支输出引脚名依次是 `0`、`1`，就是十进制文本（startIndex 起依次加 1），没有 case_ 前缀；只有 hasDefault 为 true 时才存在 `Default` 输出。
- 输入 `execute`，category exec
- 输入 `Selection`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `NotEqual_IntInt`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输出 `0`，category exec
- 输出 `1`，category exec

#### SwitchInteger（startIndex 0，caseCount 2，hasDefault true）

- 类 `/Script/BlueprintGraph.K2Node_SwitchInteger`
- binding：无
- properties `{"hasDefault": true, "startIndex": 0, "caseCount": 2}`
- 说明：分支输出引脚名依次是 `0`、`1`，就是十进制文本（startIndex 起依次加 1），没有 case_ 前缀；只有 hasDefault 为 true 时才存在 `Default` 输出。
- 输出 `Default`，category exec
- 输入 `execute`，category exec
- 输入 `Selection`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `NotEqual_IntInt`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输出 `0`，category exec
- 输出 `1`，category exec

#### SwitchName（cases CaseA、CaseB，hasDefault false）

- 类 `/Script/BlueprintGraph.K2Node_SwitchName`
- binding：无
- properties `{"hasDefault": false, "cases": ["CaseA", "CaseB"]}`
- 说明：输出引脚名依次是 `CaseA`、`CaseB`，与 cases 一一对应；只有 hasDefault 为 true 时才存在 `Default` 输出。
- 输入 `execute`，category exec
- 输入 `Selection`，category name，w，UE 默认文本 "None"，最长 1023
- 输入 `NotEqual_NameName`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输出 `CaseA`，category exec
- 输出 `CaseB`，category exec

#### SwitchName（cases CaseA、CaseB，hasDefault true）

- 类 `/Script/BlueprintGraph.K2Node_SwitchName`
- binding：无
- properties `{"hasDefault": true, "cases": ["CaseA", "CaseB"]}`
- 说明：输出引脚名依次是 `CaseA`、`CaseB`，与 cases 一一对应；只有 hasDefault 为 true 时才存在 `Default` 输出。
- 输出 `Default`，category exec
- 输入 `execute`，category exec
- 输入 `Selection`，category name，w，UE 默认文本 "None"，最长 1023
- 输入 `NotEqual_NameName`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输出 `CaseA`，category exec
- 输出 `CaseB`，category exec

### 变量读取与写入

#### VariableGet（variableType bool）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：bool。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category bool，UE 默认文本 "false"
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType float）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：float。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category real / double，UE 默认文本 "0.0"
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType int）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：int。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType name）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：name。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category name，UE 默认文本 "None"，最长 1023
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType rotator）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：rotator。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType string）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：string。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category string
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableGet（variableType vector）

- 类 `/Script/BlueprintGraph.K2Node_VariableGet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：vector。引脚 `Value` 是占位名，写入连接时换成你声明的成员名，方向与类型不变。
- 输出 `Value`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"
- 输入 `self`，category object，subtype {selfBlueprint}，h

#### VariableSet（variableType bool）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：bool。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category bool，w，UE 默认文本 "false"
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category bool，UE 默认文本 "false"

#### VariableSet（variableType float）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：float。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category real / double，w，UE 默认文本 "0.0"
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category real / double，UE 默认文本 "0.0"

#### VariableSet（variableType int）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：int。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### VariableSet（variableType name）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：name。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category name，w，UE 默认文本 "None"，最长 1023
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category name，UE 默认文本 "None"，最长 1023

#### VariableSet（variableType rotator）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：rotator。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"

#### VariableSet（variableType string）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：string。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category string，w
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category string

#### VariableSet（variableType vector）

- 类 `/Script/BlueprintGraph.K2Node_VariableSet`
- binding `{"kind":"Member","name":"<你声明的变量名>"}`，properties 写 `{}`
- 变量类型：vector。引脚 `Value` 是占位名，换成你声明的成员名；`Output_Get` 是写入后的值输出。
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `Value`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `self`，category object，subtype {selfBlueprint}，h
- 输出 `Output_Get`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

## 附录 B · 函数节点目录（299 条，按 owner 分组）

每条都可写成 binding `{"kind":"Function","owner":<下表 owner>,"member":<标题>}`，properties 写 `{}`。函数节点的引脚名、方向和类型以本条为准。

| owner | 函数数 |
| --- | --- |
| /Script/Engine.Actor | 10 |
| /Script/Engine.KismetMathLibrary | 240 |
| /Script/Engine.KismetStringLibrary | 42 |
| /Script/Engine.KismetSystemLibrary | 1 |
| /Script/Engine.SceneComponent | 6 |

### owner /Script/Engine.Actor（10）

#### GetActorForwardVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"GetActorForwardVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### GetActorRightVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"GetActorRightVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### GetActorScale3D

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"GetActorScale3D"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### GetActorUpVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"GetActorUpVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### K2_GetActorLocation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"K2_GetActorLocation"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### K2_GetActorRotation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"K2_GetActorRotation"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"

#### K2_GetRootComponent

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"K2_GetRootComponent"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输出 `ReturnValue`，category object，subtype /Script/Engine.SceneComponent

#### K2_SetActorLocation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"K2_SetActorLocation"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输入 `NewLocation`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `bSweep`，category bool，w，UE 默认文本 "false"
- 输出 `SweepHitResult`，category struct，subtype /Script/Engine.HitResult
- 输入 `bTeleport`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### K2_SetActorRotation

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"K2_SetActorRotation"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输入 `NewRotation`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输入 `bTeleportPhysics`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### SetActorScale3D

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.Actor","member":"SetActorScale3D"}`
- properties 固定写 `{}`
- 输入 `execute`，category exec
- 输出 `then`，category exec
- 输入 `self`，category object，subtype /Script/Engine.Actor
- 输入 `NewScale3D`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"

### owner /Script/Engine.KismetMathLibrary（240）

#### Abs

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Abs"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Abs_Int

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Abs_Int"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Acos

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Acos"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Add_DoubleDouble

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Add_DoubleDouble"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输入 `B`，category real / double，w，UE 默认文本 "1.000000"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Add_IntInt

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Add_IntInt"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `B`，category int，w，UE 默认文本 "1"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Add_VectorFloat

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Add_VectorFloat"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `B`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Add_VectorInt

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Add_VectorInt"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `B`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Add_VectorVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Add_VectorVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `B`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### And_IntInt

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"And_IntInt"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `B`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Asin

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Asin"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Atan

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Atan"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Atan2

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Atan2"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Y`，category real / double，w，UE 默认文本 "0.0"
- 输入 `X`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### BooleanAND

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BooleanAND"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category bool，w，UE 默认文本 "false"
- 输入 `B`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### BooleanNAND

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BooleanNAND"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category bool，w，UE 默认文本 "false"
- 输入 `B`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### BooleanNOR

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BooleanNOR"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category bool，w，UE 默认文本 "false"
- 输入 `B`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### BooleanOR

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BooleanOR"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category bool，w，UE 默认文本 "false"
- 输入 `B`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### BooleanXOR

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BooleanXOR"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category bool，w，UE 默认文本 "false"
- 输入 `B`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### BreakRotIntoAxes

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BreakRotIntoAxes"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InRot`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"
- 输出 `X`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"
- 输出 `Y`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"
- 输出 `Z`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### BreakRotator

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BreakRotator"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InRot`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输出 `Roll`，category real / float，UE 默认文本 "0.0"
- 输出 `Pitch`，category real / float，UE 默认文本 "0.0"
- 输出 `Yaw`，category real / float，UE 默认文本 "0.0"

#### BreakVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"BreakVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InVec`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输出 `X`，category real / double，UE 默认文本 "0.0"
- 输出 `Y`，category real / double，UE 默认文本 "0.0"
- 输出 `Z`，category real / double，UE 默认文本 "0.0"

#### Clamp

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Clamp"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Value`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Min`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Max`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### ClampAngle

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"ClampAngle"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `AngleDegrees`，category real / double，w，UE 默认文本 "0.0"
- 输入 `MinAngleDegrees`，category real / double，w，UE 默认文本 "0.0"
- 输入 `MaxAngleDegrees`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### ClampAxis

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"ClampAxis"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Angle`，category real / float，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / float，UE 默认文本 "0.0"

#### ClampVectorSize

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"ClampVectorSize"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `Min`，category real / double，w，UE 默认文本 "0.0"
- 输入 `Max`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### ComposeRotators

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"ComposeRotators"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输入 `B`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"

#### Conv_BoolToDouble

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_BoolToDouble"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InBool`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Conv_BoolToInt

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_BoolToInt"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InBool`，category bool，w，UE 默认文本 "false"
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### Conv_DoubleToVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_DoubleToVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InDouble`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Conv_IntToBool

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_IntToBool"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InInt`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category bool，UE 默认文本 "false"

#### Conv_IntToDouble

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_IntToDouble"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InInt`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Conv_IntToVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_IntToVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InInt`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Conv_RotatorToVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_RotatorToVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InRot`，category struct，subtype /Script/CoreUObject.Rotator，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Conv_VectorToRotator

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Conv_VectorToRotator"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `InVec`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Rotator，UE 默认文本 "0, 0, 0"

#### Cos

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Cos"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### CreateVectorFromYawPitch

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"CreateVectorFromYawPitch"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Yaw`，category real / float，w，UE 默认文本 "0.0"
- 输入 `Pitch`，category real / float，w，UE 默认文本 "0.0"
- 输入 `Length`，category real / float，w，UE 默认文本 "1.000000"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### Cross_VectorVector

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Cross_VectorVector"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输入 `B`，category struct，subtype /Script/CoreUObject.Vector，w，UE 默认文本 "0, 0, 0"
- 输出 `ReturnValue`，category struct，subtype /Script/CoreUObject.Vector，UE 默认文本 "0, 0, 0"

#### DaysInMonth

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DaysInMonth"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Year`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输入 `Month`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### DaysInYear

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DaysInYear"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Year`，category int，w，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数
- 输出 `ReturnValue`，category int，UE 默认文本 "0"，范围 [-2147483648, 2147483647]，整数

#### DegAcos

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegAcos"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegAsin

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegAsin"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegAtan

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegAtan"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegAtan2

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegAtan2"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `Y`，category real / double，w，UE 默认文本 "0.0"
- 输入 `X`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegCos

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegCos"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegSin

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegSin"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegTan

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegTan"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### DegreesToRadians

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"DegreesToRadians"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

#### Divide_DoubleDouble

- 类 `/Script/BlueprintGraph.K2Node_CallFunction`
- binding `{"kind":"Function","owner":"/Script/Engine.KismetMathLibrary","member":"Divide_DoubleDouble"}`
- properties 固定写 `{}`
- 输入 `self`，category object，subtype /Script/Engine.KismetMathLibrary，h，默认对象 /Script/Engine.Default__KismetMathLibrary
- 输入 `A`，category real / double，w，UE 默认文本 "0.0"
- 输入 `B`，category real / double，w，UE 默认文本 "1.000000"
- 输出 `ReturnValue`，category real / double，UE 默认文本 "0.0"

## 分卷目录

- [第 1 部分](BlueprintRules.md)
- [第 2 部分](BlueprintRulesPart2.md)
- [第 3 部分](BlueprintRulesPart3.md)
- [第 4 部分](BlueprintRulesPart4.md)
