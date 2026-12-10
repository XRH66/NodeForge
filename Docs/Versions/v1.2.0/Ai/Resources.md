# 发现资源、精确检查与引用生成

公开副本中的请求、目标、进程、会话及来源报告身份为虚构示例；历史产品结论保持，原始证明由维护者内部保留。实际调用须使用本次分配和返回的完整原 text/sourceRef，示例身份与零摘要不能作为来源证明。

适用 NodeForge-1.2.0 / 1.2.0 / 桥 0.4.4。本期只增加一个 resources.query 业务，列表种类为 Texture2D、MaterialFunction、Material。JSON2/3和原生成、来源、准备/预览流程保持；没有逐资源/逐节点 MCP 工具。目录与本期新行为是否已取得真实证据，以本包 publicationStatus 和发行说明为准。

## 1. 前置与身份

先 docs_index，再读 Readme、AiPreparation、FeatureMap、GraphAuthoring。确认本包 DLL/目录/工具/版本一致；操作者已有明确绑定及当前专用编辑器注册，再 connect 取 handle，并 draft_get 取真实字符串修订。每个 GT 调用首次发送前保存自己的 callId 与参数；下方全零 handle、修订0和 Allocated 前缀是虚构格式，不能直接提交。

## 2. 有界列表

调用 nodeforge_resources_query：

```json
{
  "handle": "00000000000000000000000000000000",
  "callId": "AllocatedTextureQuery",
  "expectedDraftRevision": "0",
  "arguments": {
    "kind": "Texture2D",
    "directory": "/Engine/EngineResources",
    "nameContains": "Gray",
    "recursive": false,
    "limit": 50,
    "after": ""
  }
}
```

kind 精确为上面三个值；`directory` 不能为空，并且必须是以 `/Game/` 或 `/Engine/` 开头的具体子目录；不能使用 `/Game` 或 `/Engine` 根本身，也不支持根级全库扫描。项目资源查询会在给定 `/Game/` 子目录、目录深度 16、目录数 128、访问条目 5000 和 `limit` 边界内递归；`/Engine/` 只使用该 kind 支持的具体目录。`nameContains` 最多 128 字符，省略为空；`recursive` 省略为 false；`limit` 为 1–200，省略为 50；`after` 最多 512 字符。大 `limit` 不会绕过遍历上限。

从原返回资源查询报告的 /resourceQuery 读取完整过滤、路径/类/名称、政策版本、registry扫描状态、complete/truncated、next和条目。列表只使用磁盘登记元数据，不加载对象、不创建 Origins、草稿或资产。discovered/policyAllowed不等于 inspected；requireInspect=true，graphExport保持未知。complete=false、扫描中、访问上限或缺元数据时不把空列表当完整结果，不继续分页；先缩小目录或查登记状态。只有真正完整且有 next 时，把它原样放入 after，保留其它过滤。没有跨页稳定快照承诺，目录变化时按精确 objectPath 去重。

返回中的 reports 提供真实 reportId；按该 reportId 调用 nodeforge_report_read。子树超32768字节时，读取返回 navigation，再选 /resourceQuery/rows/0 等更小 pointer；禁止拿摘要拼完整来源证明。

## 3. 精确检查与字段映射

列表行给出准确 objectPath 后再调用 nodeforge_resources_inspect：

```json
{
  "handle": "00000000000000000000000000000000",
  "callId": "AllocatedTextureInspect",
  "expectedDraftRevision": "0",
  "arguments": {
    "kind": "Texture2D",
    "source": "/Engine/EngineResources/Gray.Gray"
  }
}
```

检查原报告 /resourceRead 和 /texture：已保存、干净、准确 Texture2D、nonvirtual、源文件 SHA、尺寸、sRGB、压缩和原生采样器。/texture/properties 的 Texture、SamplerType 可直接用于原纹理节点 properties；没有新 TextureSha 字段。实际资格在正式预检/构造时重核，不缓存一次通过的对象来放宽来源。无保存加载证明的预加载源仍 sourceMemoryUnproven，不自动 reload/resave；默认 OpenWorld 启动图可能预加载 WhiteSquareTexture，改用不会预加载目标的空关卡或独立工程。NodeForge 本轮生成并保存的对象在 `sourceOriginRegistration.status=registered` 且 `assetRegistry=ready` 时可在同一会话立即 inspect/export。

函数使用同一工具，kind=MaterialFunction：

```json
{
  "handle": "00000000000000000000000000000000",
  "callId": "AllocatedFunctionInspect",
  "expectedDraftRevision": "0",
  "arguments": {
    "kind": "MaterialFunction",
    "source": "/Engine/Functions/Engine_MaterialFunctions02/SmoothStep.SmoothStep"
  }
}
```

