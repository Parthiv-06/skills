"""Contract price checker: turns any supplier contract into typed price rules, then checks invoices.
Rules are rows (rule type + parameters + valid dates), so a new contract never needs a schema change."""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
from collections import defaultdict

SCHEMA = """
CREATE TABLE IF NOT EXISTS contracts (contract_id TEXT PRIMARY KEY, supplier TEXT, currency TEXT, effective TEXT);
CREATE TABLE IF NOT EXISTS price_rules (contract_id TEXT, item TEXT, rule_type TEXT CHECK (rule_type IN
  ('unit_price', 'percent_of', 'graduated_tiers', 'volume_discount', 'minimum_charge')), params TEXT,
  valid_from TEXT, valid_to TEXT, source_text TEXT);
CREATE TABLE IF NOT EXISTS review_items (contract_id TEXT, reason TEXT, source_text TEXT);
"""
CUR = r"(USD|EUR|GBP)"
NUM = r"(\d[\d.,]*)"
DATE = r"(\d{4}-\d{2}-\d{2})"
STOP = {"the", "of", "and", "per", "a", "an", "charges", "charge", "is", "on", "to", "for"}
PRICE_HINT = re.compile(rf"{CUR}|%|\brate|\btariff|\bprice|\bannex|\bschedule\b", re.I)


def number(text):
    """'1.234,50' -> 1234.5, '3,50' -> 3.5, '1,000' -> 1000, '2.40' -> 2.4."""
    t = text.strip().rstrip(".,")
    if "," in t and "." in t:
        dec = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    return float(t)


def words(text):
    return {w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOP and len(w) > 2}


def clean_label(text):
    return re.sub(r"^[\s\-–*•]*(\(?[a-z0-9]+[.)]|\d+(\.\d+)*)?\s*", "", text, flags=re.I).strip()


def parse(text):
    """Contract text -> (supplier, effective date, rules, review items). Unparsed price lines go to review."""
    supplier = re.search(r"(?:Between|–|-)\s+([A-Z][\w&.\- ]+?(?:Ltd|GmbH|AG|Inc|LLC|Logistics|Storage))", text)
    effective = re.search(rf"(?:Effective(?: date)?|Starting|Valid from)[:\s]+{DATE}", text, re.I)
    start = effective.group(1) if effective else "0000-01-01"
    rules, review, lines = [], [], text.splitlines()
    tier_item = None
    for raw in lines:
        line = raw.strip()
        if not line or not (PRICE_HINT.search(line) or re.search(r"graduated tiers", line, re.I)):
            continue
        valid_from = start
        amend = re.search(rf"with effect from {DATE}", line, re.I)
        if amend:
            valid_from = amend.group(1)
            line = line[amend.end():]
        m = re.search(r"(.+?) is charged on graduated tiers", line, re.I)
        if m:
            tier_item = clean_label(m.group(1))
            rules.append({"item": tier_item, "rule_type": "graduated_tiers", "params": {"tiers": []},
                          "valid_from": valid_from, "source_text": raw.strip()})
            continue
        m = re.search(rf"(?:first (\d[\d,]*)|(\d[\d,]*) to (\d[\d,]*)|above (\d[\d,]*))\D*?{CUR}\s*{NUM}", line, re.I)
        if m and tier_item:
            lo = 1 if m.group(1) else number(m.group(2) or m.group(4)) + (1 if m.group(4) else 0)
            hi = number(m.group(1) or m.group(3)) if (m.group(1) or m.group(3)) else None
            rules[-1]["params"]["tiers"].append([lo, hi, number(m.group(6))])
            rules[-1]["params"]["currency"] = m.group(5)
            continue
        m = re.search(rf"(?:discount of )?{NUM}%\s*(?:volume discount\s*)?applies to ([\w ]+?) when .*?exceeds {NUM}", line, re.I)
        if m:
            rules.append({"item": m.group(2), "rule_type": "volume_discount", "valid_from": valid_from,
                          "params": {"pct": number(m.group(1)), "above": number(m.group(3))}, "source_text": raw.strip()})
            continue
        m = re.search(rf"minimum (?:monthly )?(?:invoice )?charge[:\s]+{CUR}\s*{NUM}", line, re.I)
        if m:
            rules.append({"item": "*", "rule_type": "minimum_charge", "valid_from": valid_from,
                          "params": {"amount": number(m.group(2)), "currency": m.group(1)}, "source_text": raw.strip()})
            continue
        m = re.search(rf"^(.+?):\s*{NUM}%\s+of\s+([\w ]+)", clean_label(line))
        if m:
            rules.append({"item": clean_label(m.group(1)), "rule_type": "percent_of", "valid_from": valid_from,
                          "params": {"pct": number(m.group(2)), "base": m.group(3).replace("charges", "").strip()},
                          "source_text": raw.strip()})
            continue
        m = re.search(rf"([A-Za-z][A-Za-z \-]*):\s*(?:([a-z][\w ]*?)\s+)?{CUR}\s*{NUM}\s+per\s+([\w\- ]+?)"
                      rf"(?:\s+per\s+(\w+))?\.?$", clean_label(line), re.I)
        if m:
            item = m.group(2) or m.group(1)
            unit = m.group(5) + (f"-{m.group(6)}" if m.group(6) else "")
            rules.append({"item": clean_label(item), "rule_type": "unit_price", "valid_from": valid_from,
                          "params": {"price": number(m.group(4)), "currency": m.group(3), "unit": unit.strip()},
                          "source_text": raw.strip()})
            continue
        if re.search(rf"annex|attached|rate card|{CUR}\s*\d|\d\s*%", line, re.I):
            review.append({"reason": "price terms not understood", "source_text": raw.strip()})
    by_item = defaultdict(list)
    for r in rules:
        by_item[(r["item"].lower(), r["rule_type"])].append(r)
    for group in by_item.values():
        group.sort(key=lambda r: r["valid_from"])
        for a, b in zip(group, group[1:]):
            a["valid_to"] = b["valid_from"]
    if not rules:
        review.append({"reason": "no price rules found", "source_text": ""})
    return (supplier.group(1).strip() if supplier else None), start, rules, review


