"""Sync the six primary authors, verify Excel and push only archive outputs."""
from pathlib import Path
import argparse, subprocess, json, datetime
from archive_store import DEFAULT_ROOT, write_archive, read_jsonl, load_archive, record_key
from wolf_excel import build, names, target

root=target.parent
def git(*args):
    return subprocess.check_output(['git',*args],cwd=root,text=True).strip()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--publish-only',action='store_true',help='Rebuild from existing originals without fetching NGA')
    parser.add_argument('--skill-dir',type=Path,help='Installed skill containing NGA caches')
    args=parser.parse_args()
    if git('branch','--show-current')!='main' or not git('remote','get-url','origin').removesuffix('.git').endswith('github.com/vectorAz/nga-alang-investing-notes'):
        raise SystemExit('Check repository and branch')
    if git('diff','--cached','--name-only'):
        raise SystemExit('Review staged changes first')
    if not args.publish_only:
        import update_thread as u
        if args.skill_dir:
            u.ROOT=args.skill_dir.resolve()
            u.REFS=u.ROOT/'references'
            u.SOURCES=u.REFS/'sources'
            u.CACHE=u.REFS/'raw-pages-v2'
        results=[]
        for uid in names:
            result=u.sync_source(47288722,uid,'op' if uid==150058 else 'priority_user',True,4)
            results.append(result)
            if not result['complete']:raise RuntimeError(f'Incomplete sync for {uid}')
        if args.skill_dir:
            previous={record_key(p):p['raw_bbcode'] for p in load_archive()}
            rows=[p for uid in names for p in read_jsonl(u.SOURCES/f'tid-47288722-uid-{uid}.jsonl')]
            write_archive([p for p in rows if previous.get(record_key(p))!=p['raw_bbcode']])
        status=dict(updated_at=datetime.datetime.now().astimezone().isoformat(),sources=results)
        (DEFAULT_ROOT/'primary-tail-refresh.json').write_bytes((json.dumps(status,ensure_ascii=False,indent=2)+'\n').encode())
    import asyncio,browser_media
    asyncio.run(browser_media.run())
    build()
    paths=['references/originals','wolf-history.xlsx','media']
    git('add','--',*paths)
    if git('diff','--cached','--name-only'):
        git('commit','-m','Refresh NGA originals and offline Excel timeline','--',*paths)
    git('push','origin','HEAD:main')
    if git('ls-remote','origin','refs/heads/main').split()[0]!=git('rev-parse','HEAD'):
        raise RuntimeError('Remote verification failed')
    missing=sum('error' in v for v in json.loads(browser_media.INDEX.read_text('utf8')).values())
    print('Unresolved image URLs:',missing)
    print('Published',git('rev-parse','HEAD'))

if __name__=='__main__':
    main()
