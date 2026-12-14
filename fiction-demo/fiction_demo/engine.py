"""Durable, bounded human-in-the-loop fiction state machine."""
import fcntl
import hashlib
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import provider
from .prompts import SCHEMAS, WorkflowError, make_prompt, render, validate

GATES = {'design': 'awaiting_design_review', 'sample': 'awaiting_sample_review', 'final': 'awaiting_final_review'}


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def write_new(path, value):
    with path.open('x', encoding='utf-8') as f:
        f.write(value)


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + '\n'


def save(run, state):
    state['updated_at'] = now()
    tmp = run / '.state.tmp'
    with tmp.open('w', encoding='utf-8') as f:
        f.write(encode(state))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, run / 'state.json')


@contextmanager
def locked(run):
    run = Path(run).resolve()
    if not (run / 'state.json').is_file():
        raise WorkflowError('任务不存在，请先 init')
    with (run / '.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise WorkflowError('此任务正在执行，请等待当前调用结束') from None
        try:
            state = json.loads((run / 'state.json').read_text())
            if state.get('schema_version') != 1:
                raise WorkflowError('不支持的状态版本')
            yield run, state
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def audit(state, event, **data):
    state['audit'].append({'at': now(), 'event': event, **data})


def create_run(run, brief, provider='manual', model='manual', max_calls=24,
               max_tokens=200000, max_output_tokens=6000):
    run = Path(run).resolve()
    if provider not in ('manual', 'api'):
        raise WorkflowError('provider 必须为 manual 或 api')
    defaults = {'genre': '原创短篇', 'audience': '知乎故事读者', 'experience': '具体、可信、有余韵',
                'constraints': [], 'target_chars': 4000, 'scene_count': 4}
    brief = {**defaults, **brief}
    for key in ('question', 'genre', 'audience', 'experience'):
        if not isinstance(brief.get(key), str) or not brief[key].strip():
            raise WorkflowError(f'{key} 必须为非空字符串')
    for key, lo, hi in [('target_chars', 1000, 20000), ('scene_count', 2, 8)]:
        value = brief[key]
        if type(value) is not int or not lo <= value <= hi:
            raise WorkflowError(f'{key} 必须是 {lo}..{hi} 的整数')
    if not isinstance(brief['constraints'], list) or any(not isinstance(v, str) or not v.strip() for v in brief['constraints']):
        raise WorkflowError('constraints 必须为非空字符串列表')
    for value in (max_calls, max_tokens, max_output_tokens):
        if type(value) is not int or value <= 0:
            raise WorkflowError('预算必须为正整数')
    if not isinstance(model, str) or not model.strip() or (provider == 'api' and model == 'manual'):
        raise WorkflowError('API 模式必须指定实际模型名')
    if run.exists():
        raise WorkflowError('目标任务目录已存在，拒绝覆盖；请换目录或使用 status')
    run.mkdir(parents=True)
    for folder in ('artifacts', 'requests', 'responses'):
        (run / folder).mkdir()
    knowledge = Path(__file__).with_name('knowledge.md').read_text()
    write_new(run / 'knowledge-snapshot.md', knowledge)
    state = {'schema_version': 1, 'run_id': uuid.uuid4().hex, 'phase': 'design_ready',
             'provider': provider, 'model': model, 'brief': brief, 'created_at': now(),
             'active': {}, 'hashes': {}, 'approvals': {}, 'pending': None, 'scene_cursor': 0,
             'revision_counts': {'design': 0, 'sample': 0, 'final': 0}, 'feedback': {}, 'audit': [],
             'knowledge_sha256': digest(knowledge),
             'budget': {'max_calls': max_calls, 'max_tokens': max_tokens, 'max_output_tokens': max_output_tokens,
                        'calls': 0, 'reserved_tokens': 0, 'reported_tokens': 0, 'usage_unknown_calls': 0}}
    audit(state, 'created', provider=provider, model=model)
    save(run, state)
    return state


def status(run):
    with locked(run) as (_, state):
        return state


def artifact(run, state, target):
    version = state['active'].get(target)
    if not version:
        raise WorkflowError(f'缺少当前 {target} 产物')
    raw = (run / 'artifacts' / (version + '.json')).read_text()
    if digest(raw) != state['hashes'].get(version):
        raise WorkflowError(f'{version} 文件已变更；不能继续使用旧审批，请恢复原文件或创建新任务')
    data = json.loads(raw)
    expected_markdown = render(target, data)
    if (run / 'artifacts' / (version + '.md')).read_text() != expected_markdown:
        raise WorkflowError(f'{version} 审核展示文件与原始产物不一致，拒绝沿用审批')
    return data


def put_artifact(run, state, target, data):
    numbers = []
    for path in (run / 'artifacts').glob(target + '-v*.json'):
        match = re.fullmatch(re.escape(target) + r'-v(\d+)\.json', path.name)
        if match:
            numbers.append(int(match.group(1)))
    version = f'{target}-v{max(numbers, default=0) + 1:03}'
    raw = encode(data)
    write_new(run / 'artifacts' / (version + '.json'), raw)
    write_new(run / 'artifacts' / (version + '.md'), render(target, data))
    state['active'][target] = version
    state['hashes'][version] = digest(raw)
    return version


def approval_required(run, state, stage):
    if not state['active'].get(stage) or state['approvals'].get(stage) != state['active'][stage]:
        raise WorkflowError(f'需要批准当前 {stage} 版本')
    artifact(run, state, stage)


def context_for(run, state, task):
    context = {}
    if task != 'design':
        approval_required(run, state, 'design')
        context['approved_design'] = artifact(run, state, 'design')
    if task in ('scene', 'review', 'final_edit'):
        approval_required(run, state, 'sample')
        context['approved_sample'] = artifact(run, state, 'sample')
    if task == 'scene':
        outline = context['approved_design']['outline']
        context['current_scene'] = outline[state['scene_cursor']]
        context['scene_target_chars'] = round(state['brief']['target_chars'] / len(outline))
        context['preceding_scenes'] = [artifact(run, state, f'scene_{i + 1:02}') for i in range(state['scene_cursor'])]
        context['state_note'] = '前文正文用于连续性核对；new_facts等字段仅为模型建议，不能覆盖批准的设计。'
    if task == 'review':
        context['full_prose'] = collect_prose(run, state)
    if task == 'final_edit':
        context['current_final'] = artifact(run, state, 'final')
    # A rejected version is context, never an approval.
    prior = state.get('revision_base', {}).get(task)
    if prior:
        raw = (run / 'artifacts' / (prior + '.json')).read_text()
        if digest(raw) != state['hashes'][prior]:
            raise WorkflowError('待修改版本被篡改')
        context['previous_version_to_revise'] = json.loads(raw)
    return context


def collect_prose(run, state):
    return '\n\n'.join(artifact(run, state, f'scene_{i + 1:02}')['prose']
                       for i in range(state['brief']['scene_count']))


def reserve(state, request):
    budget = state['budget']
    amount = request['reservation']
    if budget['calls'] + 1 > budget['max_calls']:
        raise WorkflowError('达到调用预算；未发起新请求')
    if budget['reserved_tokens'] + amount > budget['max_tokens']:
        raise WorkflowError('预计 token 预留超过预算；未发起新请求。可缩小任务后新建 run，不自动追加预算')
    budget['calls'] += 1
    budget['reserved_tokens'] += amount


def next_request(run, state):
    task_map = {'design_ready': 'design', 'sample_ready': 'sample', 'drafting': 'scene',
                'review_ready': 'review', 'final_edit_ready': 'final_edit'}
    task = task_map.get(state['phase'])
    if not task:
        raise WorkflowError(f"当前阶段 {state['phase']} 等待人工审核或已完成，不能生成下一步")
    knowledge = (run / 'knowledge-snapshot.md').read_text()
    if digest(knowledge) != state['knowledge_sha256']:
        raise WorkflowError('知识快照已变更；请创建新任务以保留版本可追溯性')
    target = f"scene_{state['scene_cursor'] + 1:02}" if task == 'scene' else ('final' if task == 'final_edit' else task)
    feedback_key = 'final' if task == 'final_edit' else task
    prompt = make_prompt(task, state['brief'], context_for(run, state, task), knowledge, state['feedback'].get(feedback_key, ''))
    # UTF-8 byte count is a deliberately conservative reservation, not a billing tokenizer.
    estimate = len(prompt.encode('utf-8')) + 256
    request = {'request_id': uuid.uuid4().hex, 'task': task, 'target': target, 'attempt': 1,
               'status': 'prepared', 'created_at': now(), 'prompt': prompt, 'response_schema': SCHEMAS[task],
               'estimated_input_tokens': estimate, 'reservation': estimate + state['budget']['max_output_tokens']}
    reserve(state, request)
    write_new(run / 'requests' / (request['request_id'] + '.json'), encode(request))
    write_new(run / 'requests' / (request['request_id'] + '.md'), prompt)
    state['pending'] = request
    audit(state, 'request_prepared', request_id=request['request_id'], task=task)
    save(run, state)
    return request


def checks(prose, brief):
    count = len(re.findall(r'[一-鿿]', prose))
    warnings = []
    if not brief['target_chars'] * 0.7 <= count <= brief['target_chars'] * 1.3:
        warnings.append(f"篇幅偏离目标：汉字{count}，目标约{brief['target_chars']}；未自动灌水或删减")
    paragraphs = [p.strip() for p in prose.split('\n') if len(p.strip()) > 30]
    if len(set(paragraphs)) != len(paragraphs):
        warnings.append('发现完全重复的长段落，请检查')
    return {'han_characters': count, 'target_chars': brief['target_chars'], 'warnings': warnings,
            'scope': '仅字数与完全重复段落，不证明文学质量或原创性'}


def accept(run, state, data):
    request = state['pending']
    task = request['task']
    design = artifact(run, state, 'design') if task != 'design' else None
    scene_id = f"S{state['scene_cursor'] + 1}" if task == 'scene' else None
    validate(task, data, state['brief'], design, scene_id)
    if task != 'design':
        approval_required(run, state, 'design')
    if task in ('scene', 'review', 'final_edit'):
        approval_required(run, state, 'sample')
    if task == 'final_edit':
        previous_review = artifact(run, state, 'review')
        final = {'prose': data['prose'], 'review': previous_review, 'checks': checks(data['prose'], state['brief']),
                 'applied_changes': data['changes'],
                 'warnings': ['人工指定修订后的版本，需重新确认；旧模型审查仅供参考'] + data['unresolved']}
        version = put_artifact(run, state, 'final', final)
    else:
        version = put_artifact(run, state, request['target'], data)
    if task == 'design':
        state['phase'] = GATES['design']
    elif task == 'sample':
        state['phase'] = GATES['sample']
    elif task == 'scene':
        state['scene_cursor'] += 1
        if state['scene_cursor'] == state['brief']['scene_count']:
            state['phase'] = 'review_ready'
    elif task == 'review':
        prose = collect_prose(run, state)
        final = {'prose': prose, 'review': data, 'checks': checks(prose, state['brief']),
                 'applied_changes': [], 'warnings': ['模型预检，未经人工终稿验收；检查建议尚未自动应用']}
        put_artifact(run, state, 'final', final)
        state['phase'] = GATES['final']
    else:
        state['phase'] = GATES['final']
    if state['provider'] == 'manual':
        state['budget']['usage_unknown_calls'] += 1
    state['pending'] = None
    audit(state, 'response_accepted', request_id=request['request_id'], task=task, version=version)
    save(run, state)
    # Convenience view only; authoritative final lives in hashed versioned artifacts.
    if state['phase'] == GATES['final']:
        (run / 'novel.md').write_text(artifact(run, state, 'final')['prose'] + '\n')
    elif state['phase'] == 'review_ready':
        (run / 'novel.md').write_text(collect_prose(run, state) + '\n')
    return state


def execute_api(run, state, config):
    request = state['pending']
    request['status'] = 'inflight'
    state['budget']['usage_unknown_calls'] += 1
    save(run, state)  # Persist before network call; crash must never silently replay.
    try:
        content, usage, reason = provider.call(request['prompt'], state['model'], state['budget']['max_output_tokens'], config)
        suffix = f"{request['request_id']}-attempt{request['attempt']}"
        write_new(run / 'responses' / (suffix + '.txt'), content)
        write_new(run / 'responses' / (suffix + '-meta.json'), encode({'usage': usage, 'finish_reason': reason}))
        if usage is not None:
            state['budget']['usage_unknown_calls'] -= 1
            state['budget']['reported_tokens'] += usage
        if reason in ('length', 'content_filter'):
            raise WorkflowError(f'API 输出未完整完成：{reason}；原始响应已保存')
        try:
            data = json.loads(content)
        except ValueError:
            raise WorkflowError('API 未返回合法 JSON；原始响应已保存，未自动修复或重试') from None
        return accept(run, state, data)
    except WorkflowError as exc:
        request['status'] = 'failed'
        request['error'] = str(exc)
        state['pending'] = request
        audit(state, 'api_failed', request_id=request['request_id'], error=str(exc))
        save(run, state)
        raise


def advance(run):
    with locked(run) as (run, state):
        if state['pending']:
            if state['provider'] == 'manual':
                return state  # Idempotent: do not reserve another call.
            raise WorkflowError('已有未完成 API 请求，请检查 status 后显式 retry 或 cancel；不会自动重放')
        config = provider.settings() if state['provider'] == 'api' else None
        next_request(run, state)
        if state['provider'] == 'api':
            return execute_api(run, state, config)
        return state


def submit(run, response_file, request_id):
    with locked(run) as (run, state):
        if state['provider'] != 'manual':
            raise WorkflowError('submit 仅用于 manual 模式')
        request = state['pending']
        if not request or request['request_id'] != request_id:
            raise WorkflowError('request_id 不匹配或请求已经处理，拒绝旧响应')
        try:
            raw = Path(response_file).read_text()
            if len(raw.encode()) > 4 * 1024 * 1024:
                raise WorkflowError('响应超过4MiB')
            data = json.loads(raw)
        except (OSError, ValueError):
            raise WorkflowError('响应文件不可读或不是合法 JSON') from None
        # Always preserve supplied evidence, including invalid outputs.
        filename = f"{request_id}-{uuid.uuid4().hex[:8]}.json"
        write_new(run / 'responses' / filename, raw)
        try:
            result = accept(run, state, data)
        except WorkflowError as exc:
            audit(state, 'response_rejected', request_id=request_id, error=str(exc), file=filename)
            save(run, state)
            raise
        return result


def approve(run, stage, version, note=''):
    with locked(run) as (run, state):
        if stage not in GATES or state['phase'] != GATES[stage] or state['pending']:
            raise WorkflowError('当前阶段不能批准该产物')
        if version != state['active'].get(stage):
            raise WorkflowError('批准版本不是当前版本；请重新查看产物')
        artifact(run, state, stage)
        state['approvals'][stage] = version
        state['phase'] = {'design': 'sample_ready', 'sample': 'drafting', 'final': 'complete'}[stage]
        audit(state, 'human_approval_recorded', stage=stage, version=version, note=note,
              boundary='CLI操作记录，非身份认证；仅应由用户明确决定后执行')
        save(run, state)
        return state


def revise(run, stage, feedback):
    with locked(run) as (run, state):
        if stage not in GATES or not isinstance(feedback, str) or not feedback.strip():
            raise WorkflowError('需要有效修改阶段和非空反馈')
        if state['pending']:
            raise WorkflowError('请先处理或 cancel 当前请求，再修改设计')
        if stage not in state['active']:
            raise WorkflowError('该阶段还没有可修改的产物')
        # Explicit upstream change is also allowed during drafting/review preparation.
        if state['revision_counts'][stage] >= 3:
            raise WorkflowError('该阶段已达到3轮修改上限，请人工整理要求后建立新任务')
        base = state['active'][stage]
        artifact(run, state, stage)
        state['revision_counts'][stage] += 1
        state['feedback'][stage] = feedback
        state.setdefault('revision_base', {})['final_edit' if stage == 'final' else stage] = base
        if stage == 'design':
            removed = list(state['active'])
            state['active'] = {}
            state['approvals'] = {}
            state['scene_cursor'] = 0
            state['revision_base'] = {'design': base}
            state['feedback'] = {'design': feedback}
            state['phase'] = 'design_ready'
        elif stage == 'sample':
            removed = [k for k in state['active'] if k != 'design']
            state['active'] = {'design': state['active']['design']}
            state['approvals'] = {k: v for k, v in state['approvals'].items() if k == 'design'}
            state['scene_cursor'] = 0
            state['revision_base'].pop('final_edit', None)
            state['feedback'].pop('final', None)
            state['phase'] = 'sample_ready'
        else:
            if state['phase'] not in (GATES['final'], 'complete'):
                raise WorkflowError('终稿尚未就绪')
            removed = ['final approval']
            state['approvals'].pop('final', None)
            state['phase'] = 'final_edit_ready'
        # Avoid presenting an obsolete convenience file as the current draft.
        if (run / 'novel.md').exists():
            (run / 'novel.md').unlink()
        audit(state, 'revision_requested', stage=stage, base=base, feedback=feedback, invalidated=removed)
        save(run, state)
        return state


def retry(run):
    with locked(run) as (run, state):
        request = state['pending']
        if state['provider'] != 'api' or not request or request['status'] not in ('failed', 'inflight', 'prepared'):
            raise WorkflowError('没有可重试的 API 请求')
        config = provider.settings()
        reserve(state, request)
        request['attempt'] += 1
        request.pop('error', None)
        audit(state, 'explicit_retry', request_id=request['request_id'], attempt=request['attempt'])
        save(run, state)
        return execute_api(run, state, config)


def cancel(run):
    with locked(run) as (run, state):
        if not state['pending']:
            raise WorkflowError('没有待取消请求')
        audit(state, 'request_cancelled', request_id=state['pending']['request_id'], refund=False)
        state['pending'] = None
        save(run, state)
        return state


def export(run, output):
    with locked(run) as (run, state):
        if state['phase'] not in (GATES['final'], 'complete') or state['pending']:
            raise WorkflowError('当前终稿不可交付：生成/修改尚未完成')
        final = artifact(run, state, 'final')
        output = Path(output).resolve()
        if output.exists():
            raise WorkflowError('导出目标已存在，拒绝覆盖')
        output.parent.mkdir(parents=True, exist_ok=True)
        write_new(output, final['prose'] + '\n')
        audit(state, 'exported', output=str(output), version=state['active']['final'],
              human_final_review=state['approvals'].get('final') == state['active']['final'])
        save(run, state)
        return {'output': str(output), 'version': state['active']['final'],
                'human_final_review': state['approvals'].get('final') == state['active']['final']}
