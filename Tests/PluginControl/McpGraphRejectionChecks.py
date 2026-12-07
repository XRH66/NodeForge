"""Exercise production receipt admission with real rejected calls and explicit adapter fixtures."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import threading

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
from NodeForgeMcpBridge import Bridge,BridgeError

read=lambda p:json.loads(p.read_text('utf-8-sig'))
sha=lambda data:hashlib.sha256(data).hexdigest()

def main(out):
    out.mkdir(parents=True,exist_ok=False)
    prior=ROOT/'Reports/20261015Stability1/McpNative3'
    summary=read(prior/'Responses/BadPinGenerate.json')['nativeSummary']
    sidecar_path=Path(summary['response']['result']['result']['controlEvidencePath'])
    public=sidecar_path.parent.parent/'SessionPublic.json'
    identity=read(public)
    bridge=object.__new__(Bridge)
    bridge.identity=identity;bridge.project=Path(identity['project'])
    bridge.binary=Path(identity['module']);bridge.report_root=public.parent
    bridge.calls={};bridge.reports={};bridge.metadata_lock=threading.Lock()
    fixtures=public.parent/'AdapterRuleFixtures'/out.name;fixtures.mkdir(parents=True,exist_ok=False)
    rows=[]
    def check(name,value,expected):
        error=None
        try:accepted=len(bridge._register_native(value))==1
        except BridgeError as exception:accepted=False;error=exception.code
        rows.append({'case':name,'passed':accepted==expected,'accepted':accepted,'error':error})
    check('ActualPreflightValidationRejection',read(prior/'Responses/BadPinPreflight.json')['nativeSummary'],True)
    check('ActualGenerateValidationRejection',summary,True)
    source=Path(summary['response']['result']['result']['nativeReport']['path'])
    original=source.read_bytes()
    for name in ['WrongNativeDigest','SaveAttempted','BuildStarted','WrongSnapshotBinding']:
        fixture=copy.deepcopy(summary);payload=fixture['response']['result']['result']
        native=read(source);sidecar=read(sidecar_path)
        if name=='WrongNativeDigest':native['inputDigest']='0'*64
        if name=='SaveAttempted':native['residue']['saveAttempted']=True
        if name=='BuildStarted':native['checks']['build']['status']='passed'
        if name=='WrongSnapshotBinding':sidecar['snapshotDigest']='0'*64
        native_path=fixtures/(name+'Native.json');data=json.dumps(native,ensure_ascii=False).encode('utf-8');native_path.write_bytes(data)
        reference={**payload['nativeReport'],'path':native_path.as_posix(),'sha256':sha(data),'bytes':len(data)}
        sidecar['nativeReport']=reference
        evidence_path=fixtures/(name+'Control.json');data=json.dumps(sidecar,ensure_ascii=False).encode('utf-8');evidence_path.write_bytes(data)
        payload.update(nativeReport=reference,controlEvidencePath=evidence_path.as_posix(),controlEvidenceSha256=sha(data))
        check(name,fixture,False)
    assert source.read_bytes()==original,'Original native report changed'
    (out/'Checks.json').write_text(json.dumps({'qualification':'Adapter-only; real original receipts plus clearly labelled fixtures, no UE business replay','rows':rows},ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(rows,ensure_ascii=False))
    assert all(row['passed'] for row in rows),rows

async def live(out):
    """A fresh real SDK client; rejected input must not poison its next business call."""
    from mcp import StdioServerParameters,types
    from mcp.client import Client
    from RunProcessGuard import installation_user_directory
    plugin=Path('X:/UnrealEngine/UE_5.3/Engine/Plugins/Marketplace/NodeForge')
    project=ROOT/'ValidationProject/Stability1/NFCStable1/NFCStable1.uproject'
    out.mkdir(parents=True,exist_ok=False)
    parameters=StdioServerParameters(command=str(plugin/'Tools/NodeForgeMcp/Runtime/python.exe'),
        args=[str(plugin/'Scripts/NodeForgeMcp.py'),'--config',str(installation_user_directory(plugin)/'Installation.json')],
        cwd=str(plugin),env={k:v for k,v in os.environ.items() if k not in ('NODEFORGE_GITHUB_TOKEN','PYTHONPATH','PYTHONHOME')})
    async with Client(parameters,read_timeout_seconds=60,
            client_info=types.Implementation(name='codex-mcp-client',version='GraphRejectionRegression1')) as client:
        async def call(label,tool,arguments,statuses=('passed','connected','finished')):
            (out/(label+'Request.json')).write_text(json.dumps({'tool':tool,'arguments':arguments},ensure_ascii=False,indent=2),'utf-8')
            result=await client.call_tool(tool,arguments)
            value=result.structured_content or json.loads(result.content[0].text)
            (out/(label+'Response.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2),'utf-8')
            assert value.get('status') in statuses,(label,value)
            assert not value.get('unresolvedCalls'),(label,value)
            return value
        index=await call('Index','nodeforge_docs_index',{})
        assert index['bridgeVersion']=='0.4.2'
        for page in ['Readme','AiQuickStart','FeatureMap','AiPreparation']:
            await call('Read'+page,'nodeforge_docs_read',{'pageId':page})
        connected=await call('Connect','nodeforge_connect',{'project':str(project)})
        handle=connected['handle']
        async def revision(label):
            value=await call(label,'nodeforge_draft_get',{'handle':handle,'arguments':{}})
            return value['nativeSummary']['response']['result']['draftRevision']
        rev=await revision('Before')
        path=project.parent/'Saved/NodeForge/Reports/Stability1/Inputs/BadPin.json'
        await call('Load','nodeforge_draft_loadFile',{'handle':handle,'arguments':{'path':str(path)},'callId':'RejectedInputLoad','expectedDraftRevision':rev})
        rev=await revision('Loaded')
        for label,tool in [('Preflight','nodeforge_graphs_preflight'),('Generate','nodeforge_graphs_generate')]:
            value=await call(label,tool,{'handle':handle,'arguments':{},'callId':'RejectedInput'+label,'expectedDraftRevision':rev},('rejected',))
            ref=value['nativeSummary']['response']['result']['result']['nativeReport']
            native=read(Path(ref['path']))
            assert native['overallStatus']=='rejected' and native['checks']['validation']['status']=='failed'
            assert native['residue']['diskState']=='notWritten' and native['residue']['saveAttempted'] is False
        await call('BusinessAfterRejection','nodeforge_rules_query',{'handle':handle,'arguments':{'assetKind':'Material','query':'Time'},'callId':'RulesAfterRejection','expectedDraftRevision':rev})
        for name in ['Water','Legacy','Blueprint']:
            saved=read(ROOT/'Reports/20261015Stability1/McpNative3'/(name+'Saved.json'))
            assert sha(Path(saved['assetFile']).read_bytes())==saved['assetSha256']
        assert not (project.parent/'Content/NodeForgeTests/Stability1/MRejected1.uasset').exists()
        report={'status':'passed','transport':'Real installed MCP SDK client','identity':connected['identity'],
                'bothOperationsRejected':True,'nextBusinessCallPassed':True,'unresolvedCalls':[],
                'newAssetCreated':False,'threeSavedAssetsUnchanged':True,'guiAutomation':False}
        (out/'Checks.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
        print(json.dumps({k:v for k,v in report.items() if k!='identity'},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--live',action='store_true');args=parser.parse_args()
    out=Path(args.out).resolve();assert out.is_relative_to(ROOT/'Reports')
    if args.live:
        import anyio
        anyio.run(live,out)
    else:main(out)
