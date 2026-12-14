"""Run offline tests and verify the saved walkthrough; no external model calls."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from fiction_demo import engine

root = Path(__file__).resolve().parent
result = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
                        cwd=str(root), capture_output=True, text=True, timeout=120)
(root / 'test-results.log').write_text(result.stdout + result.stderr)
if result.returncode:
    print(result.stdout + result.stderr)
    raise SystemExit(result.returncode)
run = root / 'runs/walkthrough-verified/simulated-run'
state = engine.status(run)
assert state['phase'] == 'awaiting_final_review'
assert set(state['approvals']) == {'design', 'sample'}
for target in state['active']:
    engine.artifact(run, state, target)
final = engine.artifact(run, state, 'final')
exported = (root / 'runs/walkthrough-verified/演示正文-固定测试数据.md').read_text()
assert exported == final['prose'] + '\n'
walkthrough = json.loads((run.parent / 'walkthrough.json').read_text())
assert walkthrough['simulation_only'] is True
assert walkthrough['real_model_calls'] == 0
assert walkthrough['export']['human_final_review'] is False
assert sum(e.get('blocked_without_approval', False) for e in walkthrough['events']) == 2

# 文风体检脚本用真实语料校准：同一批语料不应产生硬性误报。
sys.path.insert(0, str(root))
import style_check  # noqa: E402
corpus = sorted((root.parent / 'style-corpus').glob('0*.txt'))
corpus_clean = None
if corpus:
    for path in corpus:
        stats = style_check.analyze(path.read_text(encoding='utf-8'))
        hard, _ = style_check.judge(stats)
        assert not hard, f'{path.name} 出现硬性误报: {hard}'
    corpus_clean = True

report = {'verified_at': datetime.now(timezone.utc).isoformat(), 'tests_exit_code': result.returncode,
          'tests_log': str(root / 'test-results.log'),
          'walkthrough_matches_versioned_final': True, 'both_approval_gates_blocked': True,
          'final_export_without_human_final_approval': True,
          'style_check_corpus_files': len(corpus), 'style_check_zero_false_positive': corpus_clean,
          'real_external_model_api_tested': False,
          'transport_tested': 'localhost OpenAI-compatible stub only',
          'literary_quality_validated': False,
          'source_hashes': {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted((root / 'fiction_demo').glob('*.py'))}}
(root / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(result.stderr)
print(json.dumps(report, ensure_ascii=False, indent=2))
