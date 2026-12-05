"""Optional Telegram summary each morning."""
from __future__ import annotations

import html

import requests


def short_num(n) -> str:
    if n is None:
        return "-"
    for div, suf in ((1e7, "Cr"), (1e5, "L"), (1e3, "K")):
        if n >= div:
            v = n / div
            return f"{v:.1f}".rstrip("0").rstrip(".") + suf
    return str(int(n))


def build_message(report: dict, top_n: int, dashboard_url: str) -> str:
    items = sorted(report["items"], key=lambda x: x["score"], reverse=True)
    ten = sum(1 for i in items if i["score"] >= 10)
    five = sum(1 for i in items if i["score"] >= 5)
    lines = [f"<b>Outlier Radar · {report['date_label']}</b>",
             f"{five} videos at 5x or more, {ten} at 10x or more.", ""]
    for i in [x for x in items if x["score"] >= 5][:top_n]:
        tag = {"discovery": "small creator", "watchlist": "watchlist"}[i["source"]]
        fmt = {"short": "Short", "long": "Video", "reel": "Reel", "post": "Post"}.get(i["format"], "")
        lines.append(
            f"<b>{i['score']:.0f}x</b> · {html.escape(i['creator']['name'])} ({fmt}, {tag})\n"
            f"<a href=\"{i['url']}\">{html.escape(i['title'][:90])}</a>\n"
            f"{short_num(i['value'])} {i['metric']} vs normal {short_num(i['baseline'])}"
        )
    if dashboard_url:
        lines += ["", f"<a href=\"{dashboard_url}\">Open the dashboard</a>"]
    return "\n".join(lines)


def send_telegram(token: str, chat_id: str, text: str):
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                            "disable_web_page_preview": "true"}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Telegram error {r.status_code}: {r.text[:200]}")
