param(
    [ValidateSet('install','catalog','detect','repair','remove')][string]$Action='install',
    [ValidateSet('','codex','claude-code','claude-desktop','cursor','deepseek')][string]$Client='',
    [switch]$ConfirmClientWrite,
    [switch]$ConnectCheck,
    [string]$Project,
    [string]$EngineRoot,
    [string]$PluginDirectory,
    [string]$PluginZip,
    [string]$ClientConfig,
    [ValidateSet('mcp-json','codex-toml')][string]$ClientFormat='mcp-json',
    [string]$ServerName='nodeforge'
)
$ErrorActionPreference='Stop'
$taskRoot=Split-Path -Parent $PSScriptRoot
$taskPython=Join-Path $taskRoot 'Tools/NodeForgeMcp/Runtime/python.exe'
$taskArguments=@((Join-Path $PSScriptRoot 'NodeForgeAiInstall.py'),'--action',$Action,'--client-format',$ClientFormat,'--server-name',$ServerName)
if ($Client) { $taskArguments+=@('--client',$Client) }
if ($ConfirmClientWrite) { $taskArguments+='--confirm-client-write' }
if ($ConnectCheck) { $taskArguments+='--connect-check' }
if ($Project) { $taskArguments+=@('--project',$Project) }
if ($EngineRoot) { $taskArguments+=@('--engine-root',$EngineRoot) }
if ($PluginZip) { $taskArguments+=@('--plugin-zip',$PluginZip) }
if ($ClientConfig) { $taskArguments+=@('--client-config',$ClientConfig) }
if ($PluginDirectory) { $taskArguments+=@('--plugin-directory',$PluginDirectory) }
& $taskPython @taskArguments
exit $LASTEXITCODE
