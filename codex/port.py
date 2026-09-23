#!/usr/bin/env python3
"""Build and install a reviewable Codex environment from the Claude environment repo.

Requires Python 3.11+. No third-party dependencies; no network requests or automatic commits.
"""
import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import sys
import tomllib

HERE = Path(__file__).resolve().parent
DESCRIPTIONS = {
    'migrate': 'Run CodeLoom enterprise migrations with phase routing, source-first parity, compile gates, and checkpoint recovery.',
    'orchestrate': 'Run Bharath\'s lane-based engineering lifecycle for a substantial feature, bugfix, refactor, performance, security, or greenfield task.',
    'brd': 'Recover and review business requirements from an ingested CodeLoom project with a source completeness gate.',
    'spec': 'Generate or review CodeLoom functional specifications for selected capabilities.',
    'build': 'Run CodeLoom forward development from requirements through design, implementation, review, and verification.',
    'enhance': 'Run CodeLoom change-impact analysis and the staged enhancement workflow for an existing system.',
    'test': 'Generate and run CodeLoom BRD-driven end-to-end tests with source-grounded oracles and checkpoint recovery.',
    'wm2b-convert': 'Convert webMethods integrations to Boomi through declaration, analysis, design, composition, build, and source parity checks.',
    'reverse-engineer': 'Produce or inspect CodeLoom reverse-engineering documentation for an ingested codebase.',
    'chub': 'Search and fetch API reference documentation with the installed chub CLI.',
    'codex-review': 'Run an independent read-only Codex CLI review of uncommitted changes, a branch diff, or a commit.',
    'mcp-setup': 'Add, remove, and validate MCP server configuration for Codex at user or project scope.',
    'mcp-build': 'Design, implement, and verify a custom MCP server around an existing project or API.',
    'telegram-dispatch': 'Route authorized Telegram project requests to separate Codex workers when a Telegram transport is connected.',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + '\n').encode()


def without_frontmatter(text):
    return re.sub(r'\A---\n.*?\n---\n', '', text, count=1, flags=re.S).lstrip()


def command_output(relative):
    parts = PurePosixPath(relative).parts
    if parts[0] == 'mcp':
        return PurePosixPath('skills') / ('mcp-' + Path(parts[1]).stem) / 'references/workflow.md'
    if len(parts) == 1:
        return PurePosixPath('skills') / Path(parts[0]).stem / 'references/workflow.md'
    return PurePosixPath('skills') / parts[0] / 'references' / PurePosixPath(*parts[1:])


def translate(text, relative, command_files):
    output = command_output(relative)
    family = PurePosixPath(relative).parts[0].removesuffix('.md')
    def link(match):
        ref = match.group(1)
        candidates = [ref, str(PurePosixPath(relative).parent / ref), family + '/' + ref]
        found = next((p for p in candidates if p in command_files), None)
        if not found:
            return match.group(0)
        target = os.path.relpath(str(command_output(found)), str(output.parent))
        return f'[{ref}]({target})'
    text = re.sub(r'@([\w./-]+\.(?:md|xml))', link, text)
    # Absolute command references become installed paths; project .claude state stays intact.
    def absolute(match):
        p = match.group(1)
        if p in command_files:
            return '~/.agents/' + str(command_output(p))
        # A phase directory rather than a file.
        return '~/.agents/skills/' + p.strip('/') + '/references/'
    text = re.sub(r'~/.claude/commands/([\w./-]+)', absolute, text)
    for name in sorted(DESCRIPTIONS, key=len, reverse=True):
        old = '/mcp:' + name[4:] if name.startswith('mcp-') else '/' + name
        text = re.sub(r'(?<![\w./:])' + re.escape(old) + r'(?=[\s`\]\),]|$)',
                      lambda _: '$' + name, text)
    text = text.replace('$ARGUMENTS', 'USER_ARGUMENTS').replace('AskUserQuestion', 'Ask the user')
    text = text.replace('~/.claude/skills/', '~/.agents/skills/')
    text = text.replace('~/.claude/plugins/cache/boomi-companion/bc-integration/1.0.0/skills/boomi-integration',
                        '~/.agents/skills/boomi-integration')
    text = text.replace('subagent_type:', 'role prompt:').replace('isolation: `worktree`',
                        'use an explicitly created worktree when appropriate')
    text = text.replace('TodoWrite(', 'Update the task plan (').replace('TodoRead', 'current task plan')
    text = text.replace('Claude Code CLI', 'Codex').replace('Claude Code', 'Codex')
    text = text.replace('Claude drives:', 'Codex drives:')
    text = text.replace('restart Claude', 'restart Codex')
    text = text.replace('§', 'section ')
    return text


