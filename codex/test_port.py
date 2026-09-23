"""Behavior checks use temporary homes and Git repositories; never write live config or history."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest

import hooks
import port

SOURCE = Path(__file__).resolve().parents[1]
if not (SOURCE / 'commands').exists():
    SOURCE = Path.home() / 'claude_skills'


class PortTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / 'home'
        self.home.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def install(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            port.install(SOURCE, self.home, kwargs.pop('dry_run', False),
                         kwargs.pop('replace_skills', []), **kwargs)

    def test_install_preserves_config_hooks_and_is_idempotent(self):
        cfg = self.home / '.codex'
        cfg.mkdir()
        original = 'model = "keep-my-model"\n[features]\nhooks = true\n'
        (cfg / 'config.toml').write_text(original)
        (cfg / 'AGENTS.md').write_text('Keep my local preference.\n')
        hook = {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'echo custom'}]}]}}
        (cfg / 'hooks.json').write_text(json.dumps(hook))
        self.install()
        first = {str(p): p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        self.install()
        second = {str(p): p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
        self.assertEqual(first, second)
        self.assertIn(original, (cfg / 'config.toml').read_text())
        self.assertIn('Keep my local preference.', (cfg / 'AGENTS.md').read_text())
        self.assertEqual(json.loads((cfg / 'hooks.json').read_text())['hooks']['Stop'], hook['hooks']['Stop'])
        self.assertEqual(len(json.loads((cfg / 'hooks.json').read_text())['hooks']['PreCompact']), 1)

    def test_dry_run_does_not_write_and_conflicts_fail_before_writes(self):
        self.install(dry_run=True)
        self.assertEqual(list(self.home.iterdir()), [])
        target = self.home / '.agents/skills/migrate/SKILL.md'
        target.parent.mkdir(parents=True)
        target.write_text('My custom migration')
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse((self.home / '.codex').exists())
        self.assertEqual(target.read_text(), 'My custom migration')

    def test_local_skill_changes_are_protected_on_reinstall(self):
        self.install()
        target = self.home / '.agents/skills/migrate/references/rules.md'
        target.write_text(target.read_text() + '\nA newly learned rule.\n')
        with self.assertRaises(ValueError):
            self.install()
        exported = self.root / 'exported'
        with contextlib.redirect_stdout(io.StringIO()):
            port.export_changes(SOURCE, self.home, exported, False)
        self.assertIn('newly learned', (exported / 'skills/migrate/references/rules.md').read_text())
        self.assertFalse((exported / 'config.toml').exists())

    def test_modified_working_agreements_are_not_silently_discarded(self):
        self.install()
        target = self.home / '.codex/AGENTS.md'
        target.write_text(target.read_text().replace('<!-- bharath-codex:end -->',
                          'Keep this new durable preference.\n<!-- bharath-codex:end -->'))
        with self.assertRaises(ValueError):
            self.install()
        self.assertIn('new durable preference', target.read_text())
        exported = self.root / 'exported'
        with contextlib.redirect_stdout(io.StringIO()):
            port.export_changes(SOURCE, self.home, exported, False)
        self.assertIn('new durable preference', (exported / 'AGENTS.md').read_text())

    def test_rollback_restores_original_files(self):
        cfg = self.home / '.codex'; cfg.mkdir()
        original = b'model = "original"\n'
        (cfg / 'config.toml').write_bytes(original)
        self.install()
        receipt = next((cfg / 'bharath/backups').glob('*/receipt.json'))
        with contextlib.redirect_stdout(io.StringIO()):
            port.rollback(receipt, False)
        self.assertEqual((cfg / 'config.toml').read_bytes(), original)
        self.assertFalse((self.home / '.agents/skills/migrate/SKILL.md').exists())

    def test_mcp_import_keeps_credentials_local_and_preserves_other_servers(self):
        cfg = self.home / '.codex'; cfg.mkdir()
        (cfg / 'config.toml').write_text('[mcp_servers.existing]\ncommand="unchanged"\n')
        src = self.root / 'claude.json'
        src.write_text(json.dumps({'mcpServers': {
            'codeloom': {'type': 'http', 'url': 'https://example.invalid/mcp',
                         'headers': {'Authorization': 'Bearer fixture-secret'}},
            'local': {'command': 'python3', 'args': ['-m', 'example']}}}))
        self.install(mcp_source=src)
        parsed = tomllib.loads((cfg / 'config.toml').read_text())
        self.assertEqual(parsed['mcp_servers']['existing']['command'], 'unchanged')
        self.assertEqual(parsed['mcp_servers']['codeloom']['http_headers']['Authorization'],
                         'Bearer fixture-secret')
        self.assertTrue(all(b'fixture-secret' not in b for b in port.build(SOURCE).values()))

    def test_phase_and_lane_references_resolve(self):
        import re
        files = port.build(SOURCE)
        for path, content in files.items():
            if not path.endswith('.md') or not path.startswith('skills/'):
                continue
            # Check converted navigation; source templates and external links are excluded.
            for target in re.findall(r'\]\(([^)]+)\)', content.decode()):
                if target.startswith(('~/', 'http', '#')) or '<' in target:
                    continue
                normalized = str((Path('/') / path).parent.joinpath(target.split('#')[0]).resolve()).lstrip('/')
                if '/references/' in path and normalized not in files:
                    # Only local links created by the converter (matching a source document) matter here.
                    if target.endswith('.md') and Path(target).name in ['init.md','run.md','compare.md','refactor.md','mainframe.md','workflow.md']:
                        self.fail(f'{path}: missing {target}')
        self.assertIn('skills/migrate/references/lanes/mainframe-transform.md', files)
        self.assertIn('skills/migrate/references/lanes/webmethods-ref/boomi-validated-process.xml', files)
        self.assertIn('skills/boomi-integration/scripts/boomi-component-search.sh', files)


class HookTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'; self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)
        self.event = {'session_id': 'test-session', 'cwd': str(self.repo)}

    def tearDown(self):
        self.temp.cleanup()

    def test_compaction_counts_are_sequential_and_session_isolated(self):
        state = self.root / 'state'
        (self.repo / 'untracked.txt').write_text('data')
        hooks.compact(self.event, state)
        hooks.compact(self.event, state)
        other = {**self.event, 'session_id': '../../other'}
        hooks.compact(other, state)
        first = json.loads(hooks.state_path(self.event, state).read_text())
        second = json.loads(hooks.state_path(other, state).read_text())
        self.assertEqual(first['compact_count'], 2)
        self.assertEqual(second['compact_count'], 1)
        self.assertIn('untracked.txt', first['git_status'])
        self.assertIn(str(state), str(hooks.state_path(other, state)))

    def test_patch_adapter_handles_multiple_paths_and_moves(self):
        event = {**self.event, 'tool_name': 'apply_patch', 'tool_input': {'command':
            '*** Begin Patch\n*** Add File: a.py\n+x\n*** Update File: b.py\n'
            '*** Move to: c.py\n@@\n-x\n+y\n*** Delete File: d.py\n*** End Patch'}}
        self.assertEqual(hooks.edited_paths(event), ['a.py', 'b.py', 'c.py', 'd.py'])

    @unittest.skipUnless(importlib.util.find_spec('simple_provenance_tracker'), 'optional tracker absent')
    def test_real_provenance_schema_records_prompt_and_cross_repo_patch(self):
        db = self.root / 'provenance.db'
        hooks.provenance({**self.event, 'hook_event_name': 'UserPromptSubmit',
                          'prompt': 'Port my workflow to Codex.'}, db)
        repo2 = self.root / 'second-repo'; repo2.mkdir()
        subprocess.run(['git', 'init', '-q', str(repo2)], check=True)
        hooks.provenance({**self.event, 'hook_event_name': 'PostToolUse', 'tool_name': 'apply_patch',
                          'tool_input': {'command': f'*** Add File: {repo2}/changed.py\n+x'}}, db)
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute('SELECT prompt_text FROM prompts').fetchone()[0],
                             'Port my workflow to Codex.')
            self.assertEqual(conn.execute('SELECT repo_path FROM prompt_repos').fetchone()[0],
                             str(repo2.resolve()))

    def test_bad_event_reports_without_blocking_or_echoing_payload(self):
        result = subprocess.run([sys.executable, str(Path(hooks.__file__))],
                                input='sensitive malformed payload', text=True, capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn('systemMessage', json.loads(result.stdout))
        self.assertNotIn('sensitive', result.stdout)


if __name__ == '__main__':
    unittest.main()
