#!/usr/bin/env python3
import html, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
JST=timezone(timedelta(hours=9)); FEED='https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml'; OUT=Path('docs')
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'earthquake-daily-report/1.0'})
    with urllib.request.urlopen(req,timeout=30) as r: return r.read()
def txt(root,name):
    e=root.find('.//{*}'+name); return e.text.strip() if e is not None and e.text else ''
def main():
    target=(datetime.now(JST)-timedelta(days=1)).date(); feed=ET.fromstring(get(FEED)); events={}
    for entry in feed.findall('.//{*}entry'):
        link = entry.find('{*}link')
        url = link.get('href') if link is not None else None
        if not url or '_VXSE53_' not in url: continue
        if not url: continue
        try: root=ET.fromstring(get(url)); origin=txt(root,'OriginTime'); dt=datetime.fromisoformat(origin.replace('Z','+00:00')).astimezone(JST)
        except Exception as e: print('skip',url,e); continue
        if dt.date()!=target: continue
        eid=txt(root,'EventID') or origin; place=txt(root,'Name') or '不明'; mag=txt(root,'Magnitude') or '-'; maxint=txt(root,'MaxInt') or '-'
        events[eid]={'time':dt,'place':place,'mag':mag,'maxint':maxint}
    rows=sorted(events.values(),key=lambda x:x['time'])
    def mf(x):
        try:return float(x['mag'])
        except:return -99
    maxeq=max(rows,key=mf,default=None); maxtext='-' if not maxeq else 'M%s %s'%(html.escape(maxeq['mag']),html.escape(maxeq['place']))
    tbody=''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'%(e['time'].strftime('%H:%M'),html.escape(e['place']),html.escape(e['mag']),html.escape(e['maxint'])) for e in rows) or '<tr><td colspan="4">対象情報なし</td></tr>'
    page='''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{d} 地震日報</title><style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:auto;padding:20px}}.cards{{display:flex;gap:12px;flex-wrap:wrap}}.card{{background:#eef3f8;border-radius:12px;padding:16px;min-width:180px}}table{{border-collapse:collapse;width:100%;margin-top:20px}}th,td{{border-bottom:1px solid #ddd;padding:9px;text-align:left}}</style><h1>地震活動日報 {d}</h1><div class="cards"><div class="card"><b>情報発表地震</b><br>{n}件</div><div class="card"><b>最大規模</b><br>{mx}</div></div><table><thead><tr><th>時刻(JST)</th><th>震央地名</th><th>M</th><th>最大震度</th></tr></thead><tbody>{rows}</tbody></table><p><small>出典: 気象庁 防災情報XML「震源・震度情報」。微小地震を含む全震源カタログではありません。</small></p></html>'''.format(d=target,n=len(rows),mx=maxtext,rows=tbody)
    OUT.mkdir(exist_ok=True); (OUT/(str(target)+'.html')).write_text(page,encoding='utf-8')
    files=sorted(OUT.glob('20??-??-??.html'),reverse=True); links=''.join('<li><a href="%s">%s</a></li>'%(f.name,f.stem) for f in files[:365])
    (OUT/'index.html').write_text('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>地震活動日報</title><style>body{font-family:system-ui,sans-serif;max-width:700px;margin:auto;padding:20px}li{margin:8px}</style><h1>地震活動日報</h1><p><a href="%s.html">最新日報: %s</a></p><h2>履歴</h2><ul>%s</ul></html>'%(target,target,links),encoding='utf-8')
    print('generated',target,len(rows),'events')
if __name__=='__main__': main()
