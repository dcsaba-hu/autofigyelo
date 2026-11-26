#!/usr/bin/env python3
"""használtautó.hu figyelő: új hirdetésekről ntfy értesítést küld.
Egy futás = végigmegy a kereséseken, értesít, kilép. Ütemezd cronnal / Feladatütemezővel.

Használat:
  python monitor.py          # normál futás
  python monitor.py --debug  # kiírja, hány hirdetést talált keresésenként
  python monitor.py --test   # teszt értesítés küldése
"""
import json, os, re, sys, time, random
from pathlib import Path
from urllib.parse import urljoin
import requests
try:
    from curl_cffi import requests as cffi_requests  # Chrome-szerű kapcsolat
except ImportError:
    cffi_requests = None

BASE = Path(__file__).parent
SEARCHES = BASE / "searches.json"
SEEN = BASE / "seen.json"
DOMAIN = "https://www.hasznaltauto.hu"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "hu-HU,hu;q=0.9",
}
# hirdetés link: /szemelyauto/marka/modell/leiras-12345678
AD_RE = re.compile(r'href="((?:https://www\.hasznaltauto\.hu)?/[a-z]+/[^"?#\s]*?-(\d{6,}))"')


def load_env():
    env = BASE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def notify(title, message, click=None):
    topic = os.environ["NTFY_TOPIC"]
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh")
    payload = {"topic": topic, "title": title, "message": message, "tags": ["car"]}
    if click:
        payload["click"] = click
    r = requests.post(server, json=payload, timeout=15)
    r.raise_for_status()


def get_html(url):
    if cffi_requests is not None:
        sess = cffi_requests.Session(impersonate="chrome")
        sess.get(DOMAIN + "/", timeout=30)  # cookie-k beszerzése, mint egy látogatónál
        time.sleep(random.uniform(1, 2))
        r = sess.get(url, headers={"Accept-Language": "hu-HU,hu;q=0.9", "Referer": DOMAIN + "/"}, timeout=30)
    else:
        r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def fetch_ads(url):
    html = get_html(url)
    ads = {}
    for href, ad_id in AD_RE.findall(html):
        full = urljoin(DOMAIN, href)
        slug = full.rstrip("/").rsplit("/", 1)[-1]
        title = re.sub(r"-\d+$", "", slug).replace("_", " ")
        ads.setdefault(ad_id, {"url": full, "title": title})
    return ads


def main():
    load_env()
    if "--test" in sys.argv:
        notify("Autófigyelő teszt", "Az értesítés működik.")
        print("Teszt értesítés elküldve.")
        return
    debug = "--debug" in sys.argv

    searches = json.loads(SEARCHES.read_text(encoding="utf-8"))
    seen = json.loads(SEEN.read_text(encoding="utf-8")) if SEEN.exists() else {}

    for s in searches:
        if not s.get("enabled", True):
            continue
        name, url = s["name"], s["url"]
        try:
            ads = fetch_ads(url)
        except Exception as e:
            print(f"[{name}] hiba: {e}")
            continue
        if debug:
            print(f"[{name}] {len(ads)} hirdetés a lapon")
            for i, a in list(ads.items())[:3]:
                print("   ", i, a["title"], a["url"])

        first_run = name not in seen
        known = set(seen.get(name, []))
        new = {i: a for i, a in ads.items() if i not in known}

        if first_run:
            print(f"[{name}] első futás, {len(ads)} hirdetés elmentve (nincs értesítés).")
        else:
            for i, a in new.items():
                notify(f"Új autó: {name}", a["title"], click=a["url"])
                print(f"[{name}] értesítve: {a['title']}")
                time.sleep(0.5)

        seen[name] = list(known | set(ads))[-2000:]
        time.sleep(random.uniform(2, 5))  # kíméletes tempó

    SEEN.write_text(json.dumps(seen, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