原报告 /functionSignature 和 /nodeTemplate 给准确输入、输出、optional/defaultPolicy、函数直接文件 SHA 与声明片段。v2使用原 properties.MaterialFunction / FunctionAssetSha256；v3将它们分别映射到 binding.kind=MaterialFunction、path、assetSha256，properties为空。不能猜 Alpha/Min/Max 引脚、用旧 SHA 或递归依赖安全结论代替当前检查。函数本体创建、函数图导出和逐调用默认适配未开放。

Material列表不提供整图可导出资格。普通父材质参数使用 inspect(kind=MaterialParameters)并检查父 SHA；两族原图完整导出使用原 graphs.export，详[AiAssetRead](AssetRead.md)。读取和列表均不自动载入草稿。

## 4. 两种完整表示

下列同一材质配方把世界 X 的 SmoothStep 结果接 OpacityMask，Gray 纹理乘颜色接 EmissiveColor，Surface/Masked/Unlit。它们是完整结构模板，不是已经分配的提交：request/目标替换为本次真实新身份，摘要取真实候选目录；函数 SHA/引脚及纹理资格须当前正式 inspect 再核。不能只换目录摘要绕过能力门槛。

v3：

```json
{
  "format": "NodeForgeGraph",
  "version": 3,
  "requestId": "ReplaceWithNewRequest",
  "catalogDigest": "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
  "target": {
    "assetPath": "/Game/NodeForge/Materials/MResource/MResource"
  },
  "asset": {
    "type": "Material",
    "settings": {
      "domain": "Surface",
      "blend": "Masked",
      "shading": "Unlit",
      "twoSided": true,
      "opacityMaskClipValue": 0.5,
      "ditheredLodTransition": false,
      "ditherOpacityMask": false,
      "allowNegativeEmissiveColor": false
    }
  },
  "graphs": [
    {
      "id": "MaterialGraph",
      "kind": "Material",
      "nodes": [
        {
          "id": "Position",
          "class": "/Script/Engine.MaterialExpressionWorldPosition",
          "properties": {
            "WorldPositionShaderOffset": "WPT_Default"
          }
        },
        {
          "id": "X",
          "class": "/Script/Engine.MaterialExpressionComponentMask",
          "properties": {
            "R": true,
            "G": false,
            "B": false,
            "A": false
          }
        },
        {
          "id": "Min",
          "class": "/Script/Engine.MaterialExpressionConstant",
          "properties": {
            "R": -50
          }
        },
        {
          "id": "Max",
          "class": "/Script/Engine.MaterialExpressionConstant",
          "properties": {
            "R": 50
          }
        },
        {
          "id": "Smooth",
          "class": "/Script/Engine.MaterialExpressionMaterialFunctionCall",
          "binding": {
            "kind": "MaterialFunction",
            "path": "/Engine/Functions/Engine_MaterialFunctions02/SmoothStep.SmoothStep",
            "assetSha256": "6738a8b58e1f9b0448ac3b2c50f8ee621fb1870a0c2693542d7ea06ec83d6aa5"
          },
          "properties": {}
        },
        {
          "id": "UV",
          "class": "/Script/Engine.MaterialExpressionTextureCoordinate",
          "properties": {
            "UTiling": 1,
            "VTiling": 1
          }
        },
        {
          "id": "Image",
          "class": "/Script/Engine.MaterialExpressionTextureSampleParameter2D",
          "properties": {
            "Texture": "/Engine/EngineResources/Gray.Gray",
            "ParameterName": "SurfaceTexture",
            "SamplerType": "SAMPLERTYPE_Color"
          }
        },
        {
          "id": "Tint",
          "class": "/Script/Engine.MaterialExpressionConstant3Vector",
          "properties": {
            "Constant": [
              0.8,
              0.1,
              0.05,
              1
            ]
          }
        },
        {
          "id": "Color",
          "class": "/Script/Engine.MaterialExpressionMultiply",
          "properties": {}
        }
      ],
      "edges": [
        {
          "from": "Position",
          "output": "0",
          "to": "X",
          "input": "Input"
        },
        {
          "from": "X",
          "output": "0",
          "to": "Smooth",
          "input": "Alpha (S)"
        },
        {
          "from": "Min",
          "output": "0",
          "to": "Smooth",
          "input": "Min (S)"
        },
        {
          "from": "Max",
          "output": "0",
          "to": "Smooth",
          "input": "Max (S)"
        },
        {
          "from": "Smooth",
          "output": "0",
          "to": "Material",
          "input": "OpacityMask"
        },
        {
          "from": "UV",
          "output": "0",
          "to": "Image",
          "input": "Coordinates"
        },
        {
          "from": "Image",
          "output": "0",
          "to": "Color",
          "input": "A"
        },
        {
          "from": "Tint",
          "output": "0",
          "to": "Color",
          "input": "B"
        },
        {
          "from": "Color",
          "output": "0",
          "to": "Material",
          "input": "EmissiveColor"
        }
      ]
    }
  ]
}
```

v2保留同一语义：