def build(source):
    commands = source / 'commands'
    files = {p.relative_to(commands).as_posix(): p for p in commands.rglob('*')
             if p.is_file() and p.name != '.DS_Store'}
    result = {}
    provenance = {}
    for relative, path in sorted(files.items()):
        dest = command_output(relative).as_posix()
        data = path.read_bytes()
        provenance['commands/' + relative] = digest(data)
        if path.suffix == '.md':
            text = without_frontmatter(data.decode())
            text = translate(text, relative, files)
            if dest.endswith('/references/workflow.md'):
                name = PurePosixPath(dest).parts[1]
                override = HERE / 'overrides' / (name + '.md')
                if override.exists():
                    text = override.read_text()
            data = text.encode()
        result[dest] = data
    for name, description in DESCRIPTIONS.items():
        entry = (f'---\nname: {name}\ndescription: {json.dumps(description)}\n---\n\n'
                 f'# {name}\n\n'
                 'Read [Codex execution conventions](~/.codex/bharath/COMPATIBILITY.md), then '
                 '[the workflow](references/workflow.md). Load only the relevant phase and lane.\n\n'
                 f'Invoke as `${name}` followed by the original subcommand and arguments. '
                 'Honor the user\'s existing scope and approvals.\n')
        if name == 'migrate':
            entry += ('\nRouting: default/init → [init](references/init.md); '
                      'brd → [BRD](references/brd.md); design → [design](references/design.md); '
                      'run → [run](references/run.md); compare → [compare](references/compare.md); '
                      'refactor → [refactor](references/refactor.md); rerun → [rerun](references/rerun.md); '
                      'status → [status](references/status.md); resume → [resume](references/resume.md).\n'
                      '\nStatus is read-only. Resume reconciles the checkpoint with CodeLoom before '
                      'dispatching. No source means no parity score; no CodeLoom means no invented state.\n')
        result[f'skills/{name}/SKILL.md'] = entry.encode()
    for path in (source / 'skills').rglob('*'):
        if path.is_file() and path.name not in ['.DS_Store', 'README.md']:
            relative = path.relative_to(source).as_posix()
            result[relative] = path.read_bytes()
            provenance[relative] = digest(path.read_bytes())
    vendor = HERE / 'vendor/boomi-integration'
    if vendor.exists():
        for path in vendor.rglob('*'):
            if path.is_file() and path.name != '.DS_Store':
                relative = path.relative_to(vendor).as_posix()
                data = path.read_bytes()
                if path.suffix == '.md':
                    data = data.decode().replace('/bc-integration:env-setup-guide',
                          'the onboarding guide at references/guides/user_onboarding_guide.md').encode()
                result['skills/boomi-integration/' + relative] = data
    for path in (source / 'agents').rglob('*.md'):
        if path.name != 'README.md':
            result['bharath/agents/' + path.relative_to(source / 'agents').as_posix()] = path.read_bytes()
    portrait = (source / 'PORTRAIT.md').read_text()
    portrait = portrait.replace('~/.claude/CLAUDE.md', '~/.codex/AGENTS.md')
    portrait = re.sub(r'- \*\*Git discipline\.\*\*.*?(?=\n- \*\*)',
                     '- **Git discipline.** Never commit automatically. Commit and push only when '
                     'Bharath authorizes that action; preserve the project\'s provenance procedure.',
                     portrait, flags=re.S)
    portrait = portrait.replace('This is the `--persona-bharath` default already set in `CLAUDE.md`;',
                                'These are the working agreements recorded in `AGENTS.md`;')
    portrait = portrait.replace('`CLAUDE.md`', '`AGENTS.md`')
    portrait = portrait.replace('then update `verified:` to today.',
                                'and update `verified:` only when evidence supports reconfirmation.')
    result['bharath/PORTRAIT.md'] = portrait.encode()
    for filename in ['COMPATIBILITY.md', 'hooks.py']:
        result['bharath/' + filename] = (HERE / filename).read_bytes()
    result['AGENTS.md'] = (HERE / 'AGENTS.md').read_bytes()
    result['source-manifest.json'] = json_bytes({'source_files': provenance,
                                               'workflow_count': len(DESCRIPTIONS)})
    overrides = HERE / 'local-overrides'
    if overrides.exists():
        for path in overrides.rglob('*'):
            if path.is_file():
                relative = path.relative_to(overrides).as_posix()
                if relative in result and relative not in ['source-manifest.json', 'bharath/hooks.py']:
                    result[relative] = path.read_bytes()
    return result


