"""Rebuild the offline workbook from the verified archive."""
import json
from wolf_media import gallery,INDEX
from collections import defaultdict, Counter
from pathlib import Path
import math
from openpyxl import Workbook,load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font,Alignment,PatternFill
from archive_store import load_archive,verify_archive,DEFAULT_ROOT
from import_wolf_summary_csv import comparable

names={150058:'阿狼',67142257:'兰斯洛t',39700287:'PoW',60916468:'灰兔尾',67145714:'Plezl',65329649:'UID65329649'}
target=DEFAULT_ROOT.parents[1]/'wolf-history.xlsx'

def build():
    verify_archive()
    posts=load_archive()
    media=json.loads(INDEX.read_text('utf8'))
    groups=defaultdict(list)
    for p in posts:
        groups[str(p['authorid']),p['postdate'][:16]].append(p)
    pairs={}
    for group in groups.values():
        old=[p for p in group if p['record_key'].startswith('excel:')]
        site=[p for p in group if p['record_key'].startswith('post:')]
        if len(old)==len(site)==1:
            a,b=old[0],site[0]
            if comparable(a['raw_bbcode'])==comparable(b['raw_bbcode']) and a['raw_bbcode'].strip():
                pairs[a['record_key']]=b['record_key']
    main=[p for p in posts if p['record_key'] not in pairs]
    extra=[p for p in posts if p['record_key'] in pairs]
    book=Workbook(write_only=True)
    styles=[(Font(name='Microsoft YaHei',size=11,color=fg,bold=i==0),PatternFill('solid',fgColor=bg)) for i,(fg,bg) in enumerate([('FFFFFF','115466'),('183849','F0F6F8'),('183849','FFFFFF')])]
    align=Alignment(wrap_text=True,vertical='top')
    def sheet(title,widths,header):
        s=book.create_sheet(title)
        s.freeze_panes='C2'
        for k,v in zip('ABCDEFGHIJKL',widths):s.column_dimensions[k].width=v
        put(s,header,0)
        return s
    def put(s,values,i,pic=None):
        cells=[]
        for v in values:
            text='' if v is None else str(v)
            if len(text)>32767:raise ValueError('Excel cell too long')
            c=WriteOnlyCell(s,value=text)
            c.data_type='s'
            c.font,c.fill=styles[1+i%2 if i else 0]
            c.alignment=align
            if pic and len(cells)==2:
                c.hyperlink=pic[0]
            cells.append(c)
        s.append(cells)
    summary=sheet('概览',[22,20,22,22,24],['作者','UID','时间线条数','最早记录','最新记录'])
    for i,(uid,name) in enumerate(names.items(),1):
        subset=[p for p in main if int(p['authorid'])==uid]
        if subset:put(summary,[name,uid,len(subset),subset[0]['postdate'],subset[-1]['postdate']],i)
    put(summary,['全部','',len(main),main[0]['postdate'],main[-1]['postdate']],7)
    put(summary,['旧表重合记录','',len(extra),'见旧表对照页'],8)
    put(summary,['离线图片见 C 列','请保留 media 目录'],9)
    for title,rows in [('时间线',main),('旧表对照',extra)]:
        s=sheet(title,[22,16,18,78,82,15,15,15,55,24,49,49],['北京时间','作者','离线图片','阅读版','存档原文（含格式）','UID','TID','PID','原帖链接','来源','记录编号','对应时间线编号'])
        s.auto_filter.ref=f'A1:L{len(rows)+1}'
        for i,p in enumerate(rows,1):
            a=p['raw_bbcode']
            b=p.get('plain_text') or a
            key=p['record_key']
            s.row_dimensions[i+1].height=min(409,16+20*max(sum(max(1,math.ceil(len(l)/32)) for l in t.splitlines()) for t in (a,b)))
            pic=gallery(p,names.get(int(p['authorid'])),media)
            label=('查看 %s 张'%pic[1] if pic[1] else '未下载') if pic else ''
            put(s,[p['postdate'],names.get(int(p['authorid']),p.get('author')),label,b,a,p['authorid'],p.get('tid'),p.get('pid'),p.get('source_url'),p.get('import_batch') or p.get('source'),key,pairs.get(key)],i,pic)
    tmp=target.with_suffix('.tmp.xlsx')
    book.save(tmp)
    check=load_workbook(tmp,read_only=True)
    for title,rows in [('时间线',main),('旧表对照',extra)]:
        count=0
        for count,r in enumerate(check[title].iter_rows(min_row=2,values_only=True),1):
            p=rows[count-1]
            if (r[4] or '')!=p['raw_bbcode'] or r[10]!=p['record_key']:raise ValueError(p['record_key'])
        if count!=len(rows):raise ValueError(title)
    check.close()
    tmp.replace(target)
    print('verified',len(main),len(extra),Counter(p['authorid'] for p in main),target.stat().st_size)

if __name__=='__main__':
    build()
