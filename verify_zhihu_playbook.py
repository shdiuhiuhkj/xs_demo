import hashlib
import json
import re
from pathlib import Path

root = Path('/Users/feidu/Desktop/demo2/zhihu-writing-playbook')
local = (root / '知乎短篇小说投稿经验手册.md').read_text()
remote = Path('/Users/feidu/Desktop/demo2/.docs-cli/kim-runs/kim-run-20261211085347-97169-41227e78/stdout.raw').read_text()
source = json.loads((root / 'evidence/source.json').read_text())

def normalize(text):
    text = text.replace('\\_', '_')
    return '\n'.join(line.strip() for line in text.splitlines() if line.strip() and not re.fullmatch(r'[| :\-]+', line.strip()))

assert normalize(local) == normalize(remote), 'Online and local text differ'
assert len(source['images']) == 15
assert len(re.findall(r'^\| R\d{2} \|', local, flags=re.M)) == 18
assert len(re.findall(r'^## \d+\.', local, flags=re.M)) == 10
for image in source['images']:
    content = (root / 'evidence' / image['file']).read_bytes()
    assert hashlib.sha256(content).hexdigest() == image['sha256']
    assert content[:4] == b'RIFF' and content[8:12] == b'WEBP'
assert 'xsecToken' not in (root / 'evidence/source.json').read_text()
report = {'verified_on': '2026-12-11', 'online_url': 'https://docs.corp.kuaishou.com/d/home/fcABN8OvJzq0A0QpTwGWCd_UC', 'normalized_online_local_match': True, 'verified_images': 15, 'registered_rules': 18, 'main_sections': 10, 'source_tokens_removed': True}
(root / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False, indent=2))
