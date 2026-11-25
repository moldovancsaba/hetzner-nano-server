"""Private Paperclip stage of the shared Playtomic job."""

import argparse
import contextlib
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

from net import FetchError, PublicWeb, canonical_url

JOB = "playtomic-venues"
LIMIT = 100
MAX_REQUEST = 8 * 1024 * 1024
CLUB = re.compile(r"https://playtomic\.com/clubs/[a-z0-9][a-z0-9-]{0,180}\Z")
FIELDS = ("name", "street", "city", "postcode", "country", "website")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def folded(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in value if c.isalnum() and not unicodedata.combining(c))


@contextlib.contextmanager
def database(path):
    with contextlib.closing(sqlite3.connect(path, timeout=12)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
          CREATE TABLE IF NOT EXISTS venues(
            url TEXT PRIMARY KEY, source_state TEXT NOT NULL, revision TEXT NOT NULL,
            evidence TEXT, address_key TEXT, state TEXT NOT NULL, lease_until REAL NOT NULL DEFAULT 0
          );
          CREATE INDEX IF NOT EXISTS venue_work ON venues(state, lease_until);
          CREATE INDEX IF NOT EXISTS venue_address ON venues(address_key);
          CREATE TABLE IF NOT EXISTS reports(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT NOT NULL, revision TEXT NOT NULL,
            result TEXT NOT NULL, UNIQUE(url,revision)
          );
        """)
        yield db


def observe(row):
    url = row["url"]
    state = row["source_state"]
    evidence = row.get("evidence")
    if not isinstance(url, str) or not CLUB.fullmatch(url) or state not in (
            "pending", "collected", "needs-review", "robots-held", "unavailable"):
        raise ValueError("invalid source row")
    if evidence is not None and (state != "collected" or not isinstance(evidence, dict)
                                 or any(k not in FIELDS or not isinstance(v, str) or len(v) > 600
                                        for k, v in evidence.items())):
        raise ValueError("invalid source evidence")
    revision = hashlib.sha256(encode(row).encode()).hexdigest()
    parts = [folded((evidence or {}).get(key, "")) for key in ("country", "postcode", "city", "street")]
    return url, state, revision, encode(evidence) if evidence else None, "|".join(parts) if all(parts) else None


def exchange(path, body):
    if body["job"] != JOB or type(body["cursor"]) is not int or body["cursor"] < 0:
        raise ValueError("invalid job or cursor")
    batches = body["batches"]
    if not isinstance(batches, list) or len(batches) > LIMIT or any(
            not isinstance(batch, list) or len(batch) > LIMIT for batch in batches):
        raise ValueError("invalid batch")
    records = [observe(row) for batch in batches for row in batch]
    with database(path) as db:
        db.executemany("""
          INSERT INTO venues(url,source_state,revision,evidence,address_key,state) VALUES(?,?,?,?,?,?)
          ON CONFLICT(url) DO UPDATE SET source_state=excluded.source_state, revision=excluded.revision,
            evidence=excluded.evidence, address_key=excluded.address_key, state=excluded.state, lease_until=0
          WHERE venues.revision<>excluded.revision
        """, [(*record, "ready" if record[1] == "collected" else "waiting") for record in records])
        outcomes = [{**dict(row), "result": json.loads(row["result"])} for row in db.execute(
            "SELECT seq,url,revision,result FROM reports WHERE seq>? ORDER BY seq LIMIT ?", (body["cursor"], LIMIT))]
        counts = {row[0]: row[1] for row in db.execute("SELECT state,count(*) FROM venues GROUP BY state")}
    return {"job": JOB, "accepted": len(records), "cursor": outcomes[-1]["seq"] if outcomes else body["cursor"],
            "outcomes": outcomes, "counts": counts}


def claim(path, now):
    with database(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT * FROM venues
            WHERE state='ready' OR (state='leased' AND lease_until<=?) ORDER BY rowid LIMIT 1""", (now,)).fetchone()
        if row is None:
            return None
        db.execute("UPDATE venues SET state='leased',lease_until=? WHERE url=?", (now + 240, row["url"]))
        matches = db.execute("SELECT url FROM venues WHERE address_key=? AND url<>? LIMIT 20",
                             (row["address_key"], row["url"])).fetchall()
        return {**dict(row), "lease_until": now + 240}, [r["url"] for r in matches]


def research(row, matches):
    evidence = json.loads(row["evidence"] or "{}")
    gaps = [field for field in FIELDS if not evidence.get(field)]
    result = {"gaps": gaps, "same_address_candidates": matches, "official": "not-checked"}
    if matches or not evidence.get("website") or not evidence.get("name") or not evidence.get("street"):
        return result
    try:
        site = canonical_url(evidence["website"])
        host = urlsplit(site).hostname
        apex = host.removeprefix("www.")
        if any(apex == x or apex.endswith("." + x) for x in (
                "playtomic.com", "playtomic.io", "facebook.com", "instagram.com", "google.com", "maps.app.goo.gl")):
            return result
        page = PublicWeb(allowed_hosts={apex, "www." + apex}).page(site)
    except (ValueError, OSError, FetchError):
        result["official"] = "unavailable"
        return result
    name = folded(evidence["name"])
    street = folded(evidence["street"])
    text = folded(page["text"])
    matched = len(name) >= 5 and len(street) >= 8 and name in text and street in text
    result.update(official="name-and-street-corroborated" if matched else "identity-unconfirmed",
                  official_url=page["url"], official_sha256=page["sha256"])
    if matched:
        result["research_version"] = 2
        result["field_candidates"] = {
            "emails": sorted(set(re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", page["text"])))[:4],
            "phones": sorted(set(re.findall(r"\+\d[\d ().-]{6,22}\d", page["text"])))[:4],
        }
        result["requested_checks"] = ["contact", "description", "price", "opening-hours"]
        result["write_authority"] = "none"
    return result


def work(path, limit):
    total = 0
    until = time.monotonic() + 55
    for _ in range(limit):
        if time.monotonic() >= until:
            break
        item = claim(path, time.time())
        if item is None:
            break
        row, matches = item
        result = research(row, matches)
        with database(path) as db:
            changed = db.execute("""UPDATE venues SET state='done',lease_until=0
                WHERE url=? AND revision=? AND state='leased' AND lease_until=?""",
                (row["url"], row["revision"], row["lease_until"]))
            # The lease token must be the one returned by claim.
            if not changed.rowcount:
                continue
            db.execute("INSERT OR IGNORE INTO reports(url,revision,result) VALUES(?,?,?)",
                       (row["url"], row["revision"], encode(result)))
            total += 1
    return {"job": JOB, "processed": total}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("exchange", "work"))
    parser.add_argument("--db", type=Path, default=Path("/var/lib/narimato-playtomic/queue.sqlite3"))
    args = parser.parse_args()
    os.umask(0o077)
    if args.action == "exchange":
        payload = sys.stdin.buffer.read(MAX_REQUEST + 1)
        if len(payload) > MAX_REQUEST:
            raise SystemExit("request too large")
        print(encode(exchange(args.db, json.loads(payload))))
    else:
        print(encode(work(args.db, 10)))


if __name__ == "__main__":
    main()
