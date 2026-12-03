#!/usr/bin/env python3
import html, math, re, urllib.request, urllib.error
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST=timezone(timedelta(hours=9)); OUT=Path('docs')
FEED='https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml'
CAT='https://www.data.jma.go.jp/eqev/data/daily_map/{date}.html'

def get(url):
 r=urllib.request.Request(url,headers={'User-Agent':'earthquake-daily-report/2.0'})
 with urllib.request.urlopen(r,timeout=40) as x:return x.read()
def txt(root,name):
 e=root.find('.//{*}'+name); return e.text.strip() if e is not None and e.text else ''
def mag(v):
 try:return float(v)
 except:return None
def irank(v):
 return {'1':1,'2':2,'3':3,'4':4,'5-':5,'5弱':5,'5+':6,'5強':6,'6-':7,'6弱':7,'6+':8,'6強':8,'7':9}.get(str(v),0)
def shell(title,body):
 return f'''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;max-width:980px;margin:auto;padding:24px;color:#172033;background:#f5f7fb}}a{{color:#075fc7}}.card{{background:#fff;border:1px solid #dfe5ef;border-radius:12px;padding:18px;margin:16px 0}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.metric{{background:#eef4fb;border-radius:9px;padding:12px}}.metric strong{{display:block;font-size:1.3rem;margin-top:4px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:8px;border-bottom:1px solid #e3e7ed;text-align:left}}th{{background:#eef4fb}}.note{{color:#586174;font-size:.9rem}}.warn{{background:#fff7dc;border-left:4px solid #d99a00;padding:12px}}</style></head><body>{body}</body></html>'''

def xml_events(day):
 root=ET.fromstring(get(FEED)); events={}
 for entry in root.findall('.//{*}entry'):
  link=entry.find('{*}link'); url=link.get('href') if link is not None else None
  if not url or '_VXSE53_' not in url:continue
  try:
   x=ET.fromstring(get(url)); h=x.find('.//{*}Head/{*}Title'); title=h.text.strip() if h is not None and h.text else ''
   if '遠地地震に関する情報' in title:continue
   ot=txt(x,'OriginTime'); t=datetime.fromisoformat(ot.replace('Z','+00:00')).astimezone(JST)
  except Exception as e: print('skip XML',url,e);continue
  if t.date()!=day:continue
  events[txt(x,'EventID') or ot]={'time':t,'place':txt(x,'Name') or '不明','m':txt(x,'Magnitude') or '-','i':txt(x,'MaxInt') or '-'}
 return sorted(events.values(),key=lambda x:x['time'])

LINE=re.compile(r"^\s*(\d{4})\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2}:\d{2})\s+([0-9.]+)\s+(\d{1,2})°\s*([0-9.]+)'([NS])\s+(\d{1,3})°\s*([0-9.]+)'([EW])\s+(\d+)\s+(-|[-+]?[0-9.]+)\s+(.+?)\s*$")
def parse_catalog(raw,day):
 s=raw.decode('utf-8','replace'); m=re.search(r'<pre[^>]*>(.*?)</pre>',s,re.I|re.S); s=m.group(1) if m else s
 s=re.sub(r'<(?:br|/p|/div|/li|/tr)[^>]*>','\n',s,flags=re.I); s=html.unescape(re.sub(r'<[^>]+>','',s)).replace('\u3000',' ')
 out=[]
 for line in s.splitlines():
  q=LINE.match(line)
  if not q:continue
  y,mo,d,hm,sec,lad,lam,lah,lod,lom,loh,dep,mv,place=q.groups()
  if (int(y),int(mo),int(d))!=(day.year,day.month,day.day):continue
  out.append({'time':hm,'depth':int(dep),'m':None if mv=='-' else float(mv),'place':place.strip()})
 if not out:raise ValueError('震源リストを解析できませんでした')
 return out

def stats(ms):
 bins=Counter(round(x,1) for x in ms); mc=min(x for x,n in bins.items() if n==max(bins.values()))
 use=[x for x in ms if x>=mc-1e-9]
 b=err=None
 if len(use)>=50:
  den=sum(use)/len(use)-(mc-.05)
  if den>0:
   b=math.log10(math.e)/den; mean=sum(use)/len(use)
   err=2.30*b*b*math.sqrt(sum((x-mean)**2 for x in use)/(len(use)*(len(use)-1)))
 energy=sum(10**(4.8+1.5*x) for x in ms); meq=(math.log10(energy)-4.8)/1.5
 return mc,b,err,len(use),energy,meq

