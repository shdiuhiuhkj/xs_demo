import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CliTests(unittest.TestCase):
    def test_commands_and_gate_are_observable_across_processes(self):
        root = Path(__file__).resolve().parents[1]
        fixtures = json.loads((root / 'examples/fixtures.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / 'story'
            env = {**os.environ, 'PYTHONPATH': str(root)}

            def cli(*args):
                return subprocess.run([sys.executable, '-B', '-m', 'fiction_demo', *args],
                                      env=env, capture_output=True, text=True, timeout=15)

            created = cli('init', '--run', str(run), '--question', 'CLI测试问题', '--scenes', '2')
            self.assertEqual(created.returncode, 0, created.stderr)
            duplicate = cli('init', '--run', str(run), '--question', '不能覆盖')
            self.assertEqual(duplicate.returncode, 2)
            prepared = cli('run', '--run', str(run))
            self.assertEqual(prepared.returncode, 0, prepared.stderr)
            pending = json.loads(prepared.stdout)['data']['pending']
            response = Path(tmp) / 'response.json'
            response.write_text(json.dumps(fixtures['design'], ensure_ascii=False))
            submitted = cli('submit', '--run', str(run), '--response', str(response),
                            '--request-id', pending['request_id'])
            self.assertEqual(submitted.returncode, 0, submitted.stderr)
            state = json.loads(submitted.stdout)['data']
            self.assertEqual(state['phase'], 'awaiting_design_review')
            blocked = cli('advance', '--run', str(run))
            self.assertEqual(blocked.returncode, 2)
            self.assertFalse(json.loads(blocked.stderr)['ok'])
            # run at a gate is a no-op, never a hidden approval.
            gate = cli('run', '--run', str(run))
            self.assertEqual(gate.returncode, 0)
            self.assertEqual(json.loads(gate.stdout)['data']['approvals'], {})
            approved = cli('approve', '--run', str(run), '--stage', 'design', '--version', 'design-v001',
                           '--note', 'SIMULATED CLI approval')
            self.assertEqual(approved.returncode, 0, approved.stderr)
            next_task = cli('run', '--run', str(run))
            self.assertEqual(json.loads(next_task.stdout)['data']['pending']['task'], 'sample')


if __name__ == '__main__':
    unittest.main()
