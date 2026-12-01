#!/usr/bin/env python3

import html
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path


JST = timezone(timedelta(hours=9))

FEED_URL = (
    "https://www.data.jma.go.jp/developer/xml/feed/eqvol_l.xml"
)

OUTPUT_DIRECTORY = Path("docs")


def download(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "earthquake-daily-report/1.0"
        },
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def find_text(root, element_name):
    element = root.find(".//{*}" + element_name)

    if element is None or not element.text:
        return ""

    return element.text.strip()


def magnitude_as_float(event):
    try:
        return float(event["magnitude"])
    except (TypeError, ValueError):
        return None


def intensity_rank(intensity):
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

    return ranks.get(str(intensity), 0)


def main():
    target_date = (
        datetime.now(JST) - timedelta(days=1)
    ).date()

    feed = ET.fromstring(download(FEED_URL))

    events = {}

    for entry in feed.findall(".//{*}entry"):
        link = entry.find("{*}link")

        if link is None:
            continue

        url = link.get("href")

        if not url or "_VXSE53_" not in url:
            continue

        try:
            root = ET.fromstring(download(url))

            origin_time_text = find_text(
                root,
                "OriginTime",
            )

            origin_time = datetime.fromisoformat(
                origin_time_text.replace(
                    "Z",
                    "+00:00",
                )
            ).astimezone(JST)

        except Exception as error:
            print("skip", url, error)
            continue

        if origin_time.date() != target_date:
            continue

        event_id = (
            find_text(root, "EventID")
            or origin_time_text
        )

        place = (
            find_text(root, "Name")
            or "不明"
        )

        magnitude = (
            find_text(root, "Magnitude")
            or "-"
        )

        maximum_intensity = (
            find_text(root, "MaxInt")
            or "-"
        )

        events[event_id] = {
            "time": origin_time,
            "place": place,
            "magnitude": magnitude,
            "maximum_intensity": maximum_intensity,
        }

    event_list = sorted(
        events.values(),
        key=lambda event: event["time"],
    )

    magnitude_5_or_higher_count = sum(
        1
        for event in event_list
        if magnitude_as_float(event) is not None
        and magnitude_as_float(event) >= 5.0
    )

    intensity_3_or_higher_count = sum(
        1
        for event in event_list
        if intensity_rank(
            event["maximum_intensity"]
        ) >= 3
    )

    events_with_magnitude = [
        event
        for event in event_list
        if magnitude_as_float(event) is not None
    ]

    largest_event = max(
        events_with_magnitude,
        key=magnitude_as_float,
        default=None,
    )

    if largest_event is None:
        largest_event_text = "-"
    else:
        largest_event_text = (
            "M"
            + html.escape(
                largest_event["magnitude"]
            )
            + " "
            + html.escape(
                largest_event["place"]
            )
        )

    table_rows = ""

    for event in event_list:
        table_rows += (
            "<tr>"
            "<td>"
            + event["time"].strftime("%H:%M")
            + "</td>"
            "<td>"
            + html.escape(event["place"])
            + "</td>"
            "<td>"
            + html.escape(event["magnitude"])
            + "</td>"
            "<td>"
            + html.escape(
                event["maximum_intensity"]
            )
            + "</td>"
            "</tr>"
        )

    if not table_rows:
        table_rows = (
            '<tr>'
            '<td colspan="4">'
            '対象情報なし'
            '</td>'
            '</tr>'
        )

    page = f"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta
    name="viewport"
    content="width=device-width"
  >
  <title>{target_date} 地震活動日報</title>

  <style>
    body {{
      font-family: system-ui, sans-serif;
      max-width: 1000px;
      margin: auto;
      padding: 20px;
      line-height: 1.5;
      color: #17202a;
    }}

    h1 {{
      margin-bottom: 20px;
    }}

    .cards {{
      display: grid;
      grid-template-columns:
        repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
    }}

    .card {{
      background: #eef3f8;
      border-radius: 12px;
      padding: 16px;
    }}

    .card strong {{
      display: block;
      margin-bottom: 6px;
      font-size: 0.95rem;
    }}

    .number {{
      font-size: 1.65rem;
      font-weight: 700;
    }}

    .warning {{
      background: #fff3cd;
    }}

    table {{
      border-collapse: collapse;
      width: 100%;
      margin-top: 24px;
    }}

    th,
    td {{
      border-bottom: 1px solid #dddddd;
      padding: 9px;
      text-align: left;
    }}

    th {{
      background: #f7f7f7;
    }}

    small {{
      color: #555555;
    }}

    @media (max-width: 600px) {{
      th,
      td {{
        padding: 7px 5px;
        font-size: 0.9rem;
      }}
    }}
  </style>
</head>
