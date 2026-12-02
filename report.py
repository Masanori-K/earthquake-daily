#!/usr/bin/env python3
import html
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

JST = timezone(timedelta(hours=9))
XML_FEED_URL = "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
CATALOG_URL = "https://www.data.jma.go.jp/eqev/data/daily_map/{date}.html"
OUTPUT = Path("docs")
REPORTS = OUTPUT / "reports"
CATALOG = OUTPUT / "catalog"
USER_AGENT = "earthquake-daily-report/2.0"


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def find_text(root, name):
    element = root.find(".//{*}" + name)
    return element.text.strip() if element is not None and element.text else ""


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def intensity_rank(value):
    return {
        "1": 1, "2": 2, "3": 3, "4": 4,
        "5-": 5, "5弱": 5, "5+": 6, "5強": 6,
        "6-": 7, "6弱": 7, "6+": 8, "6強": 8, "7": 9,
    }.get(str(value), 0)


def page_shell(title, body):
    return f'''<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1100px;margin:auto;padding:20px;line-height:1.55;color:#17202a}}
a{{color:#075fa8}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
.card{{background:#eef3f8;border-radius:12px;padding:15px}}.warn{{background:#fff3cd}}.label{{display:block;font-weight:700;font-size:.92rem}}
.value{{font-size:1.45rem;font-weight:700}}table{{border-collapse:collapse;width:100%;margin-top:22px}}th,td{{border-bottom:1px solid #ddd;padding:8px;text-align:left}}th{{background:#f6f7f8}}
.note{{color:#555;font-size:.88rem}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:22px}}@media(max-width:700px){{.grid{{grid-template-columns:1fr}}th,td{{font-size:.87rem;padding:6px 4px}}}}
</style></head><body>{body}</body></html>'''


def build_previous_day(target):
    feed = ET.fromstring(download(XML_FEED_URL))
    events = {}
    excluded = 0
    for entry in feed.findall(".//{*}entry"):
        link = entry.find("{*}link")
        url = link.get("href") if link is not None else None
        if not url or "_VXSE53_" not in url:
            continue
        try:
            root = ET.fromstring(download(url))
            info_name = find_text(root, "InfoKindName")
            head_title_el = root.find(".//{*}Head/{*}Title")
            head_title = head_title_el.text.strip() if head_title_el is not None and head_title_el.text else ""
            if "遠地地震" in info_name or "遠地地震" in head_title:
                excluded += 1
                continue
            origin_text = find_text(root, "OriginTime")
            origin = datetime.fromisoformat(origin_text.replace("Z", "+00:00")).astimezone(JST)
        except Exception as error:
            print("XML skip:", url, error)
            continue
        if origin.date() != target:
            continue
        event_id = find_text(root, "EventID") or origin_text
        
        hypocenter_name_element = root.find(
            ".//{*}Earthquake/{*}Hypocenter/{*}Area/{*}Name"
        )
        hypocenter_name = (
            hypocenter_name_element.text.strip()
            if hypocenter_name_element is not None
            and hypocenter_name_element.text
            else "不明"
        )

        events[event_id] = {
            "time": origin, "place": find_text(root, "Name") or "不明",
            "mag": find_text(root, "Magnitude") or "-",
            "intensity": find_text(root, "MaxInt") or "-",
        }

    items = sorted(events.values(), key=lambda event: event["time"])
    m5 = sum(1 for event in items if number(event["mag"]) is not None and number(event["mag"]) >= 5)
    i3 = sum(1 for event in items if intensity_rank(event["intensity"]) >= 3)
    measured = [event for event in items if number(event["mag"]) is not None]
    largest = max(measured, key=lambda event: number(event["mag"]), default=None)
    largest_text = "-" if largest is None else f'M{html.escape(largest["mag"])}<br>{html.escape(largest["place"])}'
    rows = "".join(
        f'<tr><td>{e["time"]:%H:%M}</td><td>{html.escape(e["place"])}</td><td>{html.escape(e["mag"])}</td><td>{html.escape(e["intensity"])}</td></tr>'
        for e in items
    ) or '<tr><td colspan="4">対象情報なし</td></tr>'
    body = f'''<p><a href="../index.html">トップへ戻る</a></p><h1>{target} 前日の地震情報</h1>
<div class="cards"><div class="card"><span class="label">情報発表地震</span><span class="value">{len(items)}件</span></div>
<div class="card"><span class="label">最大規模</span><span class="value">{largest_text}</span></div>
<div class="card warn"><span class="label">M5.0以上</span><span class="value">{m5}件</span></div>
<div class="card warn"><span class="label">最大震度3以上</span><span class="value">{i3}件</span></div></div>
<table><thead><tr><th>時刻（JST）</th><th>震央地名</th><th>M</th><th>最大震度</th></tr></thead><tbody>{rows}</tbody></table>
<p class="note">出典：<a href="{XML_FEED_URL}">気象庁防災情報XML</a>。遠地地震に関する情報は除外しています。</p>'''
    REPORTS.mkdir(parents=True, exist_ok=True)
    filename = REPORTS / f"{target}.html"
    filename.write_text(page_shell(f"{target} 前日の地震情報", body), encoding="utf-8")
    print(f"previous day: {target}, {len(items)} events, distant excluded={excluded}")
    return {"date": target, "count": len(items), "m5": m5, "i3": i3, "largest": largest_text, "file": filename.name}


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)
    def text(self):
        return "".join(self.parts)