def write_build(source, output):
    files = build(source)
    for name, data in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f'Built {len(DESCRIPTIONS)} workflows and {len(files)} portable files in {output}')


def toml_scalar(value):
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (str, int, float, list)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, dict):
        return '{' + ', '.join(json.dumps(k) + ' = ' + toml_scalar(v) for k, v in value.items()) + '}'
    raise ValueError('Unsupported TOML value')


def imported_mcp(path):
    data = json.loads(path.read_text())
    result = {}
    for name, server in data.get('mcpServers', {}).items():
        kind = server.get('type', 'stdio')
        if kind == 'stdio' and server.get('command'):
            result[name] = {k: server[k] for k in ['command', 'args', 'env', 'cwd'] if k in server}
        elif kind == 'http' and server.get('url'):
            result[name] = {'url': server['url']}
            if server.get('headers'):
                result[name]['http_headers'] = server['headers']
        else:
            raise ValueError(f'MCP server {name}: unsupported transport; explicit adaptation required')
        if name == 'codeloom':
            result[name]['tool_timeout_sec'] = 180
    return result


def install(source, home, dry_run, replace_skills, mcp_source=None):
    files = build(source)
    codex = home / '.codex'
    manifest_path = codex / 'bharath/install-manifest.json'
    old_manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {'files': {}}
    changes = {}
    conflicts = []
    agents_block_digest = None
    for relative, data in files.items():
        if relative == 'source-manifest.json':
            target = codex / 'bharath/source-manifest.json'
        elif relative.startswith('skills/'):
            target = home / '.agents' / relative
        else:
            target = codex / relative
        previous = target.read_bytes() if target.exists() else None
        if relative == 'AGENTS.md':
            begin, end = '<!-- bharath-codex:start -->', '<!-- bharath-codex:end -->'
            block = begin + '\n' + data.decode().rstrip() + '\n' + end
            current = previous.decode() if previous else ''
            if begin in current:
                if current.count(begin) != 1 or current.count(end) != 1:
                    raise ValueError('Malformed Bharath AGENTS.md block')
                old_block = re.search(re.escape(begin) + r'.*?' + re.escape(end), current, re.S).group(0)
                if old_block != block and digest(old_block.encode()) != old_manifest.get('agents_block_sha256'):
                    conflicts.append(str(target) + ' (modified working agreements; export first)')
                current = re.sub(re.escape(begin) + r'.*?' + re.escape(end),
                                 lambda _: block, current, flags=re.S)
            else:
                current = current.rstrip() + ('\n\n' if current.strip() else '') + block + '\n'
            data = current.encode()
            agents_block_digest = digest(block.encode())
        elif previous is not None and previous != data:
            owned = old_manifest['files'].get(str(target)) == digest(previous)
            permitted = relative.startswith('skills/') and PurePosixPath(relative).parts[1] in replace_skills
            if not owned and not permitted:
                conflicts.append(str(target))
        changes[target] = data
    config = codex / 'config.toml'
    text = config.read_text() if config.exists() else ''
    parsed = tomllib.loads(text)
    if 'project_doc_fallback_filenames' not in parsed:
        text = 'project_doc_fallback_filenames = ["CLAUDE.md"]\n' + text
    elif 'CLAUDE.md' not in parsed['project_doc_fallback_filenames']:
        # Preserve existing fallback policy; AGENTS.md explicitly reads CLAUDE.md as needed.
        print('Preserving the existing project instruction fallback list.')
    if mcp_source:
        for name, server in imported_mcp(mcp_source).items():
            existing = parsed.get('mcp_servers', {}).get(name)
            if existing is not None:
                if any(existing.get(k) != v for k, v in server.items()):
                    conflicts.append('MCP server: ' + name)
                continue
            text += '\n[mcp_servers.' + json.dumps(name) + ']\n'
            text += ''.join(k + ' = ' + toml_scalar(v) + '\n' for k, v in server.items())
    tomllib.loads(text)
    changes[config] = text.encode()
    hooks_path = codex / 'hooks.json'
    hooks = json.loads(hooks_path.read_text()) if hooks_path.exists() else {}
    command = shlex.join([sys.executable, str(codex / 'bharath/hooks.py')])
    for event in ['SessionStart', 'UserPromptSubmit', 'PostToolUse', 'PreCompact']:
        groups = hooks.setdefault('hooks', {}).setdefault(event, [])
        for group in groups:
            group['hooks'] = [h for h in group.get('hooks', [])
                              if str(codex / 'bharath/hooks.py') not in h.get('command', '')]
        groups[:] = [g for g in groups if g.get('hooks')]
        group = {'hooks': [{'type': 'command', 'command': command, 'timeout': 20,
                            'statusMessage': 'Bharath: ' + event}]}
        if event == 'PostToolUse':
            group['matcher'] = '^(apply_patch|Write|Edit|MultiEdit|NotebookEdit)$'
        groups.append(group)
    changes[hooks_path] = json_bytes(hooks)
    if conflicts:
        raise ValueError('Local changes would be overwritten; resolve these first:\n' + '\n'.join(conflicts))
    changed = {p: data for p, data in changes.items() if not p.exists() or p.read_bytes() != data}
    print(f'{"Would install" if dry_run else "Installing"} {len(changed)} changed files; '
          f'{len(changes)-len(changed)} already match. MCP credentials are never printed or exported.')
    if dry_run:
        print('Targets: ~/.agents/skills/{' + ','.join(sorted(DESCRIPTIONS)) +
              ',boomi-standards-check,officecli}; ~/.codex/{AGENTS.md,hooks.json,config.toml,bharath/}')
        return
    stamp = datetime.now().strftime('%Y%m%dT%H%M%S%f')
    backup = codex / 'bharath/backups' / stamp
    records = []
    for target, data in changed.items():
        record = {'path': str(target), 'installed_sha256': digest(data), 'backup': None,
                  'symlink': os.readlink(target) if target.is_symlink() else None,
                  'mode': target.stat().st_mode & 0o777 if target.exists() else None}
        if target.exists():
            saved = backup / target.relative_to(home)
            saved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            saved.write_bytes(target.read_bytes())
            os.chmod(saved, 0o600)
            record['backup'] = str(saved)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Replace symlinks themselves, never modify their target (which could be the Claude source).
        temp = target.with_name(target.name + '.port-tmp-' + stamp)
        temp.write_bytes(data)
        os.chmod(temp, 0o700 if target.suffix == '.sh' else 0o600)
        temp.replace(target)
        records.append(record)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_bytes(json_bytes({'files': {str(p): digest(v) for p, v in changes.items()},
                                         'agents_block_sha256': agents_block_digest}))
    if records:
        backup.mkdir(parents=True, exist_ok=True)
        receipt = backup / 'receipt.json'
        receipt.write_bytes(json_bytes(records))
        print('Backup and rollback receipt:', receipt)
    print('Installed. Restart Codex and use /hooks to review and trust the four hook definitions.')


