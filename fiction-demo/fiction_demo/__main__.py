"""CLI entry point: python3 -m fiction_demo."""
import argparse
import json
import os
import sys
from pathlib import Path

from . import engine


def summarize(state, run):
    if 'phase' not in state:
        return state
    run = Path(run).resolve()
    pending = state['pending']
    active = {k: {'version': v, 'file': str(run / 'artifacts' / (v + '.md'))}
              for k, v in state['active'].items()}
    out = {'run': str(run), 'phase': state['phase'], 'provider': state['provider'],
           'model': state['model'], 'active': active, 'approvals': state['approvals'],
           'budget': state['budget'], 'revision_counts': state['revision_counts']}
    if pending:
        out['pending'] = {'request_id': pending['request_id'], 'task': pending['task'],
                          'status': pending['status'], 'attempt': pending['attempt'],
                          'prompt_file': str(run / 'requests' / (pending['request_id'] + '.md')),
                          'schema_file': str(run / 'requests' / (pending['request_id'] + '.json')),
                          'error': pending.get('error')}
        out['next'] = 'manual: 阅读任务文件并生成 JSON，再 submit；api失败: 检查状态后显式 retry 或 cancel'
    elif state['phase'] in engine.GATES.values():
        stage = next(k for k, v in engine.GATES.items() if v == state['phase'])
        out['next'] = f"阅读 {active[stage]['file']}；approve --stage {stage} --version {state['active'][stage]}，或 revise --stage {stage} --feedback 修改意见"
        if stage == 'final':
            out['next'] += '。终稿审核可跳过：直接 export；不代表获准发布。'
    elif state['phase'] == 'complete':
        out['next'] = '可 export；本程序不发布或投稿'
    else:
        out['next'] = 'advance 执行下一任务；run 自动执行到下个人工关口（manual 会停在任务文件交接）'
    return out


def parser():
    p = argparse.ArgumentParser(description='原创短篇小说 Demo：故事设计必审 → 样稿必审 → 全文 → 终稿可审')
    sub = p.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='创建新任务，不覆盖现有目录')
    init.add_argument('--question', required=True)
    init.add_argument('--provider', choices=['manual', 'api'], default='manual')
    init.add_argument('--model', default=os.environ.get('FICTION_MODEL', 'manual'))
    init.add_argument('--target-chars', type=int, default=4000)
    init.add_argument('--scenes', type=int, default=4)
    init.add_argument('--max-calls', type=int, default=24)
    init.add_argument('--max-tokens', type=int, default=200000)
    init.add_argument('--max-output-tokens', type=int, default=6000)
    init.add_argument('--genre', default='原创短篇')
    init.add_argument('--audience', default='知乎故事读者')
    init.add_argument('--experience', default='具体、可信、有余韵')
    init.add_argument('--constraint', action='append', default=[])
    commands = [init]
    for name, help_text in [('status', '查看进度、版本、预算和下一步'), ('advance', '只执行下一任务，不越过审核'),
                            ('run', '执行到下一个人工关口或文件交接点'), ('retry', '显式重试 API，重新占用预算'),
                            ('cancel', '取消待处理任务，不退还预算')]:
        commands.append(sub.add_parser(name, help=help_text))
    submit = sub.add_parser('submit', help='导入当前会话生成的 JSON，仅用于 manual')
    submit.add_argument('--response', required=True, type=Path)
    submit.add_argument('--request-id', required=True)
    commands.append(submit)
    approve = sub.add_parser('approve', help='记录用户对精确版本的批准')
    approve.add_argument('--stage', choices=['design', 'sample', 'final'], required=True)
    approve.add_argument('--version', required=True)
    approve.add_argument('--note', default='')
    commands.append(approve)
    revise = sub.add_parser('revise', help='指定阶段与反馈，相关下游审批失效')
    revise.add_argument('--stage', choices=['design', 'sample', 'final'], required=True)
    revise.add_argument('--feedback', required=True)
    commands.append(revise)
    export = sub.add_parser('export', help='导出可读正文，绝不发布')
    export.add_argument('--output', required=True, type=Path)
    commands.append(export)
    for command in commands:
        command.add_argument('--run', required=True, type=Path)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == 'init':
            result = engine.create_run(args.run, {'question': args.question, 'target_chars': args.target_chars,
                                       'scene_count': args.scenes, 'genre': args.genre, 'audience': args.audience,
                                       'experience': args.experience, 'constraints': args.constraint},
                                       provider=args.provider, model=args.model, max_calls=args.max_calls,
                                       max_tokens=args.max_tokens, max_output_tokens=args.max_output_tokens)
        elif args.command == 'submit':
            result = engine.submit(args.run, args.response, args.request_id)
        elif args.command == 'approve':
            result = engine.approve(args.run, args.stage, args.version, args.note)
        elif args.command == 'revise':
            result = engine.revise(args.run, args.stage, args.feedback)
        elif args.command == 'export':
            result = engine.export(args.run, args.output)
        elif args.command == 'run':
            result = engine.status(args.run)
            while result['phase'] not in list(engine.GATES.values()) + ['complete']:
                result = engine.advance(args.run)
                if result['pending']:
                    break
        else:
            result = getattr(engine, args.command)(args.run)
        print(json.dumps({'ok': True, 'data': summarize(result, args.run)}, ensure_ascii=False, indent=2))
        return 0
    except (engine.WorkflowError, OSError, ValueError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
