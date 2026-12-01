#!/usr/bin/env python3
import html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
FEED_URL = "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
OUTPUT_DIRECTORY = Path("docs")


def download(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "earthquake-daily-report/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def find_text(root, element_name):
    element = root.find(".//{*}" + element_name)
    if element is None or not element.text:
        return ""
    return element.text.strip()


def parse_magnitude(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def intensity_rank(value):
    ranks = {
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
    }
    return ranks.get(str(value), 0)


def main():
    target_date = (datetime.now(JST) - timedelta(days=1)).date()
    feed = ET.fromstring(download(FEED_URL))
    events = {}

    for entry in feed.findall(".//{*}entry"):
        link = entry.find("{*}link")
        url = link.get("href") if link is not None else None

        if not url or "_VXSE53_" not in url:
            continue
        
        try:
            root = ET.fromstring(download(url))
            head_title_element = root.find(
                ".//{*}Head/{*}Title"
            )
            head_title = (
                head_title_element.text.strip()
                if head_title_element is not None
                and head_title_element.text
                else ""
            )
            if "遠地地震に関する情報" in head_title:
                print(
                    "exclude distant earthquake:",
                    head_title,
                    url,
                )
                continue
                
            origin_text = find_text(root, "OriginTime")
            origin_time = datetime.fromisoformat(
                origin_text.replace("Z", "+00:00")
            ).astimezone(JST)
        except Exception as error:
            print("skip", url, error)
            continue

        if origin_time.date() != target_date:
            continue

        event_id = find_text(root, "EventID") or origin_text

        events[event_id] = {
            "time": origin_time,
            "place": find_text(root, "Name") or "不明",
            "magnitude": find_text(root, "Magnitude") or "-",
            "maximum_intensity": find_text(root, "MaxInt") or "-",
        }

    event_list = sorted(
        events.values(),
        key=lambda event: event["time"],
    )

    m5_count = sum(
        1
        for event in event_list
        if parse_magnitude(event["magnitude"]) is not None
        and parse_magnitude(event["magnitude"]) >= 5.0
    )

    intensity3_count = sum(
        1
        for event in event_list
        if intensity_rank(event["maximum_intensity"]) >= 3
    )

    magnitude_events = [
        event
        for event in event_list
        if parse_magnitude(event["magnitude"]) is not None
    ]

    largest = max(
        magnitude_events,
        key=lambda event: parse_magnitude(event["magnitude"]),
        default=None,
    )

    if largest is None:
        largest_text = "-"
    else:
        largest_text = (
            "M"
            + html.escape(largest["magnitude"])
            + "<br>"
            + html.escape(largest["place"])
        )

    rows = "".join(
        "<tr>"
        f"<td>{event['time']:%H:%M}</td>"
        f"<td>{html.escape(event['place'])}</td>"
        f"<td>{html.escape(event['magnitude'])}</td>"
        f"<td>{html.escape(event['maximum_intensity'])}</td>"
        "</tr>"
        for event in event_list
    )

    if not rows:
        rows = '<tr><td colspan="4">対象情報なし</td></tr>'

    page = f'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{target_date} 近地地震活動日報</title>
<style>
body {{
  font-family: system-ui, sans-serif;
  max-width: 1000px;
  margin: auto;
  padding: 20px;
  line-height: 1.5;
  color: #17202a;
}}
.cards {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}}
.card {{
  background: #eef3f8;
  border-radius: 12px;
  padding: 16px;
}}
.warning {{
  background: #fff3cd;
}}
.label {{
  display: block;
  margin-bottom: 6px;
  font-weight: 700;
}}
.number {{
  font-size: 1.5rem;
  font-weight: 700;
}}
table {{
  border-collapse: collapse;
  width: 100%;
  margin-top: 24px;
}}
th, td {{
  border-bottom: 1px solid #ddd;
  padding: 9px;
  text-align: left;
}}
th {{
  background: #f7f7f7;
}}
small {{
  color: #555;
}}
</style>
</head>
<body>
<h1>{target_date}の近地地震</h1>

<div class="cards">
  <div class="card">
    <span class="label">情報発表地震</span>
    <span class="number">{len(event_list)}件</span>
  </div>

  <div class="card">
    <span class="label">最大規模</span>
    <span class="number">{largest_text}</span>
  </div>

  <div class="card warning">
    <span class="label">M5.0以上</span>
    <span class="number">{m5_count}件</span>
  </div>

  <div class="card warning">
    <span class="label">最大震度3以上</span>
    <span class="number">{intensity3_count}件</span>
  </div>
</div>

<table>
<thead>
<tr>
  <th>時刻（JST）</th>
  <th>震央地名</th>
  <th>M</th>
  <th>最大<br>震度</th>
</tr>
</thead>
<tbody>
{rows}
</tbody>
</table>

<p>
<small>
出典：<a href="https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml">気象庁防災情報XML「震源・震度情報」</a>
</small>
</p>
</body>
</html>
'''

    OUTPUT_DIRECTORY.mkdir(exist_ok=True)

    daily_name = f"{target_date}.html"

    (OUTPUT_DIRECTORY / daily_name).write_text(
        page,
        encoding="utf-8",
    )

    index_page = f'''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url={daily_name}">
<title>地震活動日報</title>
</head>
<body>
<p>
<a href="{daily_name}">
{target_date}の地震活動日報
</a>
</p>
</body>
</html>
'''

    (OUTPUT_DIRECTORY / "index.html").write_text(
        index_page,
        encoding="utf-8",
    )

    print(
        f"generated {target_date}: {len(event_list)} events; "
        f"M5.0+={m5_count}; "
        f"intensity3+={intensity3_count}"
    )


if __name__ == "__main__":
    main()
