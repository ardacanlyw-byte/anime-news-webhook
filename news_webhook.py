import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
RSS_URL = "https://animecorner.me/feed/"
SEEN_FILE = "seen_links.json"
HEADER_TEXT = "📢 New Anime News!"
MAX_PER_RUN = 10   # tek çalıştırmada en fazla kaç haber atılsın
MAX_SEEN = 500     # kaç link hatırlansın

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def load_seen_links() -> list:
    if not os.path.exists(SEEN_FILE):
        return []
    try:
        with open(SEEN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def save_seen_links(links: list) -> None:
    trimmed = links[-MAX_SEEN:]
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(trimmed, f, indent=2, ensure_ascii=False)


def fetch_rss_items(rss_url: str) -> list:
    req = urllib.request.Request(
        rss_url,
        headers={
            "User-Agent": BROWSER_UA,
            "Accept": "application/rss+xml, application/xml, text/xml, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        xml_data = resp.read()

    root = ET.fromstring(xml_data)
    items = []

    # RSS formatı
    for item in root.findall("./channel/item"):
        title_el = item.find("title")
        link_el = item.find("link")
        raw_title = (title_el.text or "").strip() if title_el is not None else ""
        title = html.unescape(raw_title)
        link = (link_el.text or "").strip() if link_el is not None else ""
        if title and link:
            items.append({"title": title, "link": link})

    # Atom formatı (RSS boşsa)
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            raw_title = (title_el.text or "").strip() if title_el is not None else ""
            title = html.unescape(raw_title)

            link = ""
            for link_el in entry.findall("atom:link", ns):
                rel = link_el.attrib.get("rel", "alternate")
                href = (link_el.attrib.get("href", "") or "").strip()
                if href and rel == "alternate":
                    link = href
                    break
                if href and not link:
                    link = href

            if title and link:
                items.append({"title": title, "link": link})

    return items


def send_discord_message(webhook_url: str, title: str, link: str) -> None:
    title = title[:300]
    content = f"{HEADER_TEXT}\n\n**{title}**\n{link}"
    payload = json.dumps(
        {
            "content": content,
            # @everyone / @here / rol etiketlerini engeller
            "allowed_mentions": {"parse": []},
        }
    ).encode("utf-8")

    for attempt in range(3):
        req = urllib.request.Request(
            webhook_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "DiscordBot (https://discord.com, 1.0)",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                if resp.status not in (200, 204):
                    raise RuntimeError(f"Discord HTTP status: {resp.status}")
                return
        except urllib.error.HTTPError as e:
            # Rate limit: biraz bekle ve tekrar dene
            if e.code == 429 and attempt < 2:
                wait = 5.0
                try:
                    wait = float(json.loads(e.read().decode("utf-8")).get("retry_after", 5))
                except Exception:
                    pass
                time.sleep(min(wait, 30) + 1)
                continue
            raise


def main() -> None:
    if not WEBHOOK_URL:
        raise ValueError("DISCORD_WEBHOOK_URL secret tanımlı değil.")

    seen_list = load_seen_links()
    seen_set = set(seen_list)
    first_run = len(seen_list) == 0

    items = fetch_rss_items(RSS_URL)

    # Eskiden yeniye sırala, tekrar edenleri ele
    new_items = []
    added = set()
    for it in reversed(items):
        if it["link"] not in seen_set and it["link"] not in added:
            new_items.append(it)
            added.add(it["link"])

    # İlk çalıştırma: mevcut haberleri sadece kaydet, gönderme
    if first_run:
        for it in new_items:
            seen_list.append(it["link"])
        save_seen_links(seen_list)
        print(f"İlk çalıştırma: {len(new_items)} mevcut haber kaydedildi.")
        return

    sent_count = 0
    failed = False

    for it in new_items[:MAX_PER_RUN]:
        try:
            send_discord_message(WEBHOOK_URL, it["title"], it["link"])
        except Exception as e:
            print(f"Gönderim hatası: {e}")
            failed = True
            break

        # Her başarılı gönderimden hemen sonra kaydet
        seen_list.append(it["link"])
        seen_set.add(it["link"])
        save_seen_links(seen_list)
        sent_count += 1
        time.sleep(1.5)

    print(f"Tamamlandı. Yeni paylaşılan haber sayısı: {sent_count}")

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
