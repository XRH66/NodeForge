# 乘法

用途：乘法。

前提：按本页原签名写精确输入/输出与允许属性，连接输入不可同时设default；目录发现不代表任意配置实测。所有节点须到有效Material输出；采样/函数需已存在准入资源及实际签名/SHA。

限制：只支持原目录明确字段/类型/默认；隐藏或不可写引脚不得填写。运行/数值范围/画面按原具体组合证据，不能推导全验。

精确身份（绑定本包；不能凭序号跨版匹配）：

```json
{
  "assetKind": "Material",
  "class": "/Script/Engine.MaterialExpressionMultiply"
}
```

当前原目录属性/允许默认/引脚与类型：

```json
{
  "class": "/Script/Engine.MaterialExpressionMultiply",
  "discovered": true,
  "constructible": true,
  "family": "ExistingMaterialFamilies",
  "minimumMaterialRevision": 0,
  "supportState": "experimental",
  "verified": "notEstablishedByCatalog",
  "inputs": [
    {
      "name": "A",
      "nativeType": 15,
      "required": false,
      "defaultProperty": "ConstA",
      "defaultValue": 0
    },
    {
      "name": "B",
      "nativeType": 15,
      "required": false,
      "defaultProperty": "ConstB",
      "defaultValue": 1
    }
  ],
  "outputs": [
    {
      "index": "0",
      "name": "None",
      "nativeType": 15,
      "mask": 0,
      "maskR": 0,
      "maskG": 0,
      "maskB": 0,
      "maskA": 0
    }
  ],
  "properties": {
    "ConstA": {
      "nativeType": "float",
      "default": 0,
      "valueSchema": {
        "type": "number",
        "minimum": -1000000,
        "maximum": 1000000
      }
    },
    "ConstB": {
      "nativeType": "float",
      "default": 1,
      "valueSchema": {
        "type": "number",
        "minimum": -1000000,
        "maximum": 1000000
      }
    }
  }
}
```

当前v3声明片段（v2使用下方历史绑定表示）：

```json
{
  "id": "ExampleNode",
  "class": "/Script/Engine.MaterialExpressionMultiply",
  "properties": {
    "ConstA": 0,
    "ConstB": 1
  }
}
```

这是单个节点的属性声明片段，不是可独立提交的完整图；还须满足引脚、连线、可达性和族限制。properties内是实际值，前面的原目录则是属性说明，不能互换。省略项沿原生默认；Time的原生Period=0不可显式写入，需覆盖周期时给正数。多个参数节点须各用唯一ParameterName。

来源：Plugins/NodeForge/Source/NodeForgeEditor/Private/NodeForgeNodeDefinitions.cpp。
历史记录保留原身份/配置/Build/层级，缺证据保持notEstablished：

