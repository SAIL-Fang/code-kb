#!/usr/bin/env python3
"""Exercise the six CLI commands on disposable Git repositories, without a model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'scripts/codekb_tool.py'
sys.path.insert(0, str(TOOL.parent))
import config


class Tool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='code-kb-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo, self.kb = self.root / 'Demo', self.root / 'kb'
        (self.repo / 'src').mkdir(parents=True)
        (self.repo / 'src/api.py').write_text('def run():\n    return 1\n')
        (self.repo / 'src/help.py').write_text('from src.api import run\n')
        (self.repo / 'build').mkdir()
        (self.repo / 'build/tasks.py').write_text('def prepare(): pass\n')
        (self.repo / '.gitignore').write_text('ignored.txt\n')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('-c', 'user.name=test', '-c', 'user.email=test@example.invalid',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture')
        self.git('remote', 'add', 'origin', 'https://example.invalid/example-only/repo')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def call(self, cmd, *flags, rc=0, default=False):
        argv = [sys.executable, '-B', str(TOOL), cmd]
        if cmd != 'publish':
            argv.extend(['--repo-dir', str(self.repo)])
        if cmd in ('status', 'stage-init') and not default:
            argv.extend(['--kb-root', str(self.kb)])
        p = subprocess.run([*argv, *flags], capture_output=True, text=True,
                           env=dict(os.environ, HOME=str(self.root)))
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertNotIn('example-only', p.stdout)
        self.assertTrue(p.stdout, p.stderr)
        return json.loads(p.stdout)

    def fixture(self, scope='./'):
        snap = self.call('stage-init', '--paths', scope)
        stage = Path(snap['stage_dir'])
        fp = self.call('mint-fingerprint', '--paths', scope, '--json')['fingerprint']
        self.assertEqual(fp, snap['expect_source_fingerprint'])
        # Deliberately synthetic text: these are structural tests, not an LLM assessment.
        for name, headings in config.REQUIRED_HEADINGS.items():
            body = '\n'.join(headings) + '\n' + ('Fixture: `src/api.py:1-2` returns the integer 1.\n' * 25)
            if name == 'component-inventory.md':
                body += '### Core\n\nThe API.\n## User Interface\n### Not a component\n'
            if name == 'architecture.md':
                body += ('```mermaid\nflowchart TD\n  A --> B\n```\n> A calls B.\n'
                         '```mermaid\nsequenceDiagram\n  A->>B: run\n```\n> A starts the call.\n')
            if name == 'reverse-engineering-timestamp.md':
                kind = 'full' if scope == './' else 'partial'
                body = ('# Reverse Engineering Timestamp\n\n## Run Record\n'
                        f"- Date: {snap['created_at']}\n- Commit: {snap['git']['head_commit']}\n\n"
                        '## Scope of Analysis\n\n```yaml\nscope_version: 1\n'
                        f'kind: {kind}\nintent: test\nfingerprint: {fp}\nanalyzed:\n  paths:\n    - {scope}\n'
                        '  components:\n    - Core\nshallow:\n  paths: []\n```\n')
            (stage / name).write_text(body, encoding='utf-8')
        return snap

    def test_status_defaults_and_safe_scope(self):
        result = self.call('status', default=True)
        self.assertEqual(result['verdict'], 'NO_STORE')
        self.assertEqual(Path(result['kb_dir']), self.root / '.codekb/Demo')
        for bad in ('../', '/etc', 'missing', 'src,../other', 'src/*.py', ''):
            self.call('stage-init', '--paths', bad, rc=2)
        self.call('stage-init', '--repo-id', '..', rc=2)
        self.call('stage-init', '--kb-root', self.repo / 'output', rc=2)
        self.call('inventory', '--out', self.repo / 'not-written.json', rc=2)
        self.assertFalse((self.repo / 'not-written.json').exists())
        self.repo = self.root / 'not-git'
        self.repo.mkdir()
        self.call('status', rc=2)

    def test_inventory_and_hidden_paths(self):
        for n in ['.env', 'ignored.txt', 'build/output.py']:
            (self.repo / n).write_text('skip me\n')
        (self.repo / '.ci').mkdir()
        (self.repo / '.ci/test.yml').write_text('example: yes\n')
        s = self.call('stage-init', '--paths', '.ci/')
        self.assertEqual(s['scoped_file_count'], 1)
        result = self.call('inventory', '--out', s['inventory_file'])
        self.assertEqual(result['summary']['total_files'], 5)
        inv = json.loads(Path(s['inventory_file']).read_text())
        self.assertNotIn('example-only', str(inv))
        self.assertIn('build/tasks.py', [f['path'] for f in inv['files']])
        self.assertIn('src/api.py', inv['scan_batches'][0]['files'])

    def test_validate_publish_refresh(self):
        s = self.fixture()
        valid = self.call('validate', '--stage-dir', s['stage_dir'])
        self.assertEqual(valid['status'], 'VALID')
        out = self.call('publish', '--snapshot', s['snapshot_file'])
        self.assertEqual(len(list(Path(out['kb_dir']).glob('*.md'))), 10)
        self.assertEqual(out['store_generation'], 1)
        self.assertEqual(self.call('status')['verdict'], 'CURRENT')
        self.assertEqual(self.git('status', '--porcelain'), '')
        (self.repo / 'src/api.py').write_text('def run():\n    return 2\n')
        self.assertEqual(self.call('status')['verdict'], 'STALE')
        new = self.fixture('src/')
        refreshed = self.call('publish', '--snapshot', new['snapshot_file'])
        self.assertEqual(refreshed['store_generation'], 2)
        self.assertTrue(Path(refreshed['previous_version']).is_dir())
        self.assertEqual(self.call('status')['kind'], 'partial')

    def test_drift_and_concurrency(self):
        a, b = self.fixture(), self.fixture()
        self.call('publish', '--snapshot', a['snapshot_file'])
        loser = self.call('publish', '--snapshot', b['snapshot_file'], rc=4)
        self.assertEqual(loser['code'], 'CODEKB_STORE_CHANGED')
        c = self.fixture()
        (self.repo / 'new.py').write_text('v = 1\n')
        stale = self.call('publish', '--snapshot', c['snapshot_file'], rc=5)
        self.assertEqual(stale['code'], 'CODEKB_SOURCE_CHANGED')
        self.assertEqual(self.call('status')['store_generation'], 1)

    def test_invalid_stage_and_unmanaged_store(self):
        s = self.fixture()
        stage = Path(s['stage_dir'])
        for name, extra in [('component-inventory.md', '\n## Components\n### Ghost\n'), ('.unexpected', 'hidden')]:
            f = stage / name
            with f.open('a') as stream:
                stream.write(extra)
            self.assertFalse(self.call('validate', '--stage-dir', stage, rc=2)['valid'])
        self.call('publish', '--snapshot', s['snapshot_file'], rc=2)
        dest = self.kb / 'Demo'
        dest.mkdir()
        (dest / 'keep.txt').write_text('preserve')
        self.assertEqual(self.call('status')['verdict'], 'INVALID')
        self.call('stage-init', rc=2)
        self.assertEqual((dest / 'keep.txt').read_text(), 'preserve')

    def test_tampered_snapshot_or_store(self):
        s = self.fixture()
        path = Path(s['snapshot_file'])
        data = json.loads(path.read_text())
        data['run_root'] = str(self.repo)
        path.write_text(json.dumps(data))
        self.call('publish', '--snapshot', path, rc=2)
        self.assertTrue(self.repo.is_dir())
        s = self.fixture()
        self.call('publish', '--snapshot', s['snapshot_file'])
        (Path(s['kb_dir']) / 'dependencies.md').write_text('edited')
        self.assertEqual(self.call('status')['verdict'], 'INVALID')
        self.call('stage-init', rc=2)


if __name__ == '__main__':
    unittest.main()
