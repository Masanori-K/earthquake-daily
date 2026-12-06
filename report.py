#!/usr/bin/env python3
import html
import math
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
OUT = Path("docs")
FEED = "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
CAT = "https://www.data.jma.go.jp/eqev/data/daily_map/{date}.html"


def get(url):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "earthquake-daily-report/2.1"},
    )
    with urllib.request.urlopen(req, timeout=40) as res:
        return res.read()


def txt(root, name):
    e = root.find(".//{*}" + name)
    return e.text.strip() if e is not None and e.text else ""


def mag(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def irank(v):
    return {
        "1": 1,
        "2": 2,
        "3": 3,
        "4": 4,
        "5-": 5,
        "5弱": 5,
        "5+": 6,
        "5強": 6,
        "6-": 7,
        "6弱": 7,
        "6+": 8,
        "6強": 8,
        "7": 9,
    }.get(str(v), 0)


def shell(title, body):
    return f'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body{{font-family:-apple-system,BlinkMacSystemFont,"Times New Roman",sans-serif;max-width:980px;margin:auto;padding:24px;color:#172033;background:#f5f7fb}}
a{{color:#075fc7}}
.card{{background:#fff;border:1px solid #dfe5ef;border-radius:12px;padding:18px;margin:16px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.metric{{background:#eef4fb;border-radius:9px;padding:12px}}
.metric strong{{display:block;font-size:1.3rem;margin-top:4px}}
.metric span{{display:block;color:#586174;font-size:.85rem;margin-top:3px}}
table{{width:100%;border-collapse:collapse}}
th,td{{padding:8px;border-bottom:1px solid #e3e7ed;text-align:left}}
th{{background:#eef4fb}}
.note{{color:#586174;font-size:.9rem}}
.warn{{background:#fff7dc;border-left:4px solid #d99a00;padding:12px}}
</style>
</head>
<body>{body}</body>
</html>'''


def xml_events(day):
    root = ET.fromstring(get(FEED))
    events = {}
    for entry in root.findall(".//{*}entry"):
        link = entry.find("{*}link")
        url = link.get("href") if link is not None else None
        if not url or "_VXSE53_" not in url:
            continue
        try:
            x = ET.fromstring(get(url))
            h = x.find(".//{*}Head/{*}Title")
            title = h.text.strip() if h is not None and h.text else ""
            h = x.find(".//{*}Head/{*}Title")
            title = h.text.strip() if h is not None and h.text else ""
            info_kind_name = txt(x, "InfoKindName")
            
            if (
                "遠地地震" in title
                or "遠地地震" in info_kind_name
            ):
                continue
            ot = txt(x, "OriginTime")
            t = datetime.fromisoformat(ot.replace("Z", "+00:00")).astimezone(JST)
        except Exception as e:
            print("skip XML", url, e)
            continue
        if t.date() != day:
            continue
        hypocenter_name_element = x.find(
            ".//{*}Earthquake/{*}Hypocenter/{*}Area/{*}Name"
        )
        
        hypocenter_name = (
            hypocenter_name_element.text.strip()
            if hypocenter_name_element is not None
            and hypocenter_name_element.text
            else "不明"
        )

        depth = "-"
        for elem in x.iter():
            if elem.tag.endswith("Coordinate"):
                desc = elem.get("description", "")
                desc2 = desc.translate(str.maketrans(
                    "０１２３４５６７８９ｋｍ",
                    "0123456789km"
                ))
                if "ごく浅い" in desc2:
                    depth = "ごく浅い"
                else:
                    m = re.search(r"深さ\s*([0-9]+)\s*km", desc2)
                    if m:
                        depth = f"{m.group(1)}km"
                break
                
        events[txt(x, "EventID") or ot] = {
            "time": t,
            "place": hypocenter_name,
            "depth": depth,
            "m": txt(x, "Magnitude") or "-",
            "i": txt(x, "MaxInt") or "-",
        }
    return sorted(events.values(), key=lambda x: x["time"])


LINE = re.compile(
    r"^\s*(\d{4})\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2}:\d{2})\s+"
    r"([0-9.]+)\s+(\d{1,2})°\s*([0-9.]+)'([NS])\s+"
    r"(\d{1,3})°\s*([0-9.]+)'([EW])\s+(\d+)\s+"
    r"(-|[-+]?[0-9.]+)\s+(.+?)\s*$"
)


def parse_catalog(raw, day):
    s = raw.decode("utf-8", "replace")
    m = re.search(r"<pre[^>]*>(.*?)</pre>", s, re.I | re.S)
    s = m.group(1) if m else s
    s = re.sub(r"<(?:br|/p|/div|/li|/tr)[^>]*>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\u3000", " ")

    out = []
    for line in s.splitlines():
        q = LINE.match(line)
        if not q:
            continue
        y, mo, d, hm, sec, lad, lam, lah, lod, lom, loh, dep, mv, place = q.groups()
        if (int(y), int(mo), int(d)) != (day.year, day.month, day.day):
            continue
        out.append({
            "time": hm,
            "depth": int(dep),
            "m": None if mv == "-" else float(mv),
            "place": place.strip(),
        })

    if not out:
        raise ValueError(f"{day}: 震源リストを解析できませんでした")
    return out


def catalog_records(day):
    url = CAT.format(date=day.strftime("%Y%m%d"))
    return parse_catalog(get(url), day)


def previous_30day_counts(day):
    counts = []
    failures = []

    for i in range(1, 31):
        target = day - timedelta(days=i)
        try:
            counts.append((target, len(catalog_records(target))))
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            failures.append((target, str(e)))
            print("warning: 30-day source skipped:", target, e)
        time.sleep(0.2)

    return counts, failures


def activity_stats(recs):
    ms = [r["m"] for r in recs if r["m"] is not None]
    if not ms:
        raise ValueError("有効なマグニチュードがありません")

    energies = [10 ** (4.8 + 1.5 * m) for m in ms]
    energy = sum(energies)
    meq = (math.log10(energy) - 4.8) / 1.5
    max_energy_ratio = max(energies) / energy * 100

    places = Counter(r["place"] for r in recs)
    top_place, top_count = places.most_common(1)[0]
    concentration = top_count / len(recs) * 100

    return {
        "ms": ms,
        "energy": energy,
        "meq": meq,
        "max_energy_ratio": max_energy_ratio,
        "places": places,
        "top_place": top_place,
        "top_count": top_count,
        "concentration": concentration,
    }


def report_page(day, events):
    ms = [mag(e["m"]) for e in events]
    ms = [x for x in ms if x is not None]
    mx = max(events, key=lambda e: mag(e["m"]) or -99, default=None)
    rows = "".join(
        f"<tr>"
        f"<td>{e['time']:%H:%M}</td>"
        f"<td>{html.escape(e['place'])}</td>"
        f"<td>{e['depth']}</td>"
        f"<td>{e['m']}</td>"
        f"<td>{e['i']}</td>"
        f"</tr>"
        for e in events
    ) or "<tr><td colspan=\"5\">対象情報なし</td></tr>"

    max_text = f"M{mx['m']} {html.escape(mx['place'])}" if mx else "-"
    body = f'''<p><a href="../index.html">← トップ</a></p>
<h1>{day}の地震速報集計</h1>
<div class="grid">
<div class="metric">情報発表地震<strong>{len(events)}件</strong></div>
<div class="metric">M5以上<strong>{sum(x >= 5 for x in ms)}件</strong></div>
<div class="metric">最大震度3以上<strong>{sum(irank(e['i']) >= 3 for e in events)}件</strong></div>
<div class="metric">最大規模<strong>{max_text}</strong></div>
</div>
<div class="card"><table>
<tr><th>時刻</th><th>震央地名</th><th>深さ</th><th>M</th><th>最大震度</th></tr>{rows}
</table></div>
<p class="note"><a href="{FEED}">気象庁防災情報XML</a>。遠地地震に関する情報は除外。</p>'''

    p = OUT / "reports"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{day}.html").write_text(shell(str(day), body), encoding="utf-8")


def catalog_page(day, recs, past_counts, failures):
    st = activity_stats(recs)
    ms = st["ms"]
    mx = max((r for r in recs if r["m"] is not None), key=lambda r: r["m"])

    if past_counts:
        mean_count = sum(count for _, count in past_counts) / len(past_counts)
        mean_ratio = len(recs) / mean_count * 100 if mean_count > 0 else None
    else:
        mean_count = None
        mean_ratio = None

    ratio_text = f"{mean_ratio:.1f}%" if mean_ratio is not None else "算出不能"
    if mean_count is not None:
        ratio_sub = f"直前{len(past_counts)}日平均 {mean_count:.1f}件"
    else:
        ratio_sub = "比較対象日を取得できませんでした"

    ranks = "".join(
        f"<tr><td>{html.escape(place)}</td><td>{count}</td></tr>"
        for place, count in st["places"].most_common(5)
    )

    warning = ""
    if failures:
        warning = (
            f'<p class="warn">直前30日のうち{len(failures)}日を取得できなかったため、'
            f'{len(past_counts)}日平均で算出しています。</p>'
        )

    body = f'''<p><a href="../index.html">← トップ</a></p>
<h1>{day}の震源活動</h1>
<div class="grid">
<div class="metric">全震源<strong>{len(recs)}件</strong></div>
<div class="metric">M0.7以上<strong>{sum(x >= 0.7 for x in ms)}件</strong></div>
<div class="metric">M1.7以上<strong>{sum(x >= 1.7 for x in ms)}件</strong></div>
<div class="metric">最大規模<strong>M{mx['m']:.1f} {html.escape(mx['place'])}</strong></div>
</div>
<h2>地震活動指標</h2>
<div class="grid">
<div class="metric">日合計相当規模<strong>M{st['meq']:.2f}</strong></div>
<div class="metric">最大地震寄与率<strong>{st['max_energy_ratio']:.1f}%</strong></div>
<div class="metric">活動集中度<strong>{st['concentration']:.1f}%</strong><span>{html.escape(st['top_place'])} {st['top_count']}件</span></div>
<div class="metric">30日平均比<strong>{ratio_text}</strong><span>{ratio_sub}</span></div>
</div>
{warning}
<p class="note">日合計相当規模は各地震の放出エネルギーを合算した単一地震相当のM。最大地震寄与率は総エネルギーに占める最大地震1個の割合。活動集中度は全震源に占める最多震央地名の割合。30日平均比は当日の全震源数を直前30日の日平均件数で除した値。</p>
<div class="card"><h2>震央地名別 上位5地点</h2><table>
<tr><th>震央地名</th><th>件数</th></tr>{ranks}
</table></div>
<p class="note">エネルギーは log10 E[J] = 4.8 + 1.5M による概算。震源とMは暫定値（<a href="https://www.data.jma.go.jp/eqev/data/daily_map/index.html">気象庁震源リスト</a>）。</p>'''

    p = OUT / "catalog"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{day}.html").write_text(shell(str(day), body), encoding="utf-8")

    return {
        "count": len(recs),
        "m1": sum(x >= 0.7 for x in ms),
        "m2": sum(x >= 1.7 for x in ms),
        "max": f"M{mx['m']:.1f} {html.escape(mx['place'])}",
        "meq": st["meq"],
        "max_energy_ratio": st["max_energy_ratio"],
        "concentration": st["concentration"],
        "top_place": html.escape(st["top_place"]),
        "top_count": st["top_count"],
        "mean_ratio": mean_ratio,
        "mean_count": mean_count,
        "mean_days": len(past_counts),
    }


def main():
    now = datetime.now(JST)
    rd = (now - timedelta(days=1)).date()
    cd = (now - timedelta(days=2)).date()

    events = xml_events(rd)
    report_page(rd, events)

    summary = None
    try:
        recs = catalog_records(cd)
        past_counts, failures = previous_30day_counts(cd)
        summary = catalog_page(cd, recs, past_counts, failures)
    except Exception as e:
        print("warning: catalog not generated:", e)

    cb = ""
    if summary:
        ratio_text = (
            f"{summary['mean_ratio']:.1f}%"
            if summary["mean_ratio"] is not None
            else "算出不能"
        )
        ratio_sub = (
            f"直前{summary['mean_days']}日平均 {summary['mean_count']:.1f}件"
            if summary["mean_count"] is not None
            else ""
        )
        cb = f'''<div class="card">
<h2>地震活動 {cd}</h2>
<div class="grid">
<div class="metric">全震源<strong>{summary['count']}件</strong></div>
<div class="metric">M0.7以上<strong>{summary['m1']}件</strong></div>
<div class="metric">M1.7以上<strong>{summary['m2']}件</strong></div>
<div class="metric">最大規模<strong>{summary['max']}</strong></div>
</div>
<!--
<h3>地震活動指標</h3>
<div class="grid">
<div class="metric">日合計相当規模<strong>M{summary['meq']:.2f}</strong></div>
<div class="metric">最大地震寄与率<strong>{summary['max_energy_ratio']:.1f}%</strong></div>
<div class="metric">活動集中度<strong>{summary['concentration']:.1f}%</strong><span>{summary['top_place']} {summary['top_count']}件</span></div>
<div class="metric">30日平均比<strong>{ratio_text}</strong><span>{ratio_sub}</span></div>
</div>
-->
<p><a href="catalog/{cd}.html">詳細を見る</a></p>
</div>'''

    body = f'''<h1>地震活動日報</h1>
<div class="card">
<h2>前日速報 {rd}</h2>
<p>情報発表地震：<strong>{len(events)}件</strong></p>
<p><a href="reports/{rd}.html">詳細を見る</a></p>
</div>
{cb}
<p class="note">速報と地震活動は対象日が異なります。</p>'''

    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(
        shell("地震活動日報", body),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
