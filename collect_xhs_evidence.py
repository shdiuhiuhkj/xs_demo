import concurrent.futures
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from datetime import datetime, timezone, timedelta

ROOT = Path('/Users/feidu/Desktop/demo2/zhihu-writing-playbook')
ROOT.mkdir(exist_ok=True)
EVIDENCE = ROOT / 'evidence'
EVIDENCE.mkdir(exist_ok=True)
raw = json.loads(Path('/Users/feidu/.browser-cli/runs/exec_mxiqwjia_nj0okpm1/evaluate.result.json').read_text())
entry = raw['value']['6b02bc2e000000002501d906']
note = entry['note']

def download(pair):
    index, image = pair
    url = image['urlDefault'].replace('http://', 'https://', 1)
    path = EVIDENCE / f'page-{index:02d}.webp'
    with urlopen(Request(url, headers={'Referer': 'https://www.xiaohongshu.com/'}), timeout=30) as res:
        content = res.read()
    path.write_bytes(content)
    return {'page': index, 'file': path.name, 'image_id': image['fileId'], 'sha256': hashlib.sha256(content).hexdigest(), 'bytes': len(content)}

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    images = list(pool.map(download, enumerate(note['imageList'], 1)))
comments = []
for c in entry.get('comments', {}).get('list', []):
    comments.append({'text': c.get('content'), 'author_reply': [r['content'] for r in c.get('subComments', []) if r.get('userInfo', {}).get('userId') == note['user']['userId']]})
metadata = {'source_id':'SRC-001', 'url':'https://xhslink.com/o/mbnip2Rv60', 'note_id':note['noteId'], 'title':note['title'], 'author':note['user']['nickname'], 'captured_on':'2026-12-11', 'created_at':datetime.fromtimestamp(note['time']/1000, timezone(timedelta(hours=8))).isoformat(), 'updated_at':datetime.fromtimestamp(note['lastUpdateTime']/1000, timezone(timedelta(hours=8))).isoformat(), 'description':note['desc'], 'images':images, 'comments_scope':'Only loaded comments; not complete', 'loaded_comments':comments}
(EVIDENCE / 'source.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
print(json.dumps({'images':images,'created_at':metadata['created_at'],'updated_at':metadata['updated_at'],'comments':comments}, ensure_ascii=False, indent=2))
