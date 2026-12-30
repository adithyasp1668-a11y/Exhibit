"""Static offline reports. No scripts, remote assets or local credentials."""
from html import escape
import json
from pathlib import Path
import time
from uuid import uuid4

from telemetry import ROOT, utc

OUTPUT = ROOT.parent / ".work" / "ops-reports"


def cell(value):
    if value is None:
        return "Unavailable"
    if isinstance(value, float):
        return f"{value:,.4f}".rstrip("0").rstrip(".")
    return escape(str(value))


def render(doc):
    parts = ['''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>EXHIBIT | Lab report</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1220px;padding:3vw;font:16px/1.5 system-ui;color:#173047;background:#f4f7fa}
header{background:#102e43;color:#fff;padding:28px;border-radius:16px;border-left:6px solid #20bba0}
b{letter-spacing:.15em;color:#83ebda}h1{line-height:1.2;margin:18px 0 8px}
article{background:white;border:1px solid #d7e0e7;border-radius:12px;margin:16px 0;overflow:auto}
summary{font-weight:650;padding:15px 20px;cursor:pointer}small{font-weight:500;color:#476072}
p{max-width:90ch}table{border-collapse:collapse;min-width:100%;font-size:14px;text-align:left;font-variant-numeric:tabular-nums}
th,td{padding:9px 16px;border-top:1px solid #e0e9ee;white-space:nowrap}
th{background:#e7f0f4}tr:nth-child(even){background:#f7fafc}
em{color:#994012;font-style:normal}section{padding:18px}
@media print{body{padding:0;font-size:12px}th,td{font-size:9px;padding:4px}tr{break-inside:avoid}article{overflow:visible}}
</style></head><body><header><b>EXHIBIT &nbsp; / &nbsp; BOUTIQUE LAB</b>''',
             "<h1>" + cell(doc["title"]) + "</h1>", cell(doc["subtitle"]), "</header>"]
    for note in doc["notes"]:
        parts.append("<p>" + cell(note) + "</p>")
    for key, group in doc["sections"].items():
        rows = group["rows"]
        state = cell(group["state"])
        tag = "small" if state in ("ok", "empty") else "em"
        parts.append(f'<article><details open><summary>{cell(key).replace("_"," ").title()} &nbsp; '
                     f'<{tag}>{state} · {len(rows)} rows</{tag}></summary>')
        if rows:
            keys = list(rows[0])
            parts.append("<table><thead><tr>" + "".join("<th>"+cell(k).replace("_"," ")+"</th>"
                                                       for k in keys) + "</tr></thead><tbody>")
            for row in rows:
                parts.append("<tr>"+"".join("<td>"+cell(row[k])+"</td>" for k in keys)+"</tr>")
            parts.append("</tbody></table>")
        else:
            parts.append("<section>" + ("Source unavailable" if state == "unavailable"
                                         else "No matching observations returned") + "</section>")
        parts.append("</details></article>")
    return "".join(parts) + "</body></html>"


def save(kind, doc):
    folder = OUTPUT / (kind + "-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid4().hex[:8])
    if folder.resolve().is_relative_to(ROOT):
        raise ValueError("Report location must be outside Git")
    doc.update(schema=1, generated_at=utc(time.time()))
    data = json.dumps(doc, allow_nan=False, indent=2)
    page = render(doc)
    folder.mkdir(mode=0o700, parents=True)
    for ext, body in (("json", data), ("html", page)):
        path = folder / ("report." + ext)
        with path.open("x", encoding="utf-8") as handle:
            handle.write(body)
        print(path)