CATALOG_ROW = re.compile(
    r"^\s*(\d{4})\s+(\d{1,2})\s+(\d{1,2})\s+(\d{1,2}:\d{2})\s+([\d.]+)\s+"
    r"(\d+)°\s*([\d.]+)[′']N\s+(\d+)°\s*([\d.]+)[′']E\s+"
    r"(-?\d+)\s+(-|[-+]?\d+(?:\.\d+)?)\s+(.+?)\s*$"
)


def parse_catalog(raw):
    parser = TextExtractor()
    parser.feed(raw.decode("utf-8", errors="replace"))
    text = parser.text().replace("\u00a0", " ").replace("\r", "")
    events = []
    for line in text.split("\n"):
        match = CATALOG_ROW.match(re.sub(r"[ \t]+", " ", line))
        if not match:
            continue
        year, month, day, hm, sec, latd, latm, lond, lonm, depth, mag, place = match.groups()
        events.append({
            "time": f"{hm}:{float(sec):04.1f}",
            "latitude": float(latd) + float(latm) / 60,
            "longitude": float(lond) + float(lonm) / 60,
            "depth": int(depth), "mag": mag, "place": place.strip(),
        })
    return events


def build_catalog(target):
    source_url = CATALOG_URL.format(date=target.strftime("%Y%m%d"))
    try:
        items = parse_catalog(download(source_url))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            print("catalog unavailable:", target, source_url)
            return None
        raise
    if not items:
        print("catalog parse returned zero rows:", target, source_url)
        return None

    def count_at_least(threshold):
        return sum(1 for event in items if number(event["mag"]) is not None and number(event["mag"]) >= threshold)

    measured = [event for event in items if number(event["mag"]) is not None]
    largest = max(measured, key=lambda event: number(event["mag"]), default=None)
    largest_text = "-" if largest is None else f'M{html.escape(largest["mag"])}<br>{html.escape(largest["place"])}'
    deep = sum(1 for event in items if event["depth"] >= 100)
    areas = Counter(event["place"] for event in items).most_common(10)
    area_rows = "".join(f"<tr><td>{rank}</td><td>{html.escape(place)}</td><td>{count}</td></tr>" for rank, (place, count) in enumerate(areas, 1))
    notable = sorted(measured, key=lambda event: number(event["mag"]), reverse=True)[:30]
    event_rows = "".join(
        f'<tr><td>{e["time"]}</td><td>{html.escape(e["place"])}</td><td>{html.escape(e["mag"])}</td><td>{e["depth"]}</td><td>{e["latitude"]:.2f}</td><td>{e["longitude"]:.2f}</td></tr>'
        for e in notable
    )
    body = f'''<p><a href="../index.html">トップへ戻る</a></p><h1>{target} 震源活動</h1>
<div class="cards"><div class="card"><span class="label">全震源</span><span class="value">{len(items)}件</span></div>
<div class="card"><span class="label">M1.0以上</span><span class="value">{count_at_least(1)}件</span></div>
<div class="card"><span class="label">M2.0以上</span><span class="value">{count_at_least(2)}件</span></div>
<div class="card warn"><span class="label">M3.0以上</span><span class="value">{count_at_least(3)}件</span></div>
<div class="card warn"><span class="label">M5.0以上</span><span class="value">{count_at_least(5)}件</span></div>
<div class="card"><span class="label">最大規模</span><span class="value">{largest_text}</span></div>
<div class="card"><span class="label">深さ100km以上</span><span class="value">{deep}件</span></div></div>
<div class="grid"><section><h2>震央地名別 上位10</h2><table><thead><tr><th>順位</th><th>震央地名</th><th>件数</th></tr></thead><tbody>{area_rows}</tbody></table></section>
<section><h2>マグニチュード上位30</h2><table><thead><tr><th>時刻</th><th>震央地名</th><th>M</th><th>深さ</th><th>緯度</th><th>経度</th></tr></thead><tbody>{event_rows}</tbody></table></section></div>
<p class="note">出典：<a href="{source_url}">気象庁「震源リスト」</a>。震源位置とマグニチュードは暫定値で、変更される場合があります。M未決定（-）は全震源数には含め、M別件数から除外しています。</p>'''
    CATALOG.mkdir(parents=True, exist_ok=True)
    filename = CATALOG / f"{target}.html"
    filename.write_text(page_shell(f"{target} 震源活動", body), encoding="utf-8")
    print(f"catalog: {target}, {len(items)} events")
    return {"date": target, "count": len(items), "m1": count_at_least(1), "m2": count_at_least(2), "m3": count_at_least(3), "m5": count_at_least(5), "largest": largest_text, "file": filename.name}


