"""One real SDK batch through installed MCP tools; no GUI automation or alternate generator."""
import argparse
from contextlib import AsyncExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import anyio
from mcp import StdioServerParameters, types
from mcp.client import Client

ROOT=Path(__file__).resolve().parents[2]
PLUGIN=Path('X:/UnrealEngine/UE_5.3/Engine/Plugins/Marketplace/NodeForge')
sys.path.insert(0,str(PLUGIN/'Scripts'))
from RunProcessGuard import installation_user_directory


async def main(out,prior=None):
    out.mkdir(parents=True,exist_ok=False)
    project=ROOT/'ValidationProject/Stability1/NFCStable1/NFCStable1.uproject'
    state=project.parent/'Saved/NodeForge'
    inputs=state/'Reports/Stability1/Inputs';inputs.mkdir(parents=True,exist_ok=True)
    def save(path,value):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2);stream.write('\n')
    read=lambda p:json.loads(p.read_text('utf-8-sig'))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    def fixture(path,data):
        # A setup-only connection failure may leave these exact input bytes.
        # Never rewrite them or replay a dispatched business call.
        if path.exists():
            assert path.read_bytes()==data,('Existing fixture changed',str(path))
        else:
            with path.open('xb') as stream:stream.write(data)
    def json_fixture(path,value):
        text=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
        fixture(path,text.replace('\n',os.linesep).encode('utf-8'))
    ocean=inputs/'Ocean.json';fixture(ocean,(ROOT/'Inputs/OceanNaturalV3.json').read_bytes())
    legacy=read(ROOT/'Tests/Valid/MinimalMaterial.json');legacy.update(requestId='StabilityLegacy1',assetPath='/Game/NodeForgeTests/Stability1/MLegacy1')
    json_fixture(inputs/'Legacy.json',legacy)
    examples=(PLUGIN/'Docs/Versions/v1.0.1/Reference/Examples.md').read_text('utf-8')
    blueprint=next(d for d in (json.loads(x) for x in re.findall(r'```json\s*(.*?)```',examples,re.S)) if d.get('assetType')=='Blueprint')
    blueprint.update(requestId='StabilityBlueprint1',assetPath='/Game/NodeForgeTests/Stability1/BBlueprint1')
    json_fixture(inputs/'Blueprint.json',blueprint)
    bad=read(PLUGIN/'Examples/FirstMaterial.json');bad.update(requestId='StabilityBadPin1',assetPath='/Game/NodeForgeTests/Stability1/MRejected1')
    bad['edges'][0]['input']='NotARealInput';json_fixture(inputs/'BadPin.json',bad)
    parameters=StdioServerParameters(command=str(PLUGIN/'Tools/NodeForgeMcp/Runtime/python.exe'),
        args=[str(PLUGIN/'Scripts/NodeForgeMcp.py'),'--config',str(installation_user_directory(PLUGIN)/'Installation.json')],cwd=str(PLUGIN),
        env={k:v for k,v in os.environ.items() if k not in ('NODEFORGE_GITHUB_TOKEN','PYTHONPATH','PYTHONHOME')})
    report={'status':'running','transport':'Real SDK2.3.0 stdio -> installed MCP -> original CLI -> actual editor',
            'guiAutomation':False,'project':str(project),'cases':[],'sdkPeers':[]}
    async with AsyncExitStack() as stack:
        clients=[]
        for i in range(4):
            session=await stack.enter_async_context(Client(parameters,read_timeout_seconds=240,
                client_info=types.Implementation(name='codex-mcp-client',version='NodeForgeStabilityRegression1')))
            clients.append(session)
            result=await session.call_tool('nodeforge_docs_index',{})
            value=result.structured_content or json.loads(result.content[0].text)
            save(out/('Sdk'+str(i+1)+'Identity.json'),value)
            assert not result.is_error and value['status']=='passed' and value['bridgeVersion']=='0.4.2',value
            report['sdkPeers'].append(value['serviceRuntime']['pid'])
        # Reproduce the original capacity pressure: four real SDK instances,
        # automatic presence plus an explicit business connection in the last.
        await anyio.sleep(3)
        session=clients[-1]
        async def call(label,name,args,expected=('passed','connected','finished')):
            save(out/'Requests'/(label+'.json'),{'tool':name,'arguments':args})
            result=await session.call_tool(name,args)
            value=result.structured_content or json.loads(result.content[0].text)
            save(out/'Responses'/(label+'.json'),value)
            if value.get('status') in ('unknown','pending'):
                save(out/'Blocked.json',{'originalRequest':label,'result':value,'noReplay':True})
                raise RuntimeError('Unknown original MCP call; no dependent write or replay')
            assert value.get('status') in expected,(label,value)
            return value
        for page in ['Readme','AiQuickStart','FeatureMap','AiPreparation']:
            await call('Read'+page,'nodeforge_docs_read',{'pageId':page})
        tools=await session.list_tools();assert len(tools.tools)==20
        connection=await call('Connect','nodeforge_connect',{'project':str(project)})
        handle=connection['handle'];identity=connection['identity'];report['identity']=identity
        assert identity['binarySha256']==sha(PLUGIN/'Binaries/Win64/UnrealEditor-NodeForgeEditor.dll')
        await call('Describe','nodeforge_operations_describe',{'handle':handle,'arguments':{}})
        current=await call('State','nodeforge_editor_getState',{'handle':handle,'arguments':{}})
        native=current['nativeSummary']['response']['result']
        assert native['identity']==identity and len(native['clients'])<=2
        report['nativePresenceClients']=len(native['clients'])
        async def revision(label):
            draft=await call(label,'nodeforge_draft_get',{'handle':handle,'arguments':{}})
            return draft['nativeSummary']['response']['result']['draftRevision']
        async def change(label,path,paste=False):
            rev=await revision(label+'Before')
            args={'text':path.read_text('utf-8')} if paste else {'path':str(path)}
            await call(label+'Load','nodeforge_draft_replace' if paste else 'nodeforge_draft_loadFile',
                {'handle':handle,'arguments':args,'callId':label+'Load','expectedDraftRevision':rev})
            return await revision(label+'Loaded')
        def native_report(value):
            path=Path(value['nativeSummary']['response']['result']['result']['nativeReport']['path'])
            assert path.resolve().is_relative_to(state/'Reports') and 'PluginControlSessions' not in path.parts
            return path,read(path)
        saved={}
        for label,path,paste in [('Water',ocean,True),('Legacy',inputs/'Legacy.json',True),('Blueprint',inputs/'Blueprint.json',False)]:
            old_response=prior/'Responses'/(label+'Generate.json') if prior else None
            if prior and (prior/'Requests'/(label+'Generate.json')).is_file() and not old_response.is_file():
                raise RuntimeError('Prior generation has no terminal response; query its original call instead of replaying')
            if old_response and old_response.is_file():
                generated=read(old_response)
                assert generated['status']=='finished' and generated['nativeSummary']['response']['result']['state']=='completed'
                assert generated['nativeSummary']['controlSessionId']==identity['controlSessionId']
                pref=read(prior/'Responses'/(label+'Preflight.json'))
                report.setdefault('reusedTerminalCalls',[]).append(str(old_response))
            else:
                rev=await change(label,path,paste)
                args={'handle':handle,'arguments':{},'callId':label+'Preflight','expectedDraftRevision':rev}
                pref=await call(label+'Preflight','nodeforge_graphs_preflight',args)
                payload=read(path);target=payload['target']['assetPath'] if payload['version']==3 else payload['assetPath']
                assert not (project.parent/'Content'/(target.removeprefix('/Game/')+'.uasset')).exists()
                args['callId']=label+'Generate'
                generated=await call(label+'Generate','nodeforge_graphs_generate',args)
            prefpath,prefdata=native_report(pref)
            assert prefdata['overallStatus']=='succeeded' and prefdata['operationStatus']=='passed'
            payload=read(path);target=payload['target']['assetPath'] if payload['version']==3 else payload['assetPath']
            asset=project.parent/'Content'/(target.removeprefix('/Game/')+'.uasset')
            genpath,gen=native_report(generated)
            assert gen['overallStatus']=='waitingPersistence'
            for stage in ['validation','build','initialReadback','compile','finalReadback','publish','save']:
                assert gen['checks'][stage]['status']=='passed',(label,stage,gen)
            snapshot=Path(generated['nativeSummary']['response']['result']['result']['inputSnapshot'])
            assert snapshot.is_relative_to(state/'Reports') and read(snapshot)==payload
            expected_digest=hashlib.sha256(path.read_text('utf-8').encode('utf-8')).hexdigest() if paste else sha(path)
            assert sha(snapshot)==gen['inputDigest']==expected_digest
            assert asset.is_file() and sha(asset)==gen['fileSha256']
            saved[str(asset)]=sha(asset)
            for field in ['initialReadback','finalReadback','publishedReadback']:
                evidence=gen[field]
                if payload['version']==1:
                    assert evidence['expressionCount']==3 and evidence['edgeCountIncludingOutput']==3
                    assert evidence['firstValue']==payload['nodes'][0]['value'] and evidence['secondValue']==payload['nodes'][1]['value']
                    assert evidence['settings']=='Surface/Opaque/Unlit' and 'all masks match actual output signatures' in evidence['edges']
                else:
                    key='matchesInput' if payload.get('assetType')=='Blueprint' else 'matchesRequest'
                    assert evidence[key] is True,(label,field)
            entry={'case':label,'status':'saved','input':str(snapshot),'inputSha256':sha(snapshot),
                   'originalFixture':str(path),'originalFixtureSha256':sha(path),'inputMethod':'paste' if paste else 'file',
                   'assetPath':target,'assetFile':str(asset),'assetSha256':sha(asset),
                   'preflightReport':str(prefpath),'generationReport':str(genpath),'generationPid':gen['pid'],
                   'persistence':'notRun','runtime':'notRun','visual':'notRun'}
            report['cases'].append(entry);save(out/(label+'Saved.json'),entry)
        # Same occupied draft: both operations must refuse and preserve saved bytes.
        for suffix,tool in [('Preflight','nodeforge_graphs_preflight'),('Generate','nodeforge_graphs_generate')]:
            await call('Occupied'+suffix,tool,{'handle':handle,'arguments':{},'callId':'Occupied'+suffix,
                'expectedDraftRevision':rev},('rejected',))
        rev=await change('BadPin',inputs/'BadPin.json')
        for suffix,tool in [('Preflight','nodeforge_graphs_preflight'),('Generate','nodeforge_graphs_generate')]:
            await call('BadPin'+suffix,tool,{'handle':handle,'arguments':{},'callId':'BadPin'+suffix,
                'expectedDraftRevision':rev},('rejected',))
        assert not (project.parent/'Content/NodeForgeTests/Stability1/MRejected1.uasset').exists()
        assert all(Path(p).is_file() and sha(Path(p))==digest for p,digest in saved.items())
        for i,reader in enumerate(clients[:-1]):
            result=await reader.call_tool('nodeforge_docs_index',{})
            value=result.structured_content or json.loads(result.content[0].text)
            save(out/('Sdk'+str(i+1)+'StillAlive.json'),value)
            assert not result.is_error and value['status']=='passed'
        report.update(status='passed',tools=20,occupiedBothRefused=True,badPinBothRefused=True,savedAssetsUnchanged=True,
                      persistence='notRun',runtime='notRun',visual='notRun',desktopToolTransport='Closed earlier; this batch uses newly started real SDK clients')
        save(out/'Checks.json',report)
        print(json.dumps({'status':report['status'],'sdkPeers':report['sdkPeers'],'presenceClients':report['nativePresenceClients'],
                          'cases':[(r['case'],r['status']) for r in report['cases']]}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True);parser.add_argument('--prior-run');args=parser.parse_args()
    out=Path(args.out).resolve();assert out.is_relative_to(ROOT/'Reports')
    prior=Path(args.prior_run).resolve() if args.prior_run else None
    if prior:assert prior.is_relative_to(ROOT/'Reports') and prior!=out
    anyio.run(main,out,prior)
