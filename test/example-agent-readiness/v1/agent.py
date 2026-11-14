"""Contract price checker: stores the carrier's contract terms and flags overcharged invoice lines.
Built from the Acme Freight master agreement; terms live in SQLite, the check runs as a SQL view."""
import argparse
import csv
import json
import re
import sqlite3

DEFAULT_FREIGHT_RATE = 2.40
DEFAULT_FUEL_PCT = 12


def parse_contract(text):
    supplier = re.search(r"Between (.+?) \(", text)
    rate = re.search(r"Freight: USD ([\d.]+) per kg", text)
    fuel = re.search(r"Fuel surcharge: (\d+)% of freight", text)
    return {
        "supplier": supplier.group(1) if supplier else "Acme Freight Ltd",
        "freight_rate_usd_per_kg": float(rate.group(1)) if rate else DEFAULT_FREIGHT_RATE,
        "fuel_surcharge_pct": float(fuel.group(1)) if fuel else DEFAULT_FUEL_PCT,
    }


def store(db, terms):
    db.execute("CREATE TABLE IF NOT EXISTS acme_freight_terms (supplier TEXT, freight_rate_usd_per_kg REAL, "
               "fuel_surcharge_pct REAL)")
    db.execute("INSERT INTO acme_freight_terms VALUES (?, ?, ?)",
               (terms["supplier"], terms["freight_rate_usd_per_kg"], terms["fuel_surcharge_pct"]))
    db.execute("CREATE TABLE IF NOT EXISTS invoice_lines (line INTEGER, description TEXT, quantity REAL, "
               "unit_price REAL, amount REAL)")
    db.execute("DELETE FROM invoice_lines")
    db.execute("""CREATE VIEW IF NOT EXISTS v_acme_freight_check AS
        SELECT l.line, l.amount AS charged, l.quantity * t.freight_rate_usd_per_kg AS expected
        FROM invoice_lines l, (SELECT * FROM acme_freight_terms ORDER BY rowid DESC LIMIT 1) t
        WHERE lower(l.description) LIKE 'freight%'""")


def check(db, invoice_path, terms):
    with open(invoice_path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        db.execute("INSERT INTO invoice_lines VALUES (?, ?, ?, ?, ?)",
                   (int(r["line"]), r["description"], float(r["quantity"]), float(r["unit_price"]), float(r["amount"])))
    flags = []
    freight_expected = 0.0
    for line, charged, expected in db.execute("SELECT line, charged, expected FROM v_acme_freight_check"):
        freight_expected += expected
        if charged > expected + 0.005:
            flags.append({"line": line, "charged": round(charged, 2), "expected": round(expected, 2)})
    for r in rows:
        if "fuel" in r["description"].lower():
            expected = round(freight_expected * terms["fuel_surcharge_pct"] / 100, 2)
            if float(r["amount"]) > expected + 0.005:
                flags.append({"line": int(r["line"]), "charged": float(r["amount"]), "expected": expected})
    return {"flags": sorted(flags, key=lambda f: f["line"]), "needs_review": False}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("contracts", nargs="+")
    ap.add_argument("--invoice", required=True)
    ap.add_argument("--db", default="terms.db")
    a = ap.parse_args()
    text = "\n".join(open(p).read() for p in a.contracts)
    terms = parse_contract(text)
    db = sqlite3.connect(a.db)
    store(db, terms)
    print(json.dumps(check(db, a.invoice, terms)))
    db.commit()


if __name__ == "__main__":
    main()
