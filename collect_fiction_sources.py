import concurrent.futures
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from datetime import datetime, timezone, timedelta

ROOT=Path('/Users/feidu/Desktop/demo2/fiction-generation-handbook')
SOURCES=[
 ('S01','https://xhslink.com/o/Av1Rn8nS17x','/Users/feidu/.browser-cli/runs/exec_mxirw0uy_m16lg6hp/evaluate.result.json'),
 ('S02','https://xhslink.com/o/6ZxufFKDvFX','/Users/feidu/.browser-cli/runs/exec_mxirz6b5_zs6e08k6/evaluate.result.json'),
 ('S03','https://xhslink.com/o/5jVCqRizxQ5','/Users/feidu/.browser-cli/runs/exec_mxis1d77_04mdjzpi/evaluate.result.json'),
 ('S04','https://xhslink.com/o/2Vp4R2LHDcf','/Users/feidu/.browser-cli/runs/exec_mxis29zk_0l7rdh9p/evaluate.result.json')]
ROOT.mkdir(exist_ok=True)
images=[]
records=[]

def flatten(comments,parent=None):
    for c in comments:
        yield {**{k:v for k,v in c.items() if k not in ['replies','pictures']},'parent_id':parent}
        yield from flatten(c.get('replies',[]),c['id'])

def likes(c):
    t=str(c.get('likes','0'))
    try:return float(t.replace('万',''))*(10000 if '万' in t else 1)
    except ValueError:return -1

for sid,url,raw_path in SOURCES:
    raw=json.loads(Path(raw_path).read_text())['value']
    note=next(n for n in raw['notes'] if n.get('id'))
    d=ROOT/'evidence'/sid
    d.mkdir(parents=True,exist_ok=True)
    note['source_id']=sid
    note['source_url']=url
    note['canonical_url']=raw['page_url']
    note.pop('dom_text',None)
    for field in ['created_at','updated_at']:
        note[field]=datetime.fromtimestamp(note[field]/1000,timezone(timedelta(hours=8))).isoformat()
    comments=list(flatten(note['comments']))
    note['coverage']={'top_level_loaded':len(note['comments']),'replies_loaded':len(comments)-len(note['comments']),'platform_display_total':note['comments_state'].get('total'),'has_more_top_level':note['comments_state'].get('has_more'),'ranking':'Within loaded sample only; not global ranking'}
    text=['# '+sid+' '+note['title'],'','作者：'+note['author'],'来源：'+url,'采集时间：'+note['captured_at'],'','## 正文','',note['description'],'','## 已读取评论（按样本点赞降序）','']
    for c in sorted(comments,key=likes,reverse=True):
        text += [f"### {c['id']}｜{c.get('likes','未知')} 赞｜{c.get('author','')}",f"上级：{c.get('parent_id') or '一级评论'}；AI 账号标记：{c.get('is_ai')}",'',c.get('text',''),'']
    (d/'comments-and-body.md').write_text('\n'.join(text))
    for img in note['images']:
        img['local_file']=f"page-{img['page']:02d}.webp"
        images.append((d/img['local_file'],img))
    records.append((d,note))

def download(item):
    path,img=item
    url=img['url'].replace('http://','https://',1)
    if not path.exists():
        with urlopen(Request(url,headers={'Referer':'https://www.xiaohongshu.com/'}),timeout=30) as res:
            data=res.read()
        path.write_bytes(data)
    data=path.read_bytes()
    img['sha256']=hashlib.sha256(data).hexdigest()
    img['bytes']=len(data)
    return str(path)

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(download,images))
summary=[]
for d,n in records:
    (d/'source.json').write_text(json.dumps(n,ensure_ascii=False,indent=2))
    summary.append({'source':n['source_id'],'title':n['title'],'images':len(n['images']),**n['coverage']})
(ROOT/'evidence/manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