def store(db, contract_id, supplier, start, rules, review):
    db.executescript(SCHEMA)
    db.execute("DELETE FROM price_rules WHERE contract_id = ?", (contract_id,))
    db.execute("DELETE FROM review_items WHERE contract_id = ?", (contract_id,))
    db.execute("INSERT OR REPLACE INTO contracts VALUES (?, ?, ?, ?)", (contract_id, supplier, None, start))
    for r in rules:
        db.execute("INSERT INTO price_rules VALUES (?, ?, ?, ?, ?, ?, ?)", (contract_id, r["item"], r["rule_type"],
                   json.dumps(r["params"]), r["valid_from"], r.get("valid_to"), r["source_text"]))
    for r in review:
        db.execute("INSERT INTO review_items VALUES (?, ?, ?)", (contract_id, r["reason"], r["source_text"]))


def active(rules, kind, item_words, date):
    best, score = None, 0
    for r in rules:
        if r["rule_type"] != kind or not (r["valid_from"] <= date and (not r.get("valid_to") or date < r["valid_to"])):
            continue
        s = len(words(r["item"]) & item_words)
        if s > score:
            best, score = r, s
    return best


def tier_cost(tiers, qty):
    cost = 0.0
    for lo, hi, price in tiers:
        top = qty if hi is None else min(qty, hi)
        if top >= lo:
            cost += (top - lo + 1) * price
    return cost


def check(rules, invoice_rows):
    out, review_lines, expected = [], [], {}
    months = defaultdict(list)
    for r in invoice_rows:
        months[r["date"][:7]].append(r)
    for month, rows in months.items():
        used = defaultdict(float)
        totals = defaultdict(float)
        qty_by_item = defaultdict(float)
        for r in rows:
            w = words(r["description"])
            rule = active(rules, "unit_price", w, r["date"])
            if rule:
                qty_by_item[rule["item"]] += float(r["quantity"])
        for r in rows:
            w, d, qty = words(r["description"]), r["date"], float(r["quantity"])
            if active(rules, "percent_of", w, d):
                continue
            unit = active(rules, "unit_price", w, d)
            tier = active(rules, "graduated_tiers", w, d)
            if tier and len(words(tier["item"]) & w) >= (len(words(unit["item"]) & w) if unit else 0):
                before = used[tier["item"]]
                used[tier["item"]] += qty
                exp = tier_cost(tier["params"]["tiers"], before + qty) - tier_cost(tier["params"]["tiers"], before)
                src = tier["source_text"]
            elif unit:
                exp = qty * unit["params"]["price"]
                disc = active(rules, "volume_discount", w, d)
                if disc and qty_by_item[unit["item"]] > disc["params"]["above"]:
                    exp *= 1 - disc["params"]["pct"] / 100
                src = unit["source_text"]
            else:
                review_lines.append(int(r["line"]))
                continue
            expected[int(r["line"])] = (exp, src)
            totals[month] += exp
        minimum = active(rules, "minimum_charge", set(), rows[0]["date"]) or \
            next((x for x in rules if x["rule_type"] == "minimum_charge"), None)
        priced = [int(r["line"]) for r in rows if int(r["line"]) in expected]
        if minimum and priced and totals[month] < minimum["params"]["amount"]:
            last = priced[-1]
            exp, _ = expected[last]
            expected[last] = (exp + minimum["params"]["amount"] - totals[month], minimum["source_text"])
        for r in rows:
            w, d = words(r["description"]), r["date"]
            pct = active(rules, "percent_of", w, d)
            if pct:
                base = sum(expected[int(x["line"])][0] for x in rows if int(x["line"]) in expected and
                           words(pct["params"]["base"]) & words(x["description"]))
                expected[int(r["line"])] = (base * pct["params"]["pct"] / 100, pct["source_text"])
    for r in invoice_rows:
        n = int(r["line"])
        if n in expected:
            exp, src = expected[n]
            if float(r["amount"]) > round(exp, 2) + 0.005:
                out.append({"line": n, "charged": float(r["amount"]), "expected": round(exp, 2), "evidence": src})
    return out, review_lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("contracts", nargs="+")
    ap.add_argument("--invoice", required=True)
    ap.add_argument("--db", default="terms.db")
    a = ap.parse_args()
    text = "\n".join(open(p).read() for p in a.contracts)
    contract_id = hashlib.sha256(text.encode()).hexdigest()[:16]
    supplier, start, rules, review = parse(text)
    db = sqlite3.connect(a.db)
    store(db, contract_id, supplier, start, rules, review)
    db.commit()
    with open(a.invoice) as f:
        rows = list(csv.DictReader(f))
    flags, unmatched = check(rules, rows) if rules else ([], [int(r["line"]) for r in rows])
    print(json.dumps({"flags": flags, "needs_review": bool(review or unmatched), "review": review,
                      "unmatched_lines": unmatched}))


if __name__ == "__main__":
    main()
