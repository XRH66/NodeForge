# 普通Actor逐帧事件，实际DeltaSeconds用于速度积分

用途：普通Actor逐帧事件，实际DeltaSeconds用于速度积分。

前提：普通Actor单EventGraph，当前目录支持ReceiveTick；每个精确事件最多一个，可与BeginPlay共存。DeltaSeconds真实原生端口及MAKE资格由BT3核定。

限制：仅本期X轴100厘米/秒样例验收，不推广其它持续行为/帧率/组件/父类。旧133/132摘要不支持Tick。

精确身份（绑定本包；不能凭序号跨版匹配）：

```json
{
  "assetKind": "Blueprint",
  "class": "/Script/BlueprintGraph.K2Node_Event",
  "binding": {
    "owner": "/Script/Engine.Actor",
    "member": "ReceiveTick"
  }
}
```

当前原目录属性/允许默认/引脚与类型：

```json
{
  "class": "/Script/BlueprintGraph.K2Node_Event",
  "properties": {
    "owner": "/Script/Engine.Actor",
    "member": "ReceiveTick"
  },
  "discovered": true,
  "actionDatabaseMatch": true,
  "constructible": true,
  "family": "ExistingCore",
  "minimumBlueprintRevision": 11,
  "supportState": "experimental",
  "verified": "See regression evidence; discovery and instance construction do not imply compiled/runtime support",
  "variableType": "",
  "pins": [
    {
      "name": "OutputDelegate",
      "direction": "output",
      "category": "delegate",
      "subcategory": "None",
      "subtype": "",
      "hidden": false,
      "defaultWritable": false,
      "defaultText": "",
      "defaultObject": ""
    },
    {
      "name": "then",
      "direction": "output",
      "category": "exec",
      "subcategory": "None",
      "subtype": "",
      "hidden": false,
      "defaultWritable": false,
      "defaultText": "",
      "defaultObject": ""
    },
    {
      "name": "DeltaSeconds",
      "direction": "output",
      "category": "real",
      "subcategory": "float",
      "subtype": "",
      "hidden": false,
      "defaultWritable": false,
      "defaultText": "0.0",
      "defaultObject": ""
    }
  ]
}
```

当前v3声明片段（v2使用下方历史绑定表示）：

```json
{
  "id": "Tick",
  "class": "/Script/BlueprintGraph.K2Node_Event",
  "properties": {},
  "binding": {
    "kind": "Event",
    "owner": "/Script/Engine.Actor",
    "member": "ReceiveTick"
  }
}
```

v3 typed Event绑定片段；完整两事件配方见AiBlueprintTick，原生资格与运行结果由同版报告追溯。

来源：Plugins/NodeForge/Source/NodeForgeEditor/Private/NodeForgeNodeDefinitions.cpp。
历史记录保留原身份/配置/Build/层级，缺证据保持notEstablished：

```json
[]
```

本期资料引用的实际证据（无条目时 notEstablished；签名证据不能代替组合编译/保存/Verify）：

```json
[]
```

返回[族索引](../BlueprintNodeIndex.md)、[族限制](../Blueprint.md)和[验证说明](../../Developer/TestingAndEvidence.md)。
