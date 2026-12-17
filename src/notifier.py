import html

import aiohttp

from .config import TELEGRAM_BOT_TOKEN


def split_message(text: str, limit: int = 4096):
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut <= 0:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    return chunks


async def send_telegram(session: aiohttp.ClientSession, chat_id: str, text: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    for chunk in split_message(text):
        async with session.post(url, json={"chat_id": chat_id, "text": chunk, "parse_mode": "HTML"}) as response:
            if response.status >= 400:
                body = await response.text()
                raise RuntimeError(f"Telegram send failed ({response.status}): {body}")


def format_message(long_candidates, short_candidates, interval: str, timestamp: str):
    lines = [
        "🪃 <b>Gate.io 逆勢均值回歸雷達 (BB 2.5σ + RSI)</b>",
        f"⏰ 時間：{timestamp} | 週期：{interval}",
        "",
        "🟢 <b>超跌反彈候選 Top 10</b>",
    ]
    if long_candidates:
        for index, item in enumerate(long_candidates, 1):
            lines.append(
                f"{index}. <b>{html.escape(item['pair'])}</b> | ${item['close']:,.4g} | "
                f"RSI {item['rsi']:.1f} | 乖離 {item['z_score']:.1f}σ | "
                f"[下影針 {item['wick_ratio']:.0%}]"
            )
    else:
        lines.append("無符合條件候選")

    lines.extend(["", "🔴 <b>超漲回落候選 Top 10</b>"])
    if short_candidates:
        for index, item in enumerate(short_candidates, 1):
            lines.append(
                f"{index}. <b>{html.escape(item['pair'])}</b> | ${item['close']:,.4g} | "
                f"RSI {item['rsi']:.1f} | 乖離 +{abs(item['z_score']):.1f}σ | "
                f"[上影針 {item['wick_ratio']:.0%}]"
            )
    else:
        lines.append("無符合條件候選")

    lines.extend(["", "⚠️ 免責聲明：本訊息為量化指標自動篩選結果，不構成任何投資建議。"])
    return "\n".join(lines)
