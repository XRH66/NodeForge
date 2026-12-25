"""Install one matching AI addon and current-user client entry; projects start normally."""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
import urllib.parse
import uuid
import zipfile
from pathlib import Path

from RunProcessGuard import installation_path, installation_json, installation_product, load_installation_binding, process_identity, installation_user_directory, read_ai_installation, load_ai_installation
from PrepareNodeForgeInstallation import selected_project_closed, replace_exact, encoded

ROOT = Path(__file__).resolve().parents[1]


def _default_client_path(env_var, relative):
    base = os.environ.get(env_var)
    if not base:
        return None
    return (Path(base) / relative).as_posix()


def client_catalog():
    """Known MCP client configuration catalog; verified status strictly reflects local test evidence."""
    return {
        'codex': {
            'id': 'codex',
            'displayName': 'OpenAI Codex',
            'format': 'codex-toml',
            'section': 'mcp_servers',
            'defaultConfigPath': _default_client_path('USERPROFILE', '.codex/config.toml'),
            'verificationStatus': 'verified',
            'verificationBasis': 'Local Windows ~/.codex/config.toml schema and live Codex MCP runs verified.',
            'notes': 'Windows 全局配置位于 %USERPROFILE%\\.codex\\config.toml，使用 [mcp_servers.<name>] 表。',
        },
        'claude-code': {
            'id': 'claude-code',
            'displayName': 'Claude Code',
            'format': 'mcp-json',
            'section': 'mcpServers',
            'defaultConfigPath': _default_client_path('USERPROFILE', '.claude.json'),
            'verificationStatus': 'verified',
            'verificationBasis': 'Official Windows ~/.claude.json user-scope path, local schema and live claude-code MCP handshake verified.',
            'notes': 'Windows 用户级配置位于 %USERPROFILE%\\.claude.json（项目级可通过 --client-config 指定 .mcp.json）。',
        },
        'claude-desktop': {
            'id': 'claude-desktop',
            'displayName': 'Claude Desktop',
            'format': 'mcp-json',
            'section': 'mcpServers',
            'defaultConfigPath': _default_client_path('APPDATA', 'Claude/claude_desktop_config.json'),
            'verificationStatus': 'candidate',
            'verificationBasis': 'Official Windows standard path documented; not installed on local verification machine.',
            'notes': '标准安装位于 %APPDATA%\\Claude\\claude_desktop_config.json（Microsoft Store 版请显式传 --client-config）。',
        },
        'cursor': {
            'id': 'cursor',
            'displayName': 'Cursor',
            'format': 'mcp-json',
            'section': 'mcpServers',
            'defaultConfigPath': _default_client_path('USERPROFILE', '.cursor/mcp.json'),
            'verificationStatus': 'candidate',
            'verificationBasis': 'Official Windows global ~/.cursor/mcp.json path documented; not installed on local verification machine.',
            'notes': 'Windows 全局配置位于 %USERPROFILE%\\.cursor\\mcp.json（项目级可传 --client-config 指向 .cursor/mcp.json）。',
        },
        'deepseek': {
            'id': 'deepseek',
            'displayName': 'DeepSeek Harness',
            'format': 'mcp-json',
            'section': 'mcpServers',
            'defaultConfigPath': None,
            'verificationStatus': 'candidate',
            'verificationBasis': 'Live deepseek-harness MCP handshake verified; config file path depends on local harness setup.',
            'notes': '请通过 --client-config 显式指定 DeepSeek Harness 的 MCP JSON 配置文件路径。',
        },
    }


def _redact_entry(entry):
    if not isinstance(entry, dict):
        return None
    out = {}
    for key, value in entry.items():
        if key.lower() == 'env' and isinstance(value, dict):
            out[key] = {k: '<redacted>' for k in value}
        else:
            out[key] = value
    return out


def expected_client_entry(kind, command):
    entry = {'command': command['command'], 'args': command['args']}
    if kind == 'codex-toml':
        entry.update(cwd=command['cwd'], startup_timeout_sec=30, tool_timeout_sec=200)
    else:
        entry['cwd'] = command['cwd']
    return entry


def is_owned_nodeforge_entry(entry):
    """Recognize entries that provably point to a NodeForge MCP launcher, never arbitrary commands."""
    if owned_legacy_client(entry):
        return True
    if not isinstance(entry, dict):
        return False
    allowed = {'command', 'args', 'cwd', 'startup_timeout_sec', 'tool_timeout_sec', 'type'}
    if not {'command', 'args'} <= set(entry) <= allowed:
        return False
    cmd = entry.get('command')
    args = entry.get('args')
    if not isinstance(cmd, str) or not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        return False
    try:
        cmd_norm = cmd.replace('\\', '/').lower()
        arg0_norm = args[0].replace('\\', '/').lower()
    except AttributeError:
        return False
    if not cmd_norm.endswith('/tools/nodeforgemcp/runtime/python.exe'):
        return False
    return (
        arg0_norm.endswith('/scripts/nodeforgeailaunch.py')
        or arg0_norm.endswith('/scripts/nodeforgemcp.py')
    )


def _toml_section_span(text, name):
    pattern = re.compile(
        r'(?m)^\[mcp_servers\.' + re.escape(name) + r'\]\s*\r?\n(?P<body>(?:(?!^\[).*(?:\r?\n|$))*)',
    )
    return pattern.search(text)


def _format_toml_section(name, entry):
    return '[mcp_servers.' + name + ']\n' + '\n'.join(
        key + ' = ' + json.dumps(value, ensure_ascii=False) for key, value in entry.items()
    ) + '\n'


