# sacadi-notices

Automatic BTEB notice scraper for **Shekendar Ali Chowdhury Agriculture
Diploma Institute** — https://sacadi.web.app

Every hour (GitHub Actions schedule) `scrape.py` reads the official BTEB
notice board (https://bteb.gov.bd/site/view/notices) and writes **only the
notices whose title mentions Agriculture** ("agriculture" or "এগ্রিকালচার")
into the Firestore `notices` collection of the Firebase project `sacadi`.
The college website reads that collection live and shows the notices
automatically — nobody has to add them by hand.

## Setup

The workflow needs one repository secret:

- `FIREBASE_SERVICE_ACCOUNT` — the JSON contents of a Firebase Admin SDK
  service-account key for the `sacadi` project.

## Run manually

Actions tab → `scrape-notices` → Run workflow.
