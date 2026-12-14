"""One-shot OpenAI-compatible transport; never retries or stores credentials."""
import json
import http.client
import os
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .prompts import WorkflowError


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise WorkflowError('API 重定向被拒绝，避免把认证信息发送到其他目标')


def settings():
    base = os.environ.get('FICTION_API_BASE', '').rstrip('/')
    key = os.environ.get('FICTION_API_KEY', '')
    parsed = urlsplit(base)
    if not base or not key:
        raise WorkflowError('API 模式需要 FICTION_API_BASE 和 FICTION_API_KEY；或创建 manual 模式任务')
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise WorkflowError('API base 不能包含凭证、查询参数或片段')
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1')):
        raise WorkflowError('远端 API 必须使用 HTTPS；HTTP 仅允许本机')
    if not parsed.hostname:
        raise WorkflowError('API base 缺少主机名')
    return base, key


def call(prompt, model, output_cap, config):
    base, key = config
    payload = {'model': model, 'messages': [{'role': 'user', 'content': prompt}],
               'max_tokens': output_cap, 'temperature': 0.7}
    request = urllib.request.Request(base + '/chat/completions',
                                     data=json.dumps(payload).encode(),
                                     headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key},
                                     method='POST')
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=120) as response:
            raw = response.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise WorkflowError('API 响应超过4MiB上限')
        envelope = json.loads(raw)
        choice = envelope['choices'][0]
        content = choice['message']['content']
        if not isinstance(content, str):
            raise WorkflowError('API 未返回字符串正文')
        usage_data = envelope.get('usage')
        usage = usage_data.get('total_tokens') if isinstance(usage_data, dict) else None
        if not isinstance(usage, int) or isinstance(usage, bool) or usage < 0:
            usage = None
        return content, usage, choice.get('finish_reason')
    except urllib.error.HTTPError as exc:
        # Never copy arbitrary error bodies or request headers into persisted state.
        raise WorkflowError(f'API HTTP {exc.code}，未自动重试；请检查服务配置或额度') from None
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
        raise WorkflowError('API 网络失败或超时；远端可能已执行，未自动重试') from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise WorkflowError('API 返回格式不符合 chat/completions 协议') from None