def report_page(day,events):
 ms=[mag(e['m']) for e in events]; ms=[x for x in ms if x is not None]
 mx=max(events,key=lambda e:mag(e['m']) or -99,default=None); rows=''.join(f"<tr><td>{e['time']:%H:%M}</td><td>{html.escape(e['place'])}</td><td>{e['m']}</td><td>{e['i']}</td></tr>" for e in events) or '<tr><td colspan=4>対象情報なし</td></tr>'
 body=f'''<p><a href="../index.html">← トップ</a></p><h1>{day}の地震速報集計</h1><div class="grid"><div class="metric">情報発表地震<strong>{len(events)}件</strong></div><div class="metric">M5以上<strong>{sum(x>=5 for x in ms)}件</strong></div><div class="metric">最大震度3以上<strong>{sum(irank(e['i'])>=3 for e in events)}件</strong></div><div class="metric">最大規模<strong>{('M'+mx['m']+' '+html.escape(mx['place'])) if mx else '-'}</strong></div></div><div class="card"><table><tr><th>時刻</th><th>震央地名</th><th>M</th><th>最大震度</th></tr>{rows}</table></div><p class="note"><a href="https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml">気象庁防災情報XML</a>。遠地地震に関する情報は除外。</p>'''
 p=OUT/'reports';p.mkdir(parents=True,exist_ok=True);(p/f'{day}.html').write_text(shell(str(day),body),encoding='utf-8')

def catalog_page(day,recs):
 ms=[r['m'] for r in recs if r['m'] is not None];mc,b,be,n,en,meq=stats(ms);mx=max((r for r in recs if r['m'] is not None),key=lambda r:r['m']);places=Counter(r['place'] for r in recs)
 exp=int(math.floor(math.log10(en))); et=f'{en/10**exp:.2f} × 10<sup>{exp}</sup> J'; bt=f'{b:.2f} ± {be:.2f}' if b is not None else '標本不足'
 ranks=''.join(f'<tr><td>{html.escape(k)}</td><td>{v}</td></tr>' for k,v in places.most_common(10))
 body=f'''<p><a href="../index.html">← トップ</a></p><h1>{day}の震源活動</h1><div class="grid"><div class="metric">全震源<strong>{len(recs)}件</strong></div><div class="metric">M1以上<strong>{sum(x>=1 for x in ms)}件</strong></div><div class="metric">M3以上<strong>{sum(x>=3 for x in ms)}件</strong></div><div class="metric">最大規模<strong>M{mx['m']:.1f} {html.escape(mx['place'])}</strong></div></div><h2>地震活動指標</h2><div class="grid"><div class="metric">日合計相当規模<strong>M{meq:.2f}</strong></div><div class="metric">推定合計エネルギー<strong>{et}</strong></div><div class="metric">Mc<strong>{mc:.1f}</strong></div><div class="metric">b値<strong>{bt}</strong></div><div class="metric">b値標本数<strong>{n}件</strong></div></div><p class="warn">b値は当日全国分、Maximum Curvature法のMc以上で計算し、50件未満なら表示しません。</p><div class="card"><h2>震央地名別 上位10</h2><table><tr><th>震央地名</th><th>件数</th></tr>{ranks}</table></div><p class="note">エネルギーは log10 E[J] = 4.8 + 1.5M による概算。震源とMは暫定値(<a href="https://www.data.jma.go.jp/eqev/data/daily_map/index.html">気象庁震源リスト</a>)。</p>'''
 p=OUT/'catalog';p.mkdir(parents=True,exist_ok=True);(p/f'{day}.html').write_text(shell(str(day),body),encoding='utf-8')
 return {'count':len(recs),'max':f"M{mx['m']:.1f} {html.escape(mx['place'])}",'b':b,'meq':meq}

def main():
 now=datetime.now(JST);rd=(now-timedelta(days=1)).date();cd=(now-timedelta(days=2)).date();events=xml_events(rd);report_page(rd,events); summary=None
 try:summary=catalog_page(cd,parse_catalog(get(CAT.format(date=cd.strftime('%Y%m%d'))),cd))
 except Exception as e:print('warning: catalog not generated:',e)
 cb=''
 if summary:
  bt=f"{summary['b']:.2f}" if summary['b'] is not None else '標本不足';cb=f'''<div class="card"><h2>震源活動 {cd}</h2><div class="grid"><div class="metric">全震源<strong>{summary['count']}件</strong></div><div class="metric">最大規模<strong>{summary['max']}</strong></div><div class="metric">日合計相当規模<strong>M{summary['meq']:.2f}</strong></div><div class="metric">b値<strong>{bt}</strong></div></div><p><a href="catalog/{cd}.html">詳細を見る</a></p></div>'''
 body=f'''<h1>地震活動日報</h1><div class="card"><h2>前日速報 {rd}</h2><p>情報発表地震：<strong>{len(events)}件</strong></p><p><a href="reports/{rd}.html">詳細を見る</a></p></div>{cb}<p class="note">速報と震源カタログは対象日が異なります。</p>''';OUT.mkdir(exist_ok=True);(OUT/'index.html').write_text(shell('地震活動日報',body),encoding='utf-8')
if __name__=='__main__':main()
