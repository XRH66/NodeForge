# 写入本Actor声明的rotator成员变量

用途：写入本Actor声明的rotator成员变量。

前提：按本页原签名写精确输入/输出与允许属性，连接输入不可同时设default；目录发现不代表任意配置实测。仅Actor单EventGraph。owner/member精确；变量Value占位换实际声明，Sequence/Switch按实际配置核端口。

限制：只支持原目录明确字段/类型/默认；隐藏或不可写引脚不得填写。运行/数值范围/画面按原具体组合证据，不能推导全验。

精确身份（绑定本包；不能凭序号跨版匹配）：

```json
{
  "assetKind": "Blueprint",
  "class": "/Script/BlueprintGraph.K2Node_VariableSet",
  "variableType": "rotator"
}
```

当前原目录属性/允许默认/引脚与类型：

```json
{
  "class": "/Script/BlueprintGraph.K2Node_VariableSet",
  "properties": {
    "variable": "Value"
  },
  "discovered": true,
  "actionDatabaseMatch": false,
  "constructible": true,
  "family": "RotatorMembers",
  "supportState": "experimental",
  "verified": "See regression evidence; discovery and instance construction do not imply compiled/runtime support",
  "variableType": "rotator",
  "pins": [
    {
      "name": "execute",
      "direction": "input",
      "category": "exec",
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
      "name": "Value",
      "direction": "input",
      "category": "struct",
      "subcategory": "None",
      "subtype": "/Script/CoreUObject.Rotator",
      "hidden": false,
      "defaultWritable": true,
      "defaultText": "0, 0, 0",
      "defaultObject": ""
    },
    {
      "name": "self",
      "direction": "input",
      "category": "object",
      "subcategory": "None",
      "subtype": "{selfBlueprint}",
      "hidden": true,
      "defaultWritable": false,
      "defaultText": "",
      "defaultObject": ""
    },
    {
      "name": "Output_Get",
      "direction": "output",
      "category": "struct",
      "subcategory": "None",
      "subtype": "/Script/CoreUObject.Rotator",
      "hidden": false,
      "defaultWritable": false,
      "defaultText": "0, 0, 0",
      "defaultObject": ""
    }
  ]
}
```

当前v3声明片段（v2使用下方历史绑定表示）：

```json
{
  "id": "ExampleNode",
  "class": "/Script/BlueprintGraph.K2Node_VariableSet",
  "properties": {},
  "binding": {
    "kind": "Member",
    "name": "Value"
  }
}
```

这是该节点的声明片段，不是独立可生成完整图；按族规则补必需默认/输入/连接/输出。

来源：Plugins/NodeForge/Source/NodeForgeEditor/Private/NodeForgeNodeDefinitions.cpp。
历史记录保留原身份/配置/Build/层级，缺证据保持notEstablished：

```json
[
  {
    "verificationSource": "Catalog/UE532BlueprintRotatorsVerification.json",
    "originalBuild": "Build44",
    "originalBinarySha256": "ad22acce7c0fc9aa6804dcba745fdeb13b1380cf9ca03d4ede916dd936177d97",
    "originalCatalogDigest": "272ec558cb541bb1d69b4d998c4aced90cbcbe32ec42f3926a8005618eb52950",
    "matchKind": "nativeIdentity",
    "record": {
      "class": "/Script/BlueprintGraph.K2Node_VariableSet",
      "variableType": "rotator",
      "nativeDiscovered": true,
      "nativeConstructible": true,
      "actionDatabaseMatch": false,
      "supportState": "verified",
      "compileSaveIndependentReopen": [
        "internalEvidenceRetained",
        "internalEvidenceRetained"
      ],
      "runtimeSampleEvidence": [
        "internalEvidenceRetained",
        "internalEvidenceRetained"
      ],
      "exportCopyIndependentReopen": [
        "internalEvidenceRetained"
      ],
      "scope": "Actor member; strict pitch/yaw/roll object default, native variable spawners and exact pins. Array order does not control execution.",
      "realUi": "notRun",
      "externalAiOriginal": "notRun",
      "noPluginDelivery": "notRun"
    }
  }
]
```

本期资料引用的实际证据（无条目时 notEstablished；签名证据不能代替组合编译/保存/Verify）：

```json
[]
```

返回[族索引](../BlueprintNodeIndex.md)、[族限制](../Blueprint.md)和[验证说明](../../Developer/TestingAndEvidence.md)。