def inspect_client_config(path, kind, name, command):
    """Read-only inspection of one client configuration file; never writes or guesses unknown conflicts."""
    expected = expected_client_entry(kind, command)
    if not name or not all(c.isalnum() or c in '-_' for c in name) or len(name) > 64:
        raise ValueError('clientNameInvalid')
    if path is None:
        return {
            'status': 'pathRequired',
            'configPath': None,
            'configExists': False,
            'format': kind,
            'serverName': name,
            'detail': '未提供配置文件路径，请通过 --client-config 显式指定。',
            'currentEntry': None,
            'expectedEntry': expected,
        }
    resolved = installation_path(path)
    if not resolved.exists():
        return {
            'status': 'missing',
            'configPath': resolved.as_posix(),
            'configExists': False,
            'format': kind,
            'serverName': name,
            'detail': '配置文件尚不存在；确认写入后将创建并登记 NodeForge MCP 条目。',
            'currentEntry': None,
            'expectedEntry': expected,
        }
    raw = resolved.read_bytes()
    if len(raw) > 1048576:
        return {
            'status': 'invalid',
            'configPath': resolved.as_posix(),
            'configExists': True,
            'format': kind,
            'serverName': name,
            'detail': '配置文件超过 1 MiB 安全上限，已跳过修改。',
            'currentEntry': None,
            'expectedEntry': expected,
        }
    try:
        if kind == 'codex-toml':
            data = tomllib.loads(raw.decode('utf-8-sig'))
            servers = data.get('mcp_servers', {})
            if servers is None:
                servers = {}
            if not isinstance(servers, dict):
                raise ValueError('mcp_servers is not a table')
        else:
            data = installation_json(resolved, 1048576)
            servers = data.get('mcpServers', {})
            if servers is None:
                servers = {}
            if not isinstance(servers, dict):
                raise ValueError('mcpServers is not an object')
    except (ValueError, OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        return {
            'status': 'invalid',
            'configPath': resolved.as_posix(),
            'configExists': True,
            'format': kind,
            'serverName': name,
            'detail': '配置文件解析失败，原文件已保留：' + str(error),
            'currentEntry': None,
            'expectedEntry': expected,
        }
    current = servers.get(name)
    if current is None:
        return {
            'status': 'missing',
            'configPath': resolved.as_posix(),
            'configExists': True,
            'format': kind,
            'serverName': name,
            'detail': f'配置文件存在，但未登记 {name} 条目。',
            'currentEntry': None,
            'expectedEntry': expected,
        }
    # Normalize JSON entry comparison allowing optional cwd parity for legacy json entries
    if current == expected:
        return {
            'status': 'matched',
            'configPath': resolved.as_posix(),
            'configExists': True,
            'format': kind,
            'serverName': name,
            'detail': '已配置且与当前 NodeForge 安装完全一致。',
            'currentEntry': _redact_entry(current),
            'expectedEntry': expected,
        }
    if is_owned_nodeforge_entry(current):
        return {
            'status': 'outdated',
            'configPath': resolved.as_posix(),
            'configExists': True,
            'format': kind,
            'serverName': name,
            'detail': '检测到旧版或路径不一致的 NodeForge 条目，可执行 repair 更新。',
            'currentEntry': _redact_entry(current),
            'expectedEntry': expected,
        }
    return {
        'status': 'conflict',
        'configPath': resolved.as_posix(),
        'configExists': True,
        'format': kind,
        'serverName': name,
        'detail': f'检测到同名未知条目 {name}（非 NodeForge 归属），为保护现有配置拒绝覆盖或删除。',
        'currentEntry': _redact_entry(current),
        'expectedEntry': expected,
    }


def client_remove_plan(path, kind, name):
    """Build an atomic removal plan for a provably owned NodeForge client entry."""
    path = installation_path(path)
    if not name or not all(c.isalnum() or c in '-_' for c in name) or len(name) > 64:
        raise ValueError('clientNameInvalid')
    if not path.exists():
        return path, None, None, False
    before = path.read_bytes()
    if len(before) > 1048576:
        raise ValueError('clientConfigTooLarge')
    if kind == 'codex-toml':
        text = before.decode('utf-8-sig')
        data = tomllib.loads(text)
        servers = data.get('mcp_servers', {})
        if not isinstance(servers, dict) or name not in servers:
            return path, before, before, False
        old = servers[name]
        if not is_owned_nodeforge_entry(old):
            raise ValueError('clientEntryConflict: refusing to remove unknown registration')
        span = _toml_section_span(text, name)
        if span is None:
            raise ValueError('clientRemovalNeedsExplicitReview: nonstandard owned table preserved')
        start, end = span.start(), span.end()
        if end == len(text) or text[end:end + 1] in ('\n', '\r'):
            if start >= 2 and text[start - 2:start] == '\r\n':
                start -= 2
            elif start >= 1 and text[start - 1] == '\n':
                start -= 1
        after_text = text[:start] + text[end:]
        after = after_text.encode('utf-8')
        parsed_after = tomllib.loads(after.decode('utf-8'))
        expected_servers = {k: v for k, v in servers.items() if k != name}
        actual_servers = parsed_after.get('mcp_servers', {})
        if actual_servers != expected_servers:
            raise ValueError('clientRemovalInvalid: preserved original file')
        return path, before, after, True
    data = installation_json(path, 1048576)
    servers = data.get('mcpServers')
    if not isinstance(servers, dict) or name not in servers:
        return path, before, before, False
    if not is_owned_nodeforge_entry(servers[name]):
        raise ValueError('clientEntryConflict: refusing to remove unknown registration')
    del servers[name]
    after = encoded(data)
    return path, before, after, True


def child_environment():
    return {key: value for key, value in os.environ.items() if key != 'NODEFORGE_GITHUB_TOKEN'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def closed_idle_session(index):
    """Admit an exited, never-used session without deleting its evidence or locks."""
    identity = installation_json(index)
    descriptor = installation_path(identity['sessionFile'])
    if not descriptor.exists():
        return None
    observation = process_identity(identity['pid'])
    if observation.get('state') not in ('absent', 'exited'):
        raise ValueError('previousSessionUnresolved: inspect original process')
    project = installation_path(identity['project'])
    session = identity['controlSessionId']
    state = project.parent / 'Saved/NodeForge'
    report = installation_path(identity['reportRoot'])
    if (index.name != session + '.json'
            or descriptor != state / 'Reports/PluginControlSessions' / session / 'Session.json'
            or not report.is_relative_to(state / 'Reports/PluginControlStageTwo')
            or installation_json(report / 'SessionPublic.json') != identity):
        raise ValueError('previousSessionUnresolved: original identity mismatch')
    # A stopped process is not proof that an issued write completed. Only an
    # idle session with no native journal, bridge calls or retained CLI qualifies.
    for directory in ('Calls', 'Bridge/Calls', 'Bridge/LiveCli'):
        if any((report / directory).glob('*.json')):
            raise ValueError('previousSessionUnresolved: inspect original call and report')
    return {'sessionIndex':str(index), 'sessionIndexSha256':digest(index),
            'descriptorSha256':digest(descriptor), 'process':observation,
            'nativeAndBridgeCallCount':0, 'originalEvidencePreserved':True}


def product_project(value):
    path = installation_path(value)
    if path.is_dir():
        projects = list(path.glob('*.uproject'))
        if len(projects) != 1:
            raise ValueError('projectAmbiguous: specify one uproject; no project selected automatically')
        path = projects[0]
    if path.suffix != '.uproject' or not path.is_file():
        raise ValueError('projectMissing: an existing UE project is required')
    return path


def product_engine(project, explicit):
    if explicit:
        return installation_path(explicit)
    binding = project.parent / 'Config/NodeForgeInstallation.json'
    if binding.is_file():
        return installation_path(installation_json(binding)['engineRoot'])
    import winreg
    association = installation_json(project).get('EngineAssociation')
    candidates = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\EpicGames\\Unreal Engine\\' + str(association)) as key:
            candidates.append(winreg.QueryValueEx(key, 'InstalledDirectory')[0])
    except FileNotFoundError:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'SOFTWARE\Epic Games\Unreal Engine\Builds') as key:
            candidates.append(winreg.QueryValueEx(key, str(association))[0])
    except FileNotFoundError:
        pass
    candidates = list(dict.fromkeys(candidates))
    if len(candidates) != 1:
        raise ValueError('engineAmbiguous: exact engine root required')
    return installation_path(candidates[0])


def package():
    manifest = installation_json(ROOT / 'AiPackageManifest.json', 4 * 1048576)
    if os.name != 'nt' or platform.machine().lower() not in ('amd64', 'x86_64'):
        raise ValueError('platformUnsupported: Windows x64 required')
    paths = set()
    for row in manifest['files']:
        path = installation_path(ROOT / row['path'])
        if not path.is_relative_to(ROOT) or row['path'].casefold() in paths:
            raise ValueError('packagePathInvalid')
        paths.add(row['path'].casefold())
        if not path.is_file() or path.stat().st_size != row['bytes'] or digest(path) != row['sha256']:
            raise ValueError('packageHashMismatch: ' + row['path'])
    if 'Scripts/NodeForgeAiInstall.py'.casefold() not in paths:
        raise ValueError('packageInstallerMissing')
    return manifest


def invoke(root, arguments):
    interpreter = root / 'Tools/NodeForgeMcp/Runtime/python.exe'
    child = subprocess.run([str(interpreter), str(root / 'Scripts/PrepareNodeForgeInstallation.py'), *arguments],
        cwd=root, capture_output=True, text=True, encoding='utf-8', timeout=45,
        creationflags=subprocess.CREATE_NO_WINDOW, env=child_environment())
    value = json.loads(child.stdout)
    if child.returncode or value['status'] != 'passed':
        raise ValueError('installationValidationFailed: ' + json.dumps(value, ensure_ascii=False))
    return value


def owned_legacy_client(entry):
    """Identify the shipped v0.1.0 entry from actual installed metadata, never its name."""
    try:
        if not isinstance(entry, dict) or not {'command','args'} <= set(entry) <= {'command','args','cwd','startup_timeout_sec','tool_timeout_sec'}:
            return False
        executable = installation_path(entry['command'])
        old_root = executable.parents[3]
        if executable != old_root / 'Tools/NodeForgeMcp/Runtime/python.exe' or not executable.is_file(): return False
        if entry['args'] != [str(old_root / 'Scripts/NodeForgeAiLaunch.py')]: return False
        if 'cwd' in entry and installation_path(entry['cwd']) != old_root: return False
        state = installation_json(old_root / 'Tools/NodeForgeMcp/ClientState.json')
        if set(state) != {'format','config'} or state['format'] != 'NodeForgeAiClientState1': return False
        path = installation_path(state['config'])
        if not path.is_relative_to(old_root / 'Reports/PluginControlStageTwo'): return False
        config = installation_json(path)
        project = installation_path(config['project'])
        binding = installation_json(project.parent / 'Config/NodeForgeInstallation.json')
        if binding.get('format') != 'NodeForgeInstallationBinding' or binding.get('version') != 1: return False
        _, _, _, _, product = installation_product(old_root, binding['engineRoot'])
        if (installation_json(old_root / 'NodeForge.uplugin').get('VersionName') != '0.1.0'
                or installation_path(config['pluginDirectory']) != old_root
                or config['binarySha256'] != product['binarySha256']
                or installation_path(binding['pluginDirectory']) != old_root
                or binding['binarySha256'] != product['binarySha256']): return False
        contract_path = old_root / 'Tools/NodeForgeMcp/ToolContract.json'
        contract = installation_json(contract_path, 1048576)
        docs = installation_path(old_root / contract['docsManifest'])
        if (not docs.is_relative_to(old_root / 'Docs/Versions')
                or digest(contract_path) != config['toolContractSha256']
                or digest(docs) != config['docsManifestSha256']): return False
        selected_project_closed(project)
        public = path.parent / 'SessionPublic.json'
        if public.exists() and Path(installation_json(public)['sessionFile']).exists():
            raise ValueError('previousSessionUnresolved: original registration preserved')
        return True
    except (ValueError, OSError, KeyError, IndexError, TypeError):
        return False


def client_plan(path, kind, name, command):
    path = installation_path(path)
    before = path.read_bytes() if path.exists() else None
    if before is not None and len(before) > 1048576:
        raise ValueError('clientConfigTooLarge')
    if not name or not all(c.isalnum() or c in '-_' for c in name) or len(name) > 64:
        raise ValueError('clientNameInvalid')
    entry = expected_client_entry(kind, command)
    if kind == 'codex-toml':
        text = before.decode('utf-8-sig') if before else ''
        data = tomllib.loads(text)
        old = data.get('mcp_servers', {}).get(name)
        if old is not None:
            if old != entry:
                if not is_owned_nodeforge_entry(old): raise ValueError('clientEntryConflict: unknown registration preserved')
                section = _toml_section_span(text, name)
                if section is None: raise ValueError('clientMigrationNeedsExplicitReview')
                replacement = _format_toml_section(name, entry)
                after = (text[:section.start()] + replacement + text[section.end():]).encode('utf-8')
                expected = {**data, 'mcp_servers': {**data['mcp_servers'], name: entry}}
                if tomllib.loads(after.decode('utf-8')) != expected: raise ValueError('clientMigrationInvalid')
                return path, before, after, entry
            else: return path, before, before, entry
        prefix = '' if (not text or text.endswith('\n')) else '\n'
        sep = '\n' if text.strip() else ''
        section = prefix + sep + _format_toml_section(name, entry)
        after = (text + section).encode('utf-8')
        if tomllib.loads(after.decode('utf-8'))['mcp_servers'][name] != entry:
            raise ValueError('clientConfigInvalid')
    else:
        data = installation_json(path, 1048576) if before else {}
        servers = data.setdefault('mcpServers', {})
        if not isinstance(servers, dict):
            raise ValueError('clientConfigInvalid')
        if name in servers:
            if servers[name] != entry:
                if not is_owned_nodeforge_entry(servers[name]): raise ValueError('clientEntryConflict: unknown registration preserved')
            else: return path, before, before, entry
        servers[name] = entry
        after = encoded(data)
    return path, before, after, entry


def selected_installation_closed(engine):
    from NodeForgeControl import engine_processes, command_arguments
    for item in engine_processes():
        arguments = command_arguments(item.get('CommandLine') or '')
        if not arguments:
            raise ValueError('editorProcessUnknown: no files replaced')
        executable = installation_path(arguments[0])
        if executable.is_relative_to(engine / 'Engine/Binaries'):
            raise ValueError('installationInUse: normally close editors using this engine before installing')


def install_verified(args, manifest, project, engine, target):
    previous = None
    if args.resume_receipt or args.upgrade_receipt:
        from NodeForgeEditorTransport import Windows, strict_json
        original = installation_path(args.resume_receipt or args.upgrade_receipt)
        scope = installation_user_directory(target) / 'InstallReceipts'
        if not original.is_relative_to(scope): raise ValueError('resumeReceiptScope')
        previous = strict_json(Windows().bounded_public_file(original, 4 * 1048576, require_user_owner=True))
        if (previous.get('format') != 'NodeForgeAiInstallReceipt1'
                or previous.get('status') != ('installed' if args.upgrade_receipt else 'failed')
                or previous.get('aiVersion') != manifest['aiVersion']
                or installation_path(previous['pluginDirectory']) != target
                or installation_path(previous['engineRoot']) != engine):
            raise ValueError('resumeReceiptIdentity')
        # A receipt can contain more than one committed write to one file.
        # The last committed fingerprint is the current state; earlier entries
        # remain the ordered audit history, not contradictory final assertions.
        for row in {w['path']:w for w in previous['completedWrites']}.values():
            if 'sha256' in row:
                path = installation_path(row['path'])
                user_config = installation_user_directory(target) / 'Installation.json'
                if (not (path.is_relative_to(target) or path == user_config)
                        or not path.is_file() or digest(path) != row['sha256']):
                    raise ValueError('resumePartialFileChanged: original receipt preserved')
        receipt_dir = original.parent
        receipt_path = receipt_dir / ('ReceiptResume' + uuid.uuid4().hex + '.json')
    else:
        receipt_dir = installation_user_directory(target) / 'InstallReceipts' / uuid.uuid4().hex
        receipt_dir.mkdir(parents=True, exist_ok=False)
        receipt_path = receipt_dir / 'Receipt.json'
    receipt = {'format': 'NodeForgeAiInstallReceipt1', 'aiVersion': manifest['aiVersion'],
        'project': str(project) if project else None, 'pluginDirectory': str(target), 'engineRoot': str(engine),
        'status': 'preparing', 'completedWrites': [], 'requiresReview': False}
    if previous:
        receipt.update(resumes=str(original), originalReceiptSha256=digest(original),
            completedWrites=list(previous['completedWrites']))
    def save():
        receipt_path.write_bytes(encoded(receipt))
    save()
    try:
        if not target.exists():
            plugin_zip = installation_path(args.plugin_zip) if args.plugin_zip else receipt_dir / manifest['pluginAsset']['name']
            if not args.plugin_zip:
                request = urllib.request.Request(manifest['pluginAsset']['url'])
                # Private repositories require an explicit token in the process environment.
                token = os.environ.get('NODEFORGE_GITHUB_TOKEN')
                if token:
                    request = urllib.request.Request(manifest['pluginAsset']['apiUrl'],
                        headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/octet-stream'})
                opener = urllib.request.build_opener(SafeRedirect())
                with opener.open(request, timeout=45) as stream, plugin_zip.open('xb') as out:
                    shutil.copyfileobj(stream, out)
            if digest(plugin_zip) != manifest['pluginAsset']['sha256']:
                raise ValueError('pluginArchiveHashMismatch')
            extracted = receipt_dir / 'PluginExtract'
            extracted.mkdir()
            with zipfile.ZipFile(plugin_zip) as archive:
                seen = set()
                for item in archive.infolist():
                    destination = installation_path(extracted / item.filename)
                    if (not destination.is_relative_to(extracted) or item.filename.casefold() in seen
                            or item.filename.endswith('/') or item.external_attr >> 16 & 0o170000 == 0o120000):
                        raise ValueError('pluginArchivePathInvalid')
                    seen.add(item.filename.casefold())
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with destination.open('xb') as out:
                        out.write(archive.read(item))
            stage = extracted / 'NodeForge'
            installation_product(stage, engine)
            target.parent.mkdir(parents=True, exist_ok=True)
            selected_project_closed(project) if project else selected_installation_closed(engine)
            # User receipts can be on a different volume from the engine.
            # Copy exact verified bytes into a new same-volume staging directory,
            # then atomically publish it without replacing an existing plugin.
            pending_root = installation_path(target.parent / ('NodeForgeInstallPending' + uuid.uuid4().hex))
            pending_root.mkdir(exist_ok=False)
            pending = pending_root / 'NodeForge'
            receipt['completedWrites'].append({'kind':'pluginStagingDirectory', 'path':str(pending_root)})
            save()
            shutil.copytree(stage, pending)
            for source in stage.rglob('*'):
                if source.is_file() and digest(source) != digest(pending / source.relative_to(stage)):
                    raise ValueError('pluginStagingHashMismatch')
            installation_product(pending, engine)
            selected_project_closed(project) if project else selected_installation_closed(engine)
            if target.exists(): raise ValueError('pluginTargetOccupied: staging preserved for review')
            os.rename(pending, target)
            pending_root.rmdir()  # Exact owned, empty same-volume staging container only.
            receipt['completedWrites'].append({'kind': 'pluginInstalled', 'path': str(target)})
            save()
        _, _, _, _, product = installation_product(target, engine)
        if product['binarySha256'] != manifest['binarySha256'] or product != manifest['installationManifest']:
            raise ValueError('coreVersionMismatch: plugin and AI package versions must match')
        planned = []
        revised = []
        for row in manifest['files']:
            relative = row['path']
            source, destination = ROOT / relative, installation_path(target / relative)
            if destination.exists():
                if not destination.is_file() or digest(destination) != row['sha256']:
                    owned = previous and next((w for w in previous['completedWrites']
                        if w.get('path') == str(destination) and w.get('sha256') == digest(destination)), None)
                    if not owned: raise ValueError('addonFileConflict: ' + relative)
                    revised.append((source, destination, row, owned['sha256']))
            else:
                planned.append((source, destination, row))
        binding_path = project.parent / 'Config/NodeForgeInstallation.json' if project else None
        if binding_path and binding_path.exists():
            load_installation_binding(project, target, target)
        command = {'command': str(target / 'Tools/NodeForgeMcp/Runtime/python.exe'),
            'args': [str(target / 'Scripts/NodeForgeAiLaunch.py')], 'cwd': str(target)}
        if args.client_config:
            client_plan(args.client_config, args.client_format, args.server_name, command)
        selected_installation_closed(engine)
        for source, destination, row, before_sha in revised:
            replace_exact(destination, before_sha, source.read_bytes())
            receipt['completedWrites'] = [w for w in receipt['completedWrites'] if w.get('path') != str(destination)]
            receipt['completedWrites'].append({'path':str(destination), 'sha256':row['sha256'], 'beforeSha256':before_sha})
            save()
        for source, destination, row in planned:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open('xb') as out:
                out.write(source.read_bytes())
            receipt['completedWrites'].append({'path': str(destination), 'sha256': row['sha256']})
            save()
        installed_manifest = target / 'AiPackageManifest.json'
        manifest_bytes = (ROOT / 'AiPackageManifest.json').read_bytes()
        if installed_manifest.exists() and installed_manifest.read_bytes() != manifest_bytes:
            recorded = previous and next((w for w in previous['completedWrites']
                if w.get('path') == str(installed_manifest) and w.get('sha256') == digest(installed_manifest)), None)
            if not recorded: raise ValueError('addonManifestConflict: require exact owned upgrade receipt')
            replace_exact(installed_manifest, recorded['sha256'], manifest_bytes)
        elif not installed_manifest.exists():
            replace_exact(installed_manifest, None, manifest_bytes)
        receipt['completedWrites'] = [w for w in receipt['completedWrites'] if w.get('path') != str(installed_manifest)]
        receipt['completedWrites'].append({'path':str(installed_manifest), 'sha256':digest(installed_manifest)})
        save()
        if binding_path and not binding_path.exists():
            receipt['binding'] = invoke(target, ['--action', 'bind', '--installation-root', str(target),
                '--project', str(project), '--engine-root', str(engine), '--read-root', '/Game/NodeForge',
                '--read-root', '/Engine/EngineResources', '--read-root', '/Engine/Functions/Engine_MaterialFunctions02'])
            save()
        contract_path = target / 'Tools/NodeForgeMcp/ToolContract.json'
        contract = installation_json(contract_path, 1048576)
        docs_path = installation_path(target / contract['docsManifest'])
        if not docs_path.is_relative_to(target / 'Docs/Versions'):
            raise ValueError('documentationScopeInvalid')
        config = installation_user_directory(target) / 'Installation.json'
        desired = {'format':'NodeForgeAiInstallation1', 'version':1, 'enabled':True,
            'pluginDirectory':target.as_posix(), 'engineRoot':engine.as_posix(),
            'binarySha256':product['binarySha256'], 'bundleId':contract['bundleId'],
            'toolContractSha256':digest(contract_path), 'docsManifestSha256':digest(docs_path)}
        if config.exists():
            current = read_ai_installation(config, target)
            if current != desired:
                # Only a prior, completed product receipt owns this exact old state.
                # Unknown entries, residual credentials and partial writes stop activation.
                prior = list((config.parent / 'InstallReceipts').glob('*/Receipt*.json'))
                if len(prior) > 128: raise ValueError('installationReceiptLimit')
                # Exact resumed partial writes were verified above against their
                # owner-protected receipt. They also own an activation written
                # before a discovery failure, even without a completed install.
                owned_fingerprints = {digest(config)}
                if current['enabled'] is False:
                    # Disabling an installed product changes only its explicit
                    # enabled bit. A completed receipt must still prove every
                    # installation identity field; unknown configurations remain rejected.
                    owned_fingerprints.add(hashlib.sha256(encoded({**current, 'enabled': True})).hexdigest())
                owned = bool(previous and any(w.get('path') == str(config)
                    and w.get('sha256') == digest(config) for w in previous['completedWrites'])) or any(r.get('status') == 'installed' and r.get('requiresReview') is False
                    and any(w.get('path') == str(config) and w.get('sha256') in owned_fingerprints
                            for w in r.get('completedWrites', []))
                    for r in (installation_json(p, 4 * 1048576) for p in prior))
                if not owned or current['engineRoot'] != engine.as_posix():
                    raise ValueError('aiInstallationUpgradeUnknown: original state preserved')
                indexes = list((config.parent / 'Sessions').glob('*.json'))
                if len(indexes) > 128: raise ValueError('sessionDiscoveryLimit')
                receipt['closedIdleSessions'] = [v for p in indexes if (v := closed_idle_session(p)) is not None]
                receipt['previousInstallation'] = current
                receipt['previousInstallationSha256'] = digest(config)
                save()
                replace_exact(config, receipt['previousInstallationSha256'], encoded(desired))
                receipt['completedWrites'].append({'path':str(config), 'sha256':digest(config), 'kind':'installationUpgraded'})
                save()
        else:
            replace_exact(config, None, encoded(desired))
            receipt['completedWrites'].append({'path':str(config), 'sha256':digest(config)})
            save()
        if args.client_config:
            path, before, after, entry = client_plan(args.client_config, args.client_format, args.server_name, command)
            if before != after:
                replace_exact(path, hashlib.sha256(before).hexdigest() if before is not None else None, after)
            receipt['client'] = {'path': str(path), 'format': args.client_format, 'name': args.server_name,
                'entry': entry, 'changed': before != after, 'afterSha256': digest(path),
                'beforeSha256':hashlib.sha256(before).hexdigest() if before is not None else None}
            save()
        checked = subprocess.run([command['command'], str(target / 'Scripts/NodeForgeAiCheck.py'),
            '--config', str(config)], cwd=target, capture_output=True, text=True, encoding='utf-8',
            timeout=45, creationflags=subprocess.CREATE_NO_WINDOW, env=child_environment())
        if checked.returncode:
            raise ValueError('stdioDiscoveryFailed: ' + checked.stderr[-1000:] + checked.stdout[-1000:])
        receipt.update(status='installed', requiresReview=False, config=str(config), mcp=command,
            connectionCheck=json.loads(checked.stdout), ueStarted=False,
            nextAction='Open any enabled project normally; confirm first-use binding if needed, then nodeforge_connect selects an exact session.')
        save()
        return {'status':receipt['status'], 'aiVersion':manifest['aiVersion'],
            'project':str(project) if project else None, 'pluginDirectory':str(target),
            'receipt':str(receipt_path), 'config':str(config), 'mcp':command,
            'clientConfigured':bool(args.client_config), 'discovery':receipt['connectionCheck'], 'ueStarted':False}
    except BaseException as error:
        receipt.update(status='failed', errorType=type(error).__name__, message=str(error),
            requiresReview=bool(receipt['completedWrites'] or receipt.get('binding') or receipt.get('client')))
        save()
        error.install_receipt = str(receipt_path)
        raise


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        result = super().redirect_request(request, response, code, message, headers, new_url)
        if result is not None and urllib.parse.urlparse(request.full_url).netloc != urllib.parse.urlparse(new_url).netloc:
            result.remove_header('Authorization')
        return result


def _run_ai_check(target, config, connect=False):
    python_exe = target / 'Tools/NodeForgeMcp/Runtime/python.exe'
    cmd = [str(python_exe), str(target / 'Scripts/NodeForgeAiCheck.py'), '--config', str(config)]
    if connect:
        cmd.append('--connect')
    checked = subprocess.run(
        cmd,
        cwd=target,
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW,
        env=child_environment(),
    )
    payload = None
    if checked.stdout.strip():
        try:
            payload = json.loads(checked.stdout.strip().splitlines()[-1])
        except ValueError:
            payload = None
    return checked.returncode, payload, checked.stderr[-1000:]


def _resolve_installed_target(args):
    if args.plugin_directory:
        target = installation_path(args.plugin_directory)
    elif (ROOT / 'InstallationManifest.json').is_file() and (ROOT / 'Scripts/NodeForgeAiLaunch.py').is_file():
        target = ROOT
    elif args.engine_root:
        engine = installation_path(args.engine_root)
        target = engine / 'Engine/Plugins/Marketplace/NodeForge'
    else:
        raise ValueError('pluginDirectoryRequired: pass --plugin-directory or --engine-root')
    if not (target / 'Tools/NodeForgeMcp/Runtime/python.exe').is_file() or not (target / 'Scripts/NodeForgeAiLaunch.py').is_file():
        raise ValueError('installedAiAddonMissing: install AI addon files into plugin directory first')
    return target


def _target_command(target):
    return {
        'command': str(target / 'Tools/NodeForgeMcp/Runtime/python.exe'),
        'args': [str(target / 'Scripts/NodeForgeAiLaunch.py')],
        'cwd': str(target),
    }


def _resolve_client_target(args):
    catalog = client_catalog()
    if args.client:
        if args.client not in catalog:
            raise ValueError('unknownClientId: ' + args.client)
        spec = catalog[args.client]
        path = args.client_config or spec['defaultConfigPath']
        kind = spec['format']
        return spec, path, kind
    if not args.client_config:
        raise ValueError('clientOrConfigRequired: pass --client or --client-config')
    spec = {
        'id': 'custom',
        'displayName': 'Custom Client',
        'format': args.client_format,
        'section': 'mcp_servers' if args.client_format == 'codex-toml' else 'mcpServers',
        'defaultConfigPath': None,
        'verificationStatus': 'candidate',
    }
    return spec, args.client_config, args.client_format


def run_client_action(args):
    catalog = client_catalog()
    if args.action == 'catalog':
        rows = []
        for spec in catalog.values():
            default_path = spec['defaultConfigPath']
            exists = bool(default_path and Path(default_path).is_file())
            rows.append({**spec, 'defaultConfigExists': exists})
        return {
            'status': 'passed',
            'action': 'catalog',
            'clients': rows,
            'writePerformed': False,
        }

    target = _resolve_installed_target(args)
    command = _target_command(target)
    user_config = installation_user_directory(target) / 'Installation.json'
    ai_status = 'missing'
    ai_error = None
    if user_config.is_file():
        try:
            cfg = load_ai_installation(user_config, target)
            ai_status = 'enabled' if cfg.get('enabled') else 'disabled'
        except Exception as err:
            ai_status = 'invalid'
            ai_error = str(err)

    live_check = None
    if args.connect_check:
        if ai_status != 'enabled':
            live_check = {'status': 'skipped', 'reason': 'aiInstallationNotEnabled', 'aiStatus': ai_status}
        else:
            rc, payload, stderr = _run_ai_check(target, user_config, connect=True)
            live_check = payload if isinstance(payload, dict) else {'status': 'failed', 'exitCode': rc, 'stderr': stderr}

    if args.action == 'detect':
        rows = []
        if args.client or args.client_config:
            spec, path, kind = _resolve_client_target(args)
            info = inspect_client_config(path, kind, args.server_name, command)
            rows.append({'clientId': spec['id'], 'displayName': spec['displayName'], 'verificationStatus': spec['verificationStatus'], **info})
        else:
            for spec in catalog.values():
                info = inspect_client_config(spec['defaultConfigPath'], spec['format'], args.server_name, command)
                rows.append({'clientId': spec['id'], 'displayName': spec['displayName'], 'verificationStatus': spec['verificationStatus'], **info})
        return {
            'status': 'passed',
            'action': 'detect',
            'pluginDirectory': target.as_posix(),
            'aiInstallationStatus': ai_status,
            'aiInstallationError': ai_error,
            'clients': rows,
            'liveConnectionCheck': live_check,
            'writePerformed': False,
        }

    spec, path, kind = _resolve_client_target(args)
    if path is None:
        raise ValueError('clientConfigPathRequired: specify --client-config for ' + spec['id'])
    current = inspect_client_config(path, kind, args.server_name, command)

    if args.action == 'repair':
        if current['status'] == 'conflict':
            raise ValueError('clientEntryConflict: unknown registration preserved')
        if current['status'] == 'invalid':
            raise ValueError('clientConfigInvalid: original file preserved')
        resolved_path, before, after, entry = client_plan(path, kind, args.server_name, command)
        would_change = before != after
        if not args.confirm_client_write:
            return {
                'status': 'confirmationRequired',
                'action': 'repair',
                'clientId': spec['id'],
                'verificationStatus': spec['verificationStatus'],
                'configPath': resolved_path.as_posix(),
                'currentStatus': current['status'],
                'wouldChange': would_change,
                'expectedEntry': entry,
                'writePerformed': False,
                'nextAction': 'Re-run with --confirm-client-write to apply this exact configuration update.',
            }
        before_sha = hashlib.sha256(before).hexdigest() if before is not None else None
        if would_change:
            replace_exact(resolved_path, before_sha, after)
        after_sha = digest(resolved_path) if resolved_path.exists() else None
        op_dir = installation_user_directory(target) / 'InstallReceipts' / 'ClientOps'
        op_dir.mkdir(parents=True, exist_ok=True)
        receipt_path = op_dir / ('Repair-' + uuid.uuid4().hex + '.json')
        receipt = {
            'format': 'NodeForgeClientConfigOp1',
            'action': 'repair',
            'clientId': spec['id'],
            'verificationStatus': spec['verificationStatus'],
            'configPath': resolved_path.as_posix(),
            'serverName': args.server_name,
            'previousStatus': current['status'],
            'changed': would_change,
            'beforeSha256': before_sha,
            'afterSha256': after_sha,
            'liveConnectionCheck': live_check,
        }
        receipt_path.write_bytes(encoded(receipt))
        return {
            'status': 'repaired' if would_change else 'alreadyMatched',
            'action': 'repair',
            'clientId': spec['id'],
            'verificationStatus': spec['verificationStatus'],
            'configPath': resolved_path.as_posix(),
            'changed': would_change,
            'writePerformed': would_change,
            'beforeSha256': before_sha,
            'afterSha256': after_sha,
            'receipt': receipt_path.as_posix(),
            'configStatus': 'matched',
            'liveConnectionCheck': live_check,
        }

    if args.action == 'remove':
        if current['status'] == 'conflict':
            raise ValueError('clientEntryConflict: refusing to remove unknown registration')
        if current['status'] == 'invalid':
            raise ValueError('clientConfigInvalid: original file preserved')
        resolved_path, before, after, would_remove = client_remove_plan(path, kind, args.server_name)
        if not args.confirm_client_write:
            return {
                'status': 'confirmationRequired',
                'action': 'remove',
                'clientId': spec['id'],
                'verificationStatus': spec['verificationStatus'],
                'configPath': resolved_path.as_posix(),
                'currentStatus': current['status'],
                'wouldRemove': would_remove,
                'writePerformed': False,
                'nextAction': 'Re-run with --confirm-client-write to remove this owned NodeForge entry.',
            }
        before_sha = hashlib.sha256(before).hexdigest() if before is not None else None
        if would_remove:
            replace_exact(resolved_path, before_sha, after)
        after_sha = digest(resolved_path) if resolved_path.exists() else None
        op_dir = installation_user_directory(target) / 'InstallReceipts' / 'ClientOps'
        op_dir.mkdir(parents=True, exist_ok=True)
        receipt_path = op_dir / ('Remove-' + uuid.uuid4().hex + '.json')
        receipt = {
            'format': 'NodeForgeClientConfigOp1',
            'action': 'remove',
            'clientId': spec['id'],
            'verificationStatus': spec['verificationStatus'],
            'configPath': resolved_path.as_posix(),
            'serverName': args.server_name,
            'previousStatus': current['status'],
            'removed': would_remove,
            'beforeSha256': before_sha,
            'afterSha256': after_sha,
        }
        receipt_path.write_bytes(encoded(receipt))
        return {
            'status': 'removed' if would_remove else 'notPresent',
            'action': 'remove',
            'clientId': spec['id'],
            'verificationStatus': spec['verificationStatus'],
            'configPath': resolved_path.as_posix(),
            'removed': would_remove,
            'writePerformed': would_remove,
            'beforeSha256': before_sha,
            'afterSha256': after_sha,
            'receipt': receipt_path.as_posix(),
        }

    raise ValueError('unsupportedAction: ' + str(args.action))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--action', choices=['install', 'catalog', 'detect', 'repair', 'remove'], default='install',
        help='Installer action: install (default), catalog, detect, repair, or remove')
    parser.add_argument('--client', choices=['codex', 'claude-code', 'claude-desktop', 'cursor', 'deepseek'],
        help='Known client from the NodeForge client catalog')
    parser.add_argument('--confirm-client-write', action='store_true',
        help='Explicit confirmation required before writing or removing entries in a client config file')
    parser.add_argument('--connect-check', action='store_true',
        help='Run optional read-only NodeForgeAiCheck.py --connect to verify live editor connectivity separately from config status')
    parser.add_argument('--project', help='Exact project or a directory containing exactly one uproject')
    parser.add_argument('--engine-root', help='Defaults to the existing binding or exact registered engine association')
    parser.add_argument('--plugin-zip', help='Optional matching ordinary plugin ZIP; otherwise downloads the fixed Release asset')
    parser.add_argument('--client-config', help='Exact client file; no global configuration path is guessed')
    parser.add_argument('--client-format', choices=['mcp-json', 'codex-toml'], default='mcp-json')
    parser.add_argument('--server-name', default='nodeforge')
    parser.add_argument('--plugin-directory', help='Optional exact supported installed layout; defaults to this engine Marketplace')
    parser.add_argument('--resume-receipt', help='Exact original failed receipt; verify all partial bytes before continuing the same installation')
    parser.add_argument('--upgrade-receipt', help='Exact completed owned receipt for a recorded same-core addon update')
    args = parser.parse_args()
    try:
        if args.action != 'install':
            result = run_client_action(args)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        if args.client and not args.client_config:
            spec = client_catalog()[args.client]
            if not spec['defaultConfigPath']:
                raise ValueError('clientConfigPathRequired: specify --client-config for ' + args.client)
            if not args.confirm_client_write:
                raise ValueError('clientWriteConfirmationRequired: pass --confirm-client-write to update ' + spec['defaultConfigPath'])
            args.client_config = spec['defaultConfigPath']
            args.client_format = spec['format']
        # Prevalidate against ordinary identity metadata without assuming an addon contains the core.
        manifest = package()
        project = product_project(args.project) if args.project else None
        if not args.engine_root and project is None:
            raise ValueError('engineRequired: select the official UE5.3.2 engine directory once')
        engine = product_engine(project, args.engine_root)
        if project: selected_project_closed(project)
        selected_installation_closed(engine)
        locations = [engine / 'Engine/Plugins/Marketplace/NodeForge', engine / 'Engine/Plugins/NodeForge']
        if project: locations.append(project.parent / 'Plugins/NodeForge')
        present = [path for path in locations if (path / 'NodeForge.uplugin').exists()]
        if len(present) > 1: raise ValueError('installationAmbiguous: existing copies preserved')
        target = installation_path(args.plugin_directory) if args.plugin_directory else (present[0] if present else locations[0])
        if target not in locations: raise ValueError('installationLayoutUnsupported')
        if target == ROOT or ROOT.is_relative_to(target):
            raise ValueError('installSourceConflict: extract addon outside the installed plugin')
        result = install_verified(args, manifest, project, engine, target)
        if args.connect_check:
            rc, payload, stderr = _run_ai_check(target, Path(result['config']), connect=True)
            result['liveConnectionCheck'] = payload if isinstance(payload, dict) else {'status': 'failed', 'exitCode': rc, 'stderr': stderr}
    except Exception as error:
        result = {'status': 'rejected', 'errorType': type(error).__name__, 'message': str(error),
            'receipt': getattr(error, 'install_receipt', None)}
        print(json.dumps(result, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
