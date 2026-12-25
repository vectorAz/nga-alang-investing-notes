"""Cache and validate public NGA image attachments for offline reading."""
from pathlib import Path
from html import escape
from urllib.parse import urlsplit
import hashlib,io,json,re

from PIL import Image
from archive_store import load_archive,DEFAULT_ROOT,read_jsonl,atomic_write

ROOT=DEFAULT_ROOT.parents[1]
DIR=ROOT/'media'
INDEX=DIR/'index.json'
BASE='https://img.nga.178.com/attachments/'
HOSTS={'img.nga.178.com','img4.nga.cn','pic3.178.com'}
pattern=re.compile(r'(?:https?://(?:img\.nga\.178\.com|img4\.nga\.cn|pic3\.178\.com)/|(?:\./)?mon_\d{6}/)[^\s<>\[\]"?]+?\.(?:jpe?g|png|gif|webp)(?:\.medium\.jpg)?',re.I)


def urls(p):
    refs=pattern.findall(p['raw_bbcode'])+list(p.get('images') or [])
    refs.extend(a.get('url') or a.get('attachurl') for a in p.get('attachments') or [])
    for u in dict.fromkeys(refs):
        if not u:continue
        if u.startswith(('./','mon_')):u=BASE+u.removeprefix('./')
        if urlsplit(u).hostname in HOSTS:
            yield re.sub('^http:','https:',u)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def store_image(link,b):
    with Image.open(io.BytesIO(b)) as im:
        ext={'JPEG':'jpg','PNG':'png','GIF':'gif','WEBP':'webp'}[im.format]
        w,h=im.size
        im.verify()
    sha=digest(b)
    path=DIR/sha[:2]/(sha+'.'+ext)
    if not path.exists() or digest(path.read_bytes())!=sha:
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(b)
    return dict(file=path.relative_to(ROOT).as_posix(),sha256=sha,width=w,height=h,bytes=len(b),download=link)

 
def gallery(post,author,data):
    refs=list(dict.fromkeys(urls(post)))
    if not refs:return None
    key=post['record_key']
    path=DIR/'posts'/(digest(key.encode())+'.html')
    title=escape(str(author)+' · '+post['postdate'])
    parts=['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>'+title+'</title>',
           '<style>body{max-width:980px;margin:36px auto;padding:0 20px;background:#f3f6f7;color:#193847;font:17px/1.7 sans-serif}img{max-width:100%;display:block;margin:20px auto}article{white-space:pre-wrap;overflow-wrap:anywhere;background:white;padding:20px}small{color:#127064}</style>',
           '<small>NGA · '+escape(key)+'</small><h2>'+title+'</h2><article>'+escape(post.get('plain_text') or post['raw_bbcode'])+'</article>']
    seen=set()
    for u in refs:
        item=data.get(u,{})
        if 'file' in item:
            if item['file'] in seen:continue
            seen.add(item['file'])
            src='../'+item['file'].removeprefix('media/')
            parts.append(f'<a href="{src}"><img src="{src}" alt="原图"></a>')
        else:
            parts.append('<p>未能下载 · <a href="'+escape(u)+'">在线查看</a></p>')
    atomic_write(path,('\n'.join(parts)).encode())
    return path.relative_to(ROOT).as_posix(),len(seen)