def history_links(directory, prefix):
    files = sorted(directory.glob("20??-??-??.html"), reverse=True)[:31] if directory.exists() else []
    return "".join(f'<li><a href="{prefix}/{file.name}">{file.stem}</a></li>' for file in files)


def build_index(report, catalog):
    catalog_card = '<div class="card"><span class="label">震源活動</span><span class="value">取得待ち</span></div>'
    if catalog:
        catalog_card = f'''<div class="card"><span class="label">2日前の震源活動 {catalog["date"]}</span><span class="value">全{catalog["count"]}件</span><p>M3以上 {catalog["m3"]}件 / M5以上 {catalog["m5"]}件</p><p><a href="catalog/{catalog["file"]}">詳細を見る</a></p></div>'''
    body = f'''<h1>地震活動日報</h1><div class="cards">
<div class="card"><span class="label">前日の地震情報 {report["date"]}</span><span class="value">{report["count"]}件</span><p>M5以上 {report["m5"]}件 / 最大震度3以上 {report["i3"]}件</p><p><a href="reports/{report["file"]}">詳細を見る</a></p></div>
{catalog_card}</div><div class="grid"><section><h2>前日情報の履歴</h2><ul>{history_links(REPORTS, "reports")}</ul></section><section><h2>震源活動の履歴</h2><ul>{history_links(CATALOG, "catalog")}</ul></section></div>'''
    OUTPUT.mkdir(exist_ok=True)
    (OUTPUT / "index.html").write_text(page_shell("地震活動日報", body), encoding="utf-8")


def main():
    now = datetime.now(JST)
    report = build_previous_day((now - timedelta(days=1)).date())
    catalog = build_catalog((now - timedelta(days=2)).date())
    build_index(report, catalog)


if __name__ == "__main__":
    main()
