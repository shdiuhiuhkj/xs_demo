"""Verify handbook content and archived evidence; no network requests."""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('/Users/feidu/Desktop/demo2/fiction-generation-handbook')
REMOTE = Path('/Users/feidu/Desktop/demo2/.docs-cli/kim-runs/kim-run-20261211093604-78366-89b7e88d/stdout.raw')
LOCAL = ROOT / '小说创作与AI生文经验手册.md'


def normalize(text):
    # Docs changes only the plain-text fence label and table separators here.
    lines = []
    in_code = False
    for line in text.splitlines():
        line = line.rstrip()
        if line in ('```text', '```plain/text'):
            line = '```text'
            in_code = True
        elif line == '```':
            in_code = False
        elif not in_code and re.fullmatch(r'[| :\-]+', line):
            continue
        if line or in_code:
            lines.append(line)
    return '\n'.join(lines)


def flatten(comments):
    for item in comments:
        yield item
        yield from flatten(item.get('replies', []))


local = LOCAL.read_text()
remote = REMOTE.read_text()
assert normalize(local) == normalize(remote), 'Online/local content differs'
assert len(re.findall(r'^## \d+\.', local, re.M)) == 10
assert re.findall(r'^\| (L\d{2}) \|', local, re.M) == [f'L{i:02}' for i in range(1, 15)]
assert re.findall(r'^\| (A\d{2}) \|', local, re.M) == [f'A{i:02}' for i in range(1, 9)]
assert re.findall(r'^### 7\.\d+ (T\d{2})', local, re.M) == [f'T{i:02}' for i in range(1, 9)]
assert re.findall(r'^### 4\.\d+ (C\d)', local, re.M) == [f'C{i}' for i in range(8)]
assert len(re.findall(r'^\| E\d{2} ', local, re.M)) == 4
# Eight prompts plus the future-update instruction, with code bodies intact.
assert re.findall(r'```text\n(.*?)\n```', local, re.S) == re.findall(r'```plain/text\n(.*?)\n```', remote, re.S)
assert '自以为父亲还不知道' in remote
assert '评论非全量' in remote and '以下均为尚未运行的设计' in remote

manifest = json.loads((ROOT / 'evidence/manifest.json').read_text())
assert [s['source'] for s in manifest] == ['S01', 'S02', 'S03', 'S04']
images = top = replies = 0
comment_ids = set()
for entry in manifest:
    folder = ROOT / 'evidence' / entry['source']
    source = json.loads((folder / 'source.json').read_text())
    comments = list(flatten(source['comments']))
    assert len(source['comments']) == entry['top_level_loaded']
    assert len(comments) - len(source['comments']) == entry['replies_loaded']
    assert len(source['images']) == entry['images']
    assert len({c['id'] for c in comments}) == len(comments)
    comment_ids.update(c['id'] for c in comments)
    top += len(source['comments'])
    replies += len(comments) - len(source['comments'])
    for image in source['images']:
        data = (folder / image['local_file']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == image['sha256']
        assert len(data) == image['bytes']
        assert data[:4] == b'RIFF' and data[8:12] == b'WEBP'
        images += 1
assert (images, top, replies) == (26, 62, 47)
assert set(re.findall(r'\b[0-9a-f]{24}\b', local)) <= comment_ids
result = {
    'verified_at': datetime.now(timezone.utc).isoformat(),
    'online_url': 'https://docs.corp.kuaishou.com/d/home/fcAA6IS_hqAx2pd_1mQFSJhFv',
    'local_path': str(LOCAL),
    'online_readback_path': str(REMOTE),
    'normalized_online_local_match': True,
    'normalization': 'Plain-text fence language label; table separator spacing; trailing whitespace; blank lines outside code only',
    'local_sha256': hashlib.sha256(LOCAL.read_bytes()).hexdigest(),
    'online_sha256': hashlib.sha256(REMOTE.read_bytes()).hexdigest(),
    'main_sections': 10,
    'literature_rules': 14,
    'ai_rules': 8,
    'stages': 8,
    'prompt_templates': 8,
    'experiment_designs_not_run': 4,
    'source_count': 4,
    'verified_image_hashes': images,
    'top_level_comments': top,
    'loaded_replies': replies,
    'comment_references_exist': True,
    'limitations': [
        'Comments are a loaded sample, not all comments.',
        'Original fiction, popularity claims and method effects are not independently verified.',
        'No experiments, automatic learning service or publication workflow were run.'
    ]
}
(ROOT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(result, ensure_ascii=False, indent=2))
