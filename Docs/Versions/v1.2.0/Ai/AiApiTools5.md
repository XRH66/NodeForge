# 正式MCP工具与原结果

NodeForge把受控JSON转换为可编辑UE资产。先调用nodeforge_docs_index，再用nodeforge_docs_read读取Readme、AiQuickStart和FeatureMap，确认bundle/Build/桥/DLL/目录身份。AI一次接入后正常打开已启用插件的工程，再connect；唯一会话自动选择，多个需project/controlSessionId，零会话返回未连接，资料无需UE。只开放契约中的工具，不支持全部UE节点、循环、数组或生产写入。调用完成和资产最终核验不同；waitingPersistence需原CLI新PID Verify。pending/unknown立即停写，查询原calls.get，不换ID重发。开发原理/源码/扩展/发布见DeveloperReadme。


## nodeforge_disconnect

正常释放本客户端一个准确handle的连接和租约，供另一对话重新连接。 前提：本客户端connect返回的当前handle；先核对自己的原调用，无pending/unknown、requiresReview或未退出CLI。 参数：handle: connect返回的当前工程/原生会话opaque handle；关闭重开必须重新connect，旧句柄不能转到其他工程。 效果：复用共享close核心，只释放PID和instance匹配的自有租约并使该handle失效；不停止UE、不结束AI服务、不删原调用或报告。没有force参数。 判据：finished且released/leaseReleased/handleInvalidated=true，recordsPreserved=true；未解决调用返回unknown并保留原handle和租约；他人handle或租约明确拒绝。另一客户端随后显式connect取得自己的新handle。 资料pageId：SessionHandoff, AiResultsAndRecovery。当前版从docs_index确认；unknown/pending停写查原call。

输入schema：

```json
{
  "type": "object",
  "properties": {
    "handle": {
      "type": "string",
      "minLength": 1
    }
  },
  "required": [
    "handle"
  ],
  "additionalProperties": false
}
```

原结果schema：

```json
{
  "type": "object",
  "required": [
    "bridgeVersion",
    "status"
  ],
  "additionalProperties": true,
  "properties": {
    "bridgeVersion": {
      "type": "string",
      "pattern": "^\\d+\\.\\d+\\.\\d+$",
      "description": "Actually loaded bridge release; exact identity is bound by the approved contract and manifest"
    },
    "status": {
      "type": "string",
      "description": "Bridge/CLI state; never replaces native overallStatus or persistence verdict"
    },
    "cliExitCode": {
      "type": "integer"
    },
    "nativeSummary": {
      "type": "object",
      "additionalProperties": true
    },
    "errors": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "code": {
            "type": "string"
          }
        },
        "additionalProperties": true
      }
    },
    "unresolvedCalls": {
      "type": "array",
      "items": {
        "type": "string"
      }
    },
    "reports": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "reportId": {
            "type": "string"
          },
          "sha256": {
            "type": "string"
          },
          "bytes": {
            "type": "integer"
          },
          "overallStatus": {
            "type": "string"
          }
        },
        "additionalProperties": true
      }
    },
    "released": {
      "type": "boolean"
    },
    "leaseReleased": {
      "type": "boolean"
    },
    "handleInvalidated": {
      "type": "boolean"
    },
    "recordsPreserved": {
      "type": "boolean"
    },
    "bridgePid": {
      "type": "integer"
    },
    "identity": {
      "type": "object"
    }
  },
  "allOf": [
    {
      "if": {
        "properties": {
          "status": {
            "const": "finished"
          }
        }
      },
      "then": {
        "required": [
          "released",
          "leaseReleased",
          "handleInvalidated",
          "recordsPreserved",
          "unresolvedCalls"
        ]
      }
    }
  ]
}
```

## nodeforge_calls_releaseCompleted

回收已完成调用的UE内存名额，保留原报告和旧ID防重放。 前提：本客户端handle和新callId；maxCount整数1–128；不传revision；先按原ID收尾pending/unknown和未退出CLI。 参数：handle: connect返回的当前工程/原生会话opaque handle；关闭重开必须重新connect，旧句柄不能转到其他工程。; arguments: 精确操作参数；无参数也必须传空对象。; callId: 首次提交前保存的新调用ID，ASCII字母数字和连字符1–64；查询/恢复用原ID。 效果：满128条仍可进入共享维护入口；业务忙或存在未解决调用拒绝；不删除证据、不改变草稿或资产。 判据：finished/code0，nativeSummary.response.result.result含released、retained、available、capacity、recordsPreserved和archivedCallIds；未知查询原calls.get，不换ID重发。 资料pageId：CallCapacity, SessionHandoff, AiResultsAndRecovery。当前版从docs_index确认；unknown/pending停写查原call。

输入schema：

```json
{
  "type": "object",
  "properties": {
    "handle": {
      "type": "string",
      "pattern": "^[0-9a-f]{32}$"
    },
    "arguments": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "maxCount": {
          "type": "integer",
          "minimum": 1,
          "maximum": 128
        }
      },
      "required": [
        "maxCount"
      ]
    },
    "callId": {
      "type": "string",
      "pattern": "^[A-Za-z0-9-]{1,64}$"
    }
  },
  "required": [
    "handle",
    "arguments",
    "callId"
  ],
  "additionalProperties": false
}
```

原结果schema：

```json
{
  "type": "object",
  "required": [
    "bridgeVersion",
    "status"
  ],
  "additionalProperties": true,
  "properties": {
    "bridgeVersion": {
      "type": "string",
      "pattern": "^\\d+\\.\\d+\\.\\d+$",
      "description": "Actually loaded bridge release; exact identity is bound by the approved contract and manifest"
    },
    "status": {
      "type": "string",
      "description": "Bridge/CLI state; never replaces native overallStatus or persistence verdict"
    },
    "cliExitCode": {
      "type": "integer"
    },
    "nativeSummary": {
      "type": "object",
      "additionalProperties": true
    },
    "errors": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "code": {
            "type": "string"
          }
        },
        "additionalProperties": true
      }
    },
    "unresolvedCalls": {
      "type": "array",
      "items": {
        "type": "string"
      }
    },
    "reports": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "reportId": {
            "type": "string"
          },
          "sha256": {
            "type": "string"
          },
          "bytes": {
            "type": "integer"
          },
          "overallStatus": {
            "type": "string"
          }
        },
        "additionalProperties": true
      }
    }
  }
}
```