def doctor(home):
    print('Python:', sys.version.split()[0])
    for name in ['codex', 'git', 'node', 'chub', 'officecli']:
        print(name + ':', 'available' if shutil.which(name) else 'not on PATH')
    print('simple_provenance_tracker:', 'available' if importlib.util.find_spec('simple_provenance_tracker')
          else 'missing; install simple-ai-provenance with this Python to enable provenance hooks')
    cfg = home / '.codex/config.toml'
    parsed = tomllib.loads(cfg.read_text()) if cfg.exists() else {}
    print('MCP configured (not connectivity tested):', ', '.join(parsed.get('mcp_servers', {})))
    print('Hooks feature:', parsed.get('features', {}).get('hooks', 'default'))
    print('Hook trust must be reviewed in a fresh Codex session using /hooks.')


def rollback(receipt, dry_run):
    records = json.loads(receipt.read_text())
    for r in records:
        path = Path(r['path'])
        if not path.exists() or digest(path.read_bytes()) != r['installed_sha256']:
            raise ValueError(f'Changed since install; refusing rollback: {path}')
    if dry_run:
        print(f'Would restore {len(records)} paths from {receipt}')
        return
    for r in reversed(records):
        path = Path(r['path'])
        if r['backup']:
            if r.get('symlink'):
                path.unlink()
                path.symlink_to(r['symlink'])
            else:
                path.write_bytes(Path(r['backup']).read_bytes())
                os.chmod(path, r.get('mode') or 0o600)
        else:
            path.unlink()
    print(f'Restored {len(records)} paths. Restart Codex; changed hooks require trust review.')