```json
{
  "format": "NodeForgeGraph",
  "version": 2,
  "requestId": "ReplaceWithNewRequest",
  "assetType": "Material",
  "assetPath": "/Game/NodeForge/Materials/MResource/MResource",
  "catalogDigest": "5531e81860370f04bd0e79bd4363d766a483eee3e4e59944bee7c2c47b43bd00",
  "settings": {
    "domain": "Surface",
    "blend": "Masked",
    "shading": "Unlit",
    "twoSided": true,
    "opacityMaskClipValue": 0.5,
    "ditheredLodTransition": false,
    "ditherOpacityMask": false,
    "allowNegativeEmissiveColor": false
  },
  "nodes": [
    {
      "id": "Position",
      "class": "/Script/Engine.MaterialExpressionWorldPosition",
      "properties": {
        "WorldPositionShaderOffset": "WPT_Default"
      }
    },
    {
      "id": "X",
      "class": "/Script/Engine.MaterialExpressionComponentMask",
      "properties": {
        "R": true,
        "G": false,
        "B": false,
        "A": false
      }
    },
    {
      "id": "Min",
      "class": "/Script/Engine.MaterialExpressionConstant",
      "properties": {
        "R": -50
      }
    },
    {
      "id": "Max",
      "class": "/Script/Engine.MaterialExpressionConstant",
      "properties": {
        "R": 50
      }
    },
    {
      "id": "Smooth",
      "class": "/Script/Engine.MaterialExpressionMaterialFunctionCall",
      "properties": {
        "MaterialFunction": "/Engine/Functions/Engine_MaterialFunctions02/SmoothStep.SmoothStep",
        "FunctionAssetSha256": "6738a8b58e1f9b0448ac3b2c50f8ee621fb1870a0c2693542d7ea06ec83d6aa5"
      }
    },
    {
      "id": "UV",
      "class": "/Script/Engine.MaterialExpressionTextureCoordinate",
      "properties": {
        "UTiling": 1,
        "VTiling": 1
      }
    },
    {
      "id": "Image",
      "class": "/Script/Engine.MaterialExpressionTextureSampleParameter2D",
      "properties": {
        "Texture": "/Engine/EngineResources/Gray.Gray",
        "ParameterName": "SurfaceTexture",
        "SamplerType": "SAMPLERTYPE_Color"
      }
    },
    {
      "id": "Tint",
      "class": "/Script/Engine.MaterialExpressionConstant3Vector",
      "properties": {
        "Constant": [
          0.8,
          0.1,
          0.05,
          1
        ]
      }
    },
    {
      "id": "Color",
      "class": "/Script/Engine.MaterialExpressionMultiply",
      "properties": {}
    }
  ],
  "edges": [
    {
      "from": "Position",
      "output": "0",
      "to": "X",
      "input": "Input"
    },
    {
      "from": "X",
      "output": "0",
      "to": "Smooth",
      "input": "Alpha (S)"
    },
    {
      "from": "Min",
      "output": "0",
      "to": "Smooth",
      "input": "Min (S)"
    },
    {
      "from": "Max",
      "output": "0",
      "to": "Smooth",
      "input": "Max (S)"
    },
    {
      "from": "Smooth",
      "output": "0",
      "to": "Material",
      "input": "OpacityMask"
    },
    {
      "from": "UV",
      "output": "0",
      "to": "Image",
      "input": "Coordinates"
    },
    {
      "from": "Image",
      "output": "0",
      "to": "Color",
      "input": "A"
    },
    {
      "from": "Tint",
      "output": "0",
      "to": "Color",
      "input": "B"
    },
    {
      "from": "Color",
      "output": "0",
      "to": "Material",
      "input": "EmissiveColor"
    }
  ]
}
```

## 5. 原正式生成、结果与恢复

保存本次完整 JSON UTF-8 原字节；通过 draft_loadFile(arguments.path)或 draft_replace(arguments.text)显式载入，随后 draft_get 取得新修订。对这份准确修订分别以新 callId 调用 graphs_preflight(arguments={})、读原报告，再 graphs_generate(arguments={})。每一步成功才推进，不将查询或检查报告当生成输入。

生成后 calls_get 查询原 callId，report_read读取同一原生成报告。核 inputDigest、目标、来源文件与原生检查、编译/保存/readback；waitingPersistence仍待原 CLI 新 PID Verify，操作者配方见[AiPreparation](Preparation.md)。没有新资产的只读查询/检查不需要新 PID Verify。

pending/unknown、源或报告冲突、目标占用、部分写入时停依赖写入，查原 call/原报告/准确进程；不换 ID/目标重发、不清锁、不强杀。sourceNotReady不等于不存在，sourceMemoryUnproven是已知拒绝；查源状态而不擅自修改原资源。完整返回和边界见[AiApiReference](ApiReference.md)、[结果恢复](ResultsAndRecovery.md)。
