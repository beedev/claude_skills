#!/usr/bin/env python3
"""Adapt Codex lifecycle events to Bharath's continuity and provenance workflow."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone


def git(cwd, *args):
    result = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True,
                            text=True, timeout=3)
    return result.stdout.strip() if result.returncode == 0 else ''


def state_path(event, root):
    # Hash both components: identifiers and cwd must never become executable or traversal paths.
    project = hashlib.sha256(str(Path(event['cwd']).resolve()).encode()).hexdigest()[:20]
    session = hashlib.sha256(event['session_id'].encode()).hexdigest()[:20]
    return root / project / (session + '.json')


def compact(event, root):
    path = state_path(event, root)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # SQLite serializes counter updates even when multiple Codex clients use the same session.
    with sqlite3.connect(root / 'compactions.sqlite', timeout=2) as db:
        db.execute('CREATE TABLE IF NOT EXISTS counts (key TEXT PRIMARY KEY, n INTEGER NOT NULL)')
        db.execute('INSERT INTO counts VALUES (?, 1) ON CONFLICT(key) DO UPDATE SET n=n+1',
                   (str(path),))
        count = db.execute('SELECT n FROM counts WHERE key=?', (str(path),)).fetchone()[0]
        cwd = event['cwd']
        snapshot = {'session_id': event['session_id'], 'cwd': cwd, 'compact_count': count,
                    'recorded_at': datetime.now(timezone.utc).isoformat(),
                    'git_status': git(cwd, 'status', '--short'),
                    'modified_files': git(cwd, 'diff', '--name-only', 'HEAD'),
                    'note': 'Git snapshot only. Read the project checkpoint for task and decisions.'}
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(snapshot, indent=2) + '\n')
        os.chmod(temp, 0o600)
        temp.replace(path)
    return {'hookSpecificOutput': {'hookEventName': 'PreCompact',
            'additionalContext': f'Compaction {count}: Git snapshot saved to {path}. '
            'Preserve task decisions and the next action in the active project checkpoint.'}}


def session_start(event, root):
    snapshot = state_path(event, root)
    context = ('Bharath working agreements: read the global AGENTS.md and portrait; '
               'honor existing authorization, design/RCA gates, and no automatic commits. '
               'Read relevant project lessons and active checkpoints before continuing.')
    if snapshot.exists():
        context += f' A previous compaction snapshot is available at {snapshot}; reconcile with current Git state.'
    return {'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': context}}


def edited_paths(event):
    tool_input = event.get('tool_input') or {}
    if isinstance(tool_input, str):
        tool_input = {'command': tool_input}
    paths = []
    for key in ['file_path', 'notebook_path']:
        if isinstance(tool_input.get(key), str):
            paths.append(tool_input[key])
    if event.get('tool_name', '').split('.')[-1] == 'apply_patch':
        # Codex sends the patch in command. Handle add/update/delete and both sides of moves.
        patch = tool_input.get('command', tool_input.get('patch', tool_input.get('input', '')))
        if isinstance(patch, str):
            paths += re.findall(r'^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$',
                                patch, re.MULTILINE)
    return list(dict.fromkeys(paths))


def provenance(event, db_path=None):
    # Reuse the installed tracker's schema and filtering, not its Claude transcript fallback.
    from simple_provenance_tracker import hook_record_prompt, hook_post_tool
    if db_path:
        hook_record_prompt.DB_PATH = Path(db_path)
        hook_post_tool.DB_PATH = Path(db_path)
    event = dict(event)
    event['transcript_path'] = ''  # Codex transcripts are not the Claude JSONL schema.
    events = []
    if event['hook_event_name'] == 'UserPromptSubmit':
        if not isinstance(event.get('prompt'), str) or not event['prompt'].strip():
            return {'systemMessage': 'Bharath provenance: prompt text missing; no prompt recorded.'}
        events = [(hook_record_prompt.main, event)]
    elif event['hook_event_name'] == 'PostToolUse':
        for path in edited_paths(event):
            events.append((hook_post_tool.main, {**event, 'tool_name': 'Write',
                                               'tool_input': {'file_path': path}}))
    original = sys.stdin
    try:
        for function, data in events:
            sys.stdin = io.StringIO(json.dumps(data))
            function()
    finally:
        sys.stdin = original
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--state-root', type=Path,
                        default=Path.home() / '.codex/bharath/state')
    parser.add_argument('--provenance-db', type=Path)
    args = parser.parse_args()
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict) or not event.get('session_id') or not event.get('cwd'):
            raise ValueError('missing session_id or cwd')
        name = event.get('hook_event_name')
        if name == 'SessionStart':
            result = session_start(event, args.state_root)
        elif name == 'PreCompact':
            result = compact(event, args.state_root)
        elif name in ['UserPromptSubmit', 'PostToolUse']:
            result = provenance(event, args.provenance_db)
        else:
            result = None
        if result:
            print(json.dumps(result))
    except Exception as exc:
        # Advisory hook: report failure without stopping the user's work or exposing input text.
        print(json.dumps({'systemMessage': f'Bharath hook could not complete ({type(exc).__name__}). '
                         'Run the environment doctor to check dependencies.'}))


if __name__ == '__main__':
    main()
