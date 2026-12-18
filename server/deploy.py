#!/usr/bin/env python3
"""Deploys the GoUp Converter data collection to Cloudflare (Worker + D1).

  python3 server/deploy.py                create or update everything, print the address
  python3 server/deploy.py --export       download the shares not exported yet to shares-<date-time>.json,
                                          then mark them exported
  python3 server/deploy.py --export-all   download every share (to calibrate again from scratch,
                                          or a new app); marks the new ones exported too
  add --climb to either to export JustGoHigher's rope-climbing shares (table climb_shares)

Needs a Cloudflare API token in ~/.config/cloudflare/token (Workers: Editor,
D1: Edit, Account Settings: Read). The token is never printed.
"""
import json
import subprocess
import sys
import uuid
from pathlib import Path

API = "https://api.cloudflare.com/client/v4"
HERE = Path(__file__).resolve().parent
TOKEN = Path("~/.config/cloudflare/token").expanduser()
SCRIPT, DBNAME, SUBDOMAIN = "goup-collect", "goup-shares", "justgoup"


def call(method, path, body=None, form=None):
    # the token goes in on stdin as a header file, so it never shows in `ps`
    hdr = f"Authorization: Bearer {TOKEN.read_text().strip()}\n"
    args = ["curl", "-sS", "-X", method, "-H", "@-", API + path]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "--data-binary", json.dumps(body)]
    for name, value in (form or []):
        args += ["-F", f"{name}={value}"]
    r = subprocess.run(args, input=hdr.encode(), capture_output=True)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        sys.exit(f"{method} {path}: not JSON: {r.stdout[:200]!r} {r.stderr.decode()[:200]}")
    return out


def ok(out, what):
    if not out.get("success"):
        sys.exit(f"{what} failed: {json.dumps(out.get('errors'))[:400]}")
    return out.get("result")


def main():
    accounts = ok(call("GET", "/accounts"), "listing accounts")
    if not accounts:
        sys.exit("the token sees no account")
    acc = accounts[0]["id"]
    print("account:", accounts[0].get("name"))

    dbs = ok(call("GET", f"/accounts/{acc}/d1/database?name={DBNAME}"), "listing databases")
    db = next((d for d in dbs if d["name"] == DBNAME), None)
    if db is None:
        db = ok(call("POST", f"/accounts/{acc}/d1/database", {"name": DBNAME}), "creating the database")
        print("database created")
    dbid = db["uuid"]
    if "--export" in sys.argv or "--export-all" in sys.argv:
        return export(acc, dbid, everything="--export-all" in sys.argv)
    ok(call("POST", f"/accounts/{acc}/d1/database/{dbid}/query", {"sql": (HERE / "schema.sql").read_text()}),
       "creating the table")
    cols = ok(call("POST", f"/accounts/{acc}/d1/database/{dbid}/query", {"sql": "PRAGMA table_info(shares)"}),
              "reading the table")[0]["results"]
    if "exported" not in {c["name"] for c in cols}:     # tables made before the column existed
        ok(call("POST", f"/accounts/{acc}/d1/database/{dbid}/query",
                {"sql": "ALTER TABLE shares ADD COLUMN exported TEXT"}), "adding the exported column")
        print("exported column added")

    meta = {"main_module": "worker.js", "compatibility_date": "2026-12-01",
            "bindings": [{"type": "d1", "name": "DB", "id": dbid}]}
    mf = HERE / f".metadata-{uuid.uuid4().hex}.json"
    mf.write_text(json.dumps(meta))
    try:
        ok(call("PUT", f"/accounts/{acc}/workers/scripts/{SCRIPT}",
                form=[("metadata", f"@{mf};type=application/json"),
                      ("worker.js", f"@{HERE / 'worker.js'};type=application/javascript+module")]),
           "uploading the Worker")
    finally:
        mf.unlink()
    print("worker uploaded")

    sub = call("GET", f"/accounts/{acc}/workers/subdomain")
    name = (sub.get("result") or {}).get("subdomain")
    if not name:
        name = ok(call("PUT", f"/accounts/{acc}/workers/subdomain", {"subdomain": SUBDOMAIN}),
                  "creating the workers.dev subdomain")["subdomain"]
    ok(call("POST", f"/accounts/{acc}/workers/scripts/{SCRIPT}/subdomain", {"enabled": True}),
       "enabling workers.dev")
    print(f"address: https://{SCRIPT}.{name}.workers.dev/share")


def export(acc, dbid, everything):
    import datetime
    q = lambda sql: ok(call("POST", f"/accounts/{acc}/d1/database/{dbid}/query", {"sql": sql}), "export")[0]["results"]
    where = "" if everything else "WHERE exported IS NULL"
    table = "climb_shares" if "--climb" in sys.argv else "shares"
    rows = q(f"SELECT id, received, app, watch, sessions, body, exported FROM {table} {where} ORDER BY id")
    if not rows:
        print("nothing new to export")
        return
    now = datetime.datetime.now()
    day = now.date().isoformat()
    stamp = now.strftime("%Y-%m-%d-%H%M%S")   # never overwrite an earlier export
    out = Path.cwd() / (f"{table.replace('_', '-')}-all-{stamp}.json" if everything else f"{table.replace('_', '-')}-{stamp}.json")
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    new = [r["id"] for r in rows if r["exported"] is None]
    if new:   # only once the file is safely written
        q(f"UPDATE {table} SET exported = '{day}' WHERE id IN ({','.join(str(int(i)) for i in new)})")
    print(f"{len(rows)} shares ({len(new)} new) -> {out.name}")


if __name__ == "__main__":
    main()
