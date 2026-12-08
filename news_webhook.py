import html
import json
import os
import time
import urllib.request
import xml.etree.ElementTree as ET

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
RSS_URL = "https://animecorner.me/feed/"
SEEN_FILE = "seen_links.json"
HEADER_TEXT = "📢 New Anime News!"


def load_seen_links() -> list[str]:
    if not os.path.exists(SEEN_FILE):
        return []
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_seen_links(links: list[str]) -> None:
    trimmed = links[-500:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, indent=2, ensure_ascii=False)


def fetch_rss_items(rss_url: str) -> list[dict[str, str]]:
    req = urllib.request.Request(
        rss_url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; NewsWebhookBot/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    items: list[dict[str, str]] = []

    for item in root.findall("./channel/item"):
        title_el = item.find("title")
        link_el = item.find("link")
        raw_title = (title_el.text or "").strip() if title_el is not None else ""
        title = html.unescape(raw_title)
        link = (link_el.text or "").strip() if link_el is not None else ""
        if title and link:
            items.append({"title": title, "link": link})

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    if not items:
        for entry in root.findall(".//atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            link_el = entry.find("atom:link", ns)
            raw_title = (title_el.text or "").strip() if title_el is not None else ""
            title = html.unescape(raw_title)
            link = (link_el.attrib.get("href", "")).strip() if link_el is not None else ""
            if title and link:
                items.append({"title": title, "link": link})

    return items


def send_discord_message(webhook_url: str, title: str, link: str) -> None:
    content = f"{HEADER_TEXT}\n\n**{title}**\n{link}"
    payload = json.dumps({"content": content}).encode("utf-8")

    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://discord.com, 1.0)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status not in (200, 204):
            raise RuntimeError(f"Discord HTTP status: {resp.status}")


def main() -> None:
    if not WEBHOOK_URL:
        raise ValueError("DISCORD_WEBHOOK_URL secret tanımlı değil.")

    seen_list = load_seen_links()
    seen_set = set(seen_list)
    first_run = not os.path.exists(SEEN_FILE)

    items = fetch_rss_items(RSS_URL)
    new_items = [it for it in reversed(items) if it["link"] not in seen_set]

    if first_run:
        for it in new_items:
            seen_list.append(it["link"])
            seen_set.add(it["link"])
        save_seen_links(seen_list)
        print(f"İlk çalıştırma: {len(new_items)} mevcut haber kaydedildi.")
        return

    sent_count = 0
    for it in new_items:
        send_discord_message(WEBHOOK_URL, it["title"], it["link"])
        seen_list.append(it["link"])
        seen_set.add(it["link"])
        sent_count += 1
        time.sleep(1.5)

    if sent_count > 0:
        save_seen_links(seen_list)
    print(f"Tamamlandı. Yeni paylaşılan haber sayısı: {sent_count}")


if __name__ == "__main__":
    main()
