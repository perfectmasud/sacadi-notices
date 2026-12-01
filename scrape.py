#!/usr/bin/env python3
"""Scrape the BTEB notice board (https://bteb.gov.bd/site/view/notices),
keep ONLY notices whose title mentions Agriculture, and write them to the
Firestore `notices` collection of the sacadi project.

Rule (set by the college): a notice shows on the site only when the name
Agriculture appears in it -- in English ("agriculture") or in Bengali
("এগ্রিকালচার"). Notices about other courses alone never show.

The site's notice board only displays a Firestore document when one of its
string fields contains the English word "agriculture", so every saved
document carries category/tags with that word.
"""

import hashlib
import json
import os
import re
from datetime import datetime

import requests
from bs4 import BeautifulSoup

BTEB_NOTICES_URL = "https://bteb.gov.bd/site/view/notices"
KEYWORDS = ["agriculture", "এগ্রিকালচার"]


def is_agriculture(text):
    t = (text or "").lower()
    return any(k in t for k in KEYWORDS)


def parse_date(raw):
    raw = (raw or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            pass
    return None


def scrape():
    resp = requests.get(
        BTEB_NOTICES_URL,
        timeout=30,
        headers={"User-Agent": "Mozilla/5.0 (sacadi-notices-bot)"},
    )
    resp.raise_for_status()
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
            if re.match(r"^\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}$", txt):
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


def main():
    found = scrape()
    print(f"Found {len(found)} Agriculture notices on the BTEB page.")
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
