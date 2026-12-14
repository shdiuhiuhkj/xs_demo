#!/usr/bin/env python3
"""Offline walkthrough with canned responses and explicit simulated approvals.

This is not a model-quality benchmark and must never approve a user's real run.
"""
import argparse
import json
from pathlib import Path

from fiction_demo import engine


def main():
    parser = argparse.ArgumentParser(description='离线链路演示：固定响应＋模拟审批，不连接模型，不用于真实作品')
    parser.add_argument('--output', type=Path, required=True, help='必须是不存在的新演示目录')
    args = parser.parse_args()
    fixtures = json.loads(Path(__file__).with_name('examples').joinpath('fixtures.json').read_text())
    root = args.output.resolve()
    if root.exists():
        parser.error('演示目录已存在，拒绝覆盖任何真实任务')
    run = root / 'simulated-run'
    engine.create_run(run, fixtures['brief'], max_tokens=400000)
    (root / 'SIMULATED.txt').write_text('此目录只含固定测试数据和模拟批准；未调用真实模型，未做读者验证。\n')
    events = []

    def execute(payload):
        state = engine.advance(run)
        pending = state['pending']
        response = root / (pending['request_id'] + '.json')
        response.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        state = engine.submit(run, response, pending['request_id'])
        events.append({'task': pending['task'], 'phase': state['phase'], 'active': dict(state['active'])})
        print(pending['task'], '->', state['phase'])
        return state

    def verify_gate_and_simulate_approval(stage, state):
        try:
            engine.advance(run)
        except engine.WorkflowError:
            events.append({'gate': stage, 'blocked_without_approval': True})
        else:
            raise AssertionError('Gate did not block')
        engine.approve(run, stage, state['active'][stage], 'SIMULATED fixture approval; not a user decision')

    state = execute(fixtures['design'])
    verify_gate_and_simulate_approval('design', state)
    state = execute(fixtures['sample'])
    verify_gate_and_simulate_approval('sample', state)
    for scene in fixtures['scenes']:
        execute(scene)
    execute(fixtures['review'])
    exported = engine.export(run, root / '演示正文-固定测试数据.md')
    assert exported['human_final_review'] is False
    summary = {'simulation_only': True, 'real_model_calls': 0, 'events': events,
               'export': exported, 'budget': engine.status(run)['budget']}
    (root / 'walkthrough.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
