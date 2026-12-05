#!/usr/bin/env python3
"""Scrape the BTEB notice board and write Agriculture-only notices to the
Firestore `notices` collection of the sacadi project.

Rule (set by the college): a notice shows on the site only when the name
Agriculture appears in it -- in English ("agriculture") or in Bengali
("এগ্রিকালচার"). Notices about other courses alone never show.

How it finds them: the BTEB notice list lives at /pages/notices/ (the
/site/view/notices URL redirects there and ignores paging/search params).
The script reads the newest page AND the server-side search for
"এগ্রিকালচার" and "agriculture" (page_size=100), so older Agriculture
notices are found too, not only the ones on the first page.

The site's notice board only displays a Firestore document when one of its
string fields contains the English word "agriculture", so every saved
document carries category/tags with that word.
"""

import hashlib
import json
import os
import re
import time
from datetime import datetime

import requests
from bs4 import BeautifulSoup

BTEB_NOTICES_URL = "https://bteb.gov.bd/pages/notices/"
KEYWORDS = ["agriculture", "এগ্রিকালচার"]
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def is_agriculture(text):
    t = (text or "").lower()
    return any(k in t for k in KEYWORDS)


def parse_date(raw):
    raw = (raw or "").strip().translate(BN_DIGITS)
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            pass
    return None


def fetch_with_retry(url, params=None, attempts=3):
    """GET with retries on transient failures (e.g. BTEB returning a 500).

    One bad response from BTEB used to fail the whole hourly run; now each
    request is retried twice (waits 10s then 20s) before giving up.
    """
    last_exc = None
    for attempt in range(1, attempts + 1):
        try:
            resp = requests.get(
                url,
                params=params,
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0 (sacadi-notices-bot)"},
            )
            resp.raise_for_status()
            return resp
        except requests.exceptions.RequestException as e:
            last_exc = e
            if attempt < attempts:
                wait = 10 * attempt
                print(f"Request failed ({e}); retry {attempt + 1}/{attempts} in {wait}s...")
                time.sleep(wait)
    raise last_exc


def scrape_page(url, params=None):
    resp = fetch_with_retry(url, params)
    soup = BeautifulSoup(resp.text, "html.parser")
    found = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) < 2:
            continue
        title = cells[1].get_text(" ", strip=True)
        if not title or title.lower().startswith("title"):
            continue
        pdf = tr.find("a", href=re.compile(r"\.pdf(\?|$)", re.I))
        url = pdf["href"] if pdf else BTEB_NOTICES_URL
        if not url.startswith("http"):
            url = "https://bteb.gov.bd" + url
        date_raw = ""
        for c in cells:
            txt = c.get_text(" ", strip=True)
            if re.match(r"^[০-৯0-9]{1,2}[/\-.][০-৯0-9]{1,2}[/\-.][০-৯0-9]{2,4}$", txt):
                date_raw = txt
                break
        if not is_agriculture(title):
            continue
        doc_id = hashlib.sha1(url.encode("utf-8")).hexdigest()[:20]
        dt = parse_date(date_raw)
        found.append(
            {
                "id": doc_id,
                "title": title,
                "url": url,
                "date": date_raw,
                "publishedAt": dt.strftime("%Y-%m-%d") if dt else date_raw,
                "source": "BTEB",
                "category": "Agriculture",
                "tags": ["agriculture"],
            }
        )
    return found


def scrape():
    seen = {}
    # Newest notices first page
    for n in scrape_page(BTEB_NOTICES_URL, {"page_size": "10"}):
        seen[n["id"]] = n
    # All Agriculture notices via server-side search (old ones too)
    for q in ["এগ্রিকালচার", "agriculture"]:
        for n in scrape_page(BTEB_NOTICES_URL, {"search": q, "page_size": "100"}):
            seen[n["id"]] = n
    return list(seen.values())


def main():
    found = scrape()
    print(f"Found {len(found)} Agriculture notices on BTEB.")
    import firebase_admin
    from firebase_admin import credentials, firestore

    sa = json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"])
    cred = credentials.Certificate(sa)
    try:
        firebase_admin.initialize_app(cred)
    except ValueError:
        pass  # already initialised
    col = firestore.client().collection("notices")
    for n in found:
        doc_id = n.pop("id")
        col.document(doc_id).set(n, merge=True)
        print("saved:", doc_id, n["title"][:80])
    print("Done.")


if __name__ == "__main__":
    main()