```json
[
  {
    "verificationSource": "Catalog/UE532GraphVerification.json",
    "originalBuild": "notExplicitInVerification",
    "originalBinarySha256": "517d7694c57b01ace5e7a89c9e1541a5e1b13cb0da06f29c97875ff7f5f514e2",
    "originalCatalogDigest": "0d786af7d63e1ea209691493e9b336f50e61eaeb45ef34eeec12ff01b22a884f",
    "matchKind": "nativeIdentity",
    "record": {
      "class": "/Script/Engine.MaterialExpressionMultiply",
      "discovered": true,
      "constructible": true,
      "verification": "verifiedInListedGraphs",
      "checks": {
        "readback": "passedInListedGraphs",
        "compile": "passedInListedGraphs",
        "save": "passedInListedGraphs",
        "independentReopen": "passedInListedGraphs"
      },
      "caseNames": [
        "DynamicChanged",
        "DynamicPulse",
        "MaterialDefaults",
        "StaticAdded",
        "StaticShuffled",
        "StaticTopology",
        "Water",
        "WaterChanged"
      ],
      "uses": [
        {
          "case": "MaterialDefaults",
          "logicalId": "Dim",
          "requestedProperties": [],
          "requestedDefaults": [
            "B"
          ]
        },
        {
          "case": "StaticAdded",
          "logicalId": "TintStrength",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "StaticTopology",
          "logicalId": "TintStrength",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "StaticShuffled",
          "logicalId": "TintStrength",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "DynamicPulse",
          "logicalId": "Modulate",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "DynamicChanged",
          "logicalId": "Modulate",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "DirectionUWeight",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "DirectionVWeight",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "Emissive",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "NormalX",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "NormalY",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "PhaseU",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "PhaseV",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "ScaledTime",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "ScaledUV",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "WaveUToY",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "Water",
          "logicalId": "WaveVToX",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "DirectionUWeight",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "DirectionVWeight",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "Emissive",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "NormalX",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "NormalY",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "PhaseU",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "PhaseV",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "ScaledTime",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "ScaledUV",
          "requestedProperties": [],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "WaveUToY",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        },
        {
          "case": "WaterChanged",
          "logicalId": "WaveVToX",
          "requestedProperties": [
            "ConstB"
          ],
          "requestedDefaults": []
        }
      ],
      "runtime": "notAssessedHere",
      "visual": "notAssessedHere",
      "assetType": "Material"
    }
  },
  {
    "verificationSource": "Catalog/UE532BlueprintMotionVerification.json",
    "originalBuild": "notExplicitInVerification",
    "originalBinarySha256": "b5475c6feb8d6ac7f7011c29b65636aee7711f2a9919d80c5edeb7e5e8e8f7fe",
    "originalCatalogDigest": "a6488c77da856b78bd72ac32d5c480008f34cdb897524c2296289f088893b786",
    "matchKind": "nativeIdentity",
    "record": {
      "assetType": "Material",
      "class": "/Script/Engine.MaterialExpressionMultiply",
      "binding": null,
      "variableType": "",
      "discovered": true,
      "constructible": true,
      "compileSaveIndependentReopenVerified": true,
      "runtimeVerifiedInNamedCases": false,
      "compileEvidence": [
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "MaterialDefaults",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "StaticAdded",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "StaticTopology",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "StaticShuffled",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "DynamicPulse",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "DynamicChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "Water",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A",
            "B"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        },
        {
          "signature": [
            "Material",
            "/Script/Engine.MaterialExpressionMultiply",
            "",
            "",
            ""
          ],
          "case": "WaterChanged",
          "pinsConfiguredOrConnected": [
            "0",
            "A"
          ],
          "evidence": "internalEvidenceRetained"
        }
      ],
      "runtimeEvidence": [],
      "scope": "Only named fixture bindings/properties/ports/topologies; not every pin, parameter or combination"
    }
  },
  {
    "verificationSource": "Catalog/UE532TextureFunctionsVerification.json",
    "originalBuild": "notExplicitInVerification",
    "originalBinarySha256": "33b90d71974ef5f9064edcc81915ff7fe1251656b8cf5fc38f8d34e386088afc",
    "originalCatalogDigest": "340e22d25dbc9c24271c5e05c89c5043d366f765a5e8b9fc4bc40bd2080389d1",
    "matchKind": "nativeIdentity",
    "record": {
      "class": "/Script/Engine.MaterialExpressionMultiply",
      "family": "ExistingMaterialFamilies",
      "nativeDiscovered": true,
      "nativeConstructible": true,
      "supportState": "verified",
      "compileSaveIndependentReopen": [
        "RadialChanged",
        "RadialMask",
        "RotatingTexture"
      ],
      "visualSampleEvidence": [
        "TextureVisual1"
      ],
      "scope": "Representative sample evidence, not all configurations or per-node execution tracing",
      "realUi": "notRun",
      "noPluginDelivery": "notRun"
    }
  }
]
```

本期资料引用的实际证据（无条目时 notEstablished；签名证据不能代替组合编译/保存/Verify）：

```json
[]
```

返回[族索引](../MaterialNodeIndex.md)、[族限制](../Material.md)和[验证说明](../../Developer/TestingAndEvidence.md)。
