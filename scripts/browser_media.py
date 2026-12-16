import asyncio
from playwright.async_api import async_playwright
from wolf_media import *

async def run():
    posts=load_archive()
    posts.extend(r['previous_record'] for r in read_jsonl(DEFAULT_ROOT/'revisions.jsonl'))
    data=json.loads(INDEX.read_text('utf8')) if INDEX.exists() else {}
    queue=asyncio.Queue()
    refs=set(u for p in posts for u in urls(p))|set(data)
    for u in sorted(refs,reverse=True):
        item=data.get(u,{})
        if 'file' not in item or not (ROOT/item['file']).exists() or digest((ROOT/item['file']).read_bytes())!=item['sha256']:
            queue.put_nowait(u)
    def save():
        atomic_write(INDEX,(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
        print(queue.qsize(),sum('file' in v for v in data.values()),flush=True)
    if queue.empty():return
    async with async_playwright() as pw:
        browser=await pw.chromium.launch(channel='msedge')
        ctx=await browser.new_context()
        async def worker():
            page=await ctx.new_page()
            while not queue.empty():
                u=queue.get_nowait()
                url=u if '/attachments/' not in u else re.sub('https://(?:img.nga.178.com|img4.nga.cn)/','https://img.nga.cn/',u)
                choices=[url.removesuffix('.medium.jpg'),url]
                if url.endswith('.jp_'):choices.append(url[:-1]+'g')
                if url.endswith('.jpg') and '/attachments/' in url:choices.append(url+'.medium.jpg')
                for link in dict.fromkeys(choices):
                    try:
                        r=await page.goto(link,referer='https://bbs.nga.cn/',timeout=12000)
                        if not r.ok:raise ValueError(str(r.status))
                        b=await r.body()
                        data[u]=store_image(link,b)
                        break
                    except Exception as e:
                        data[u]={'error':str(e).splitlines()[0][:120]}
                        await page.close()
                        page=await ctx.new_page()
                if queue.qsize()%100==0:save()
        await asyncio.gather(*(worker() for _ in range(5)))
        await browser.close()
    save()

if __name__=='__main__':asyncio.run(run())