def export_changes(source, home, output, dry_run):
    files = build(source)
    changed = {}
    for relative, baseline in files.items():
        if relative in ['source-manifest.json', 'bharath/hooks.py', 'bharath/COMPATIBILITY.md']:
            continue
        target = home / ('.agents' if relative.startswith('skills/') else '.codex') / relative
        if not target.exists():
            continue
        current = target.read_bytes()
        if relative == 'AGENTS.md':
            match = re.search(r'<!-- bharath-codex:start -->\n(.*?)\n<!-- bharath-codex:end -->',
                              current.decode(), re.S)
            if not match:
                continue
            current = (match.group(1).rstrip() + '\n').encode()
        if current != baseline:
            changed[relative] = current
    print(f'{"Would export" if dry_run else "Exporting"} {len(changed)} changed portable files. '
          'No config, credentials, hooks, provenance data, or session history is exported.')
    if not dry_run:
        for relative, data in changed.items():
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'install', 'doctor', 'rollback', 'export'])
    parser.add_argument('--source', type=Path, default=HERE.parent)
    parser.add_argument('--output', type=Path, default=HERE / 'generated')
    parser.add_argument('--home-dir', type=Path, default=Path.home())
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--replace-skill', action='append', default=[])
    parser.add_argument('--import-mcp-from-claude', type=Path)
    parser.add_argument('--receipt', type=Path)
    args = parser.parse_args()
    if args.action == 'build':
        write_build(args.source, args.output)
    elif args.action == 'install':
        install(args.source, args.home_dir, args.dry_run, args.replace_skill,
                args.import_mcp_from_claude)
    elif args.action == 'doctor':
        doctor(args.home_dir)
    elif args.action == 'export':
        export_changes(args.source, args.home_dir, HERE / 'local-overrides', args.dry_run)
    elif args.action == 'rollback':
        if not args.receipt:
            parser.error('rollback requires --receipt')
        rollback(args.receipt, args.dry_run)


if __name__ == '__main__':
    main()
