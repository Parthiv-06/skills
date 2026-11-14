"""Find where an agent is fitted to the example it was built from: its names, prices, and wording.
Static and language-agnostic; tests, fixtures, docstrings, and the samples themselves are skipped."""
USAGE = """Usage:
  python3 find_overfit.py --samples FILE [FILE ...] --code DIR [--out overfit.json]

Reads the sample inputs the agent was built from, pulls out what is specific to them, and searches the
agent's code, prompts, and SQL for it:

  LEAK-NAME      a proper name from the sample (supplier, customer, place) in code      blocker
  LEAK-VALUE     a price, rate, or date from the sample as a literal in code             blocker
  LEAK-PATTERN   a regex or prompt that copies the sample's wording (3+ words in order)  major
  SHAPED-SCHEMA  a table or column named after the sample: its names, units, currency    blocker
                 (acme_terms, freight_rate_usd_per_kg) instead of rows of typed rules
Skipped: tests/, test_*, fixtures/, samples/, sample/, examples/, docs/, the sample files, and anything
listed with --exclude. Every finding is a lead with file:line; read it before reporting."""
import ast
import csv
import json
import os
import re
import sys

CODE_EXT = (".py", ".sql", ".ts", ".js", ".go", ".java", ".rb", ".md", ".txt", ".yaml", ".yml", ".json", ".j2",
            ".jinja", ".prompt", ".toml")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "tests", "test", "fixtures", "samples", "sample",
             "examples", "docs", "dist", "build"}
GENERIC = {"the", "and", "between", "agreement", "contract", "invoice", "customer", "supplier", "carrier", "services",
           "service", "master", "monthly", "effective", "date", "scope", "pricing", "invoicing", "net", "days", "total",
           "amount", "price", "rate", "quantity", "line", "description", "unit", "currency", "terms", "schedule",
           "annex", "clause", "page", "dear", "regards", "item", "items", "goods", "order", "orders", "ltd", "inc",
           "gmbh", "llc", "plc", "limited", "company", "note", "notes", "with", "from", "this", "that", "for"}
UNITS = {"usd", "eur", "gbp", "inr", "jpy", "kg", "kgs", "lb", "lbs", "km", "mile", "miles", "pallet", "pallets",
         "parcel", "parcels", "hour", "hours", "day", "days", "month", "tonne", "tonnes", "ton", "litre", "liter"}
TRIVIAL_NUMBERS = {0, 1, 2, 3, 4, 5, 10, 12 * 0 + 100, 1000, 0.5, 0.01, 24, 60, 30, 365, 7}


def norm_words(text):
    text = re.sub(r"\d[\d.,]*", " # ", text)
    return [w for w in re.findall(r"[a-z]+|#|%", text.lower())]


SUFFIX = r"(?:Ltd|Limited|GmbH|AG|Inc|LLC|plc|PLC|SA|S\.A\.|BV|B\.V\.|Corp|Co|Pvt|SAS|SpA|Oy|AB)\b"


def party_names(text):
    """Company and party names: 'X Ltd', 'between X and Y', 'X ("Carrier")'. Item words are not names."""
    found = set()
    for m in re.finditer(rf"\b((?:[A-Z][\w&'.\-]+\s+){{0,4}}[A-Z][\w&'.\-]+)\s+{SUFFIX}", text):
        found.add(m.group(1))
    for m in re.finditer(r"(?i:between)\s+(.+?)\s+(?:\(|and\b)(?:.*?\band\s+(.+?)\s*(?:\(|$|\n))?", text):
        found.update(g for g in m.groups() if g)
    for m in re.finditer(r"([A-Z][\w&.\- ]{2,40}?)\s*\(\s*[\"“']", text):
        found.add(m.group(1))
    names = set()
    for f in found:
        f = re.sub(rf"\s+{SUFFIX}.*$", "", f.strip()).strip(" ,.;:\"'")
        words = [w for w in re.split(r"\s+", f) if w]
        if words and words[0].lower() not in GENERIC and words[0][0].isupper():
            names.add(" ".join(words))
            if len(words[0]) >= 4:
                names.add(words[0])
    return names


def sample_facts(paths):
    names, values, phrases, words = set(), set(), set(), set()
    for p in paths:
        text = open(p, encoding="utf-8", errors="replace").read()
        if p.lower().endswith(".csv"):
            with open(p, newline="", encoding="utf-8", errors="replace") as f:
                for row in csv.reader(f):
                    for cell in row:
                        if re.fullmatch(r"\d+\.\d+", cell.strip()):
                            values.add(float(cell))
            text = text.replace(",", " ")
        names |= party_names(text)
        for m in re.finditer(r"(?:USD|EUR|GBP|INR|\$|€|£)\s*(\d[\d.,]*)|(\d[\d.,]*)\s*%|(\d[\d.,]*)\s*(?:per|/)\s*\w+|"
                             r"\b(\d+\.\d{2})\b|\b(\d{4}-\d{2}-\d{2})\b", text):
            raw = next(g for g in m.groups() if g)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                values.add(raw)
                continue
            try:
                v = float(raw.replace(",", ""))
            except ValueError:
                continue
            if v not in TRIVIAL_NUMBERS:
                values.add(v)
        toks = norm_words(text)
        for i in range(len(toks) - 2):
            gram = toks[i:i + 3]
            if sum(1 for w in gram if w not in GENERIC and w != "#") >= 2:
                phrases.add(" ".join(gram))
        words |= {w for w in toks if len(w) >= 4 and w not in GENERIC}
    return names, values, phrases, words


def code_files(root, exclude):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), root)
            if f.endswith(CODE_EXT) and not f.startswith("test_") and not any(e in rel for e in exclude) \
                    and f.lower() not in ("readme.md",):
                yield rel


def scan(samples, root, exclude=()):
    names, values, phrases, sample_words = sample_facts(samples)
    sample_abs = {os.path.abspath(s) for s in samples}
    findings = []

    def add(kind, sev, rel, n, token, detail):
        findings.append({"kind": kind, "severity": sev, "file": rel, "line": n, "token": str(token), "detail": detail})

    for rel in code_files(root, exclude):
        if os.path.abspath(os.path.join(root, rel)) in sample_abs:
            continue
        src = open(os.path.join(root, rel), encoding="utf-8", errors="replace").read()
        lines, doc_lines = src.splitlines(), set()
        if rel.endswith(".py"):
            try:
                for node in ast.walk(ast.parse(src)):
                    if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body \
                            and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                        doc_lines |= set(range(node.body[0].lineno, node.body[0].end_lineno + 1))
            except SyntaxError:
                pass
        for n, line in enumerate(lines, 1):
            if n in doc_lines or (re.match(r"\s*(#|//|--)", line) and not re.search(r"['\"]", line)):
                continue
            low = line.lower()
            for name in names:
                if re.search(rf"(?<![a-z]){re.escape(name.lower())}(?![a-z])", low):
                    add("LEAK-NAME", "blocker", rel, n, name, f"'{name}' comes from the sample; code must not know "
                        "which supplier or customer it is reading")
                    break
            for lit in re.findall(r"(?<![\w.])(\d+\.\d+|\d{2,})(?![\w.])", line):
                try:
                    v = float(lit)
                except ValueError:
                    continue
                if v in values and v not in TRIVIAL_NUMBERS:
                    add("LEAK-VALUE", "blocker", rel, n, lit, f"{lit} is a price, rate, or quantity from the sample, "
                        "hardcoded; it must come from the contract being read")
            for date in re.findall(r"\d{4}-\d{2}-\d{2}", line):
                if date in values:
                    add("LEAK-VALUE", "blocker", rel, n, date, "a date from the sample, hardcoded")
            for s in re.findall(r"r?['\"]{1,3}(.{8,}?)['\"]{1,3}", line):
                toks = norm_words(re.sub(r"\(\?[:!=<]?|\[[^\]]*\]|\\[a-z]|[+*?{}()|^$]", " # ", s))
                hits = [" ".join(toks[i:i + 3]) for i in range(len(toks) - 2) if " ".join(toks[i:i + 3]) in phrases]
                if hits:
                    add("LEAK-PATTERN", "major", rel, n, hits[0], "copies the sample's wording; a contract that says "
                        "it differently will not match")
                    break
            for m in re.finditer(r"(?i)\b(?:create\s+(?:table|view|materialized\s+view)\s+(?:if\s+not\s+exists\s+)?)"
                                 r"([\w.\"`]+)\s*(?:\(([^;]*)|as\b)", line):
                ident = m.group(1).strip('"`').lower()
                cols = re.findall(r"([a-z_][a-z0-9_]*)\s+(?:text|real|integer|numeric|decimal|varchar|float|int)",
                                  (m.group(2) or "").lower()) if m.group(2) else []
                for nm in [ident] + cols:
                    parts = set(nm.split("_"))
                    shaped = [p for p in parts if p in {x.lower() for x in names} or p in UNITS or
                              (p in sample_words and len(parts) >= 3)]
                    if shaped and (len(parts) >= 3 or parts & {x.lower() for x in names}):
                        add("SHAPED-SCHEMA", "blocker", rel, n, nm, f"named after the sample ({', '.join(sorted(shaped))});"
                            " a new contract shape would need a new table or column")
    seen, out = set(), []
    for f in findings:
        k = (f["kind"], f["file"], f["line"], f["token"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return {"samples": samples, "root": os.path.abspath(root), "findings": out,
            "facts": {"names": sorted(names), "values": sorted(map(str, values))}}


def main():
    a = sys.argv[1:]
    if "--samples" not in a or "--code" not in a or a[0] in ("-h", "--help"):
        sys.exit(USAGE)
    i, samples = a.index("--samples") + 1, []
    while i < len(a) and not a[i].startswith("--"):
        samples.append(a[i])
        i += 1
    root = a[a.index("--code") + 1]
    exclude = [a[j + 1] for j, x in enumerate(a) if x == "--exclude"]
    r = scan(samples, root, exclude)
    if "--out" in a:
        json.dump(r, open(a[a.index("--out") + 1], "w"), indent=1)
    print(f"Sample facts: names {r['facts']['names']}; values {r['facts']['values']}")
    by = {}
    for f in r["findings"]:
        by.setdefault(f["severity"], []).append(f)
    print(f"{len(r['findings'])} findings: " + ", ".join(f"{len(v)} {k}" for k, v in by.items()))
    for f in r["findings"]:
        print(f"{f['severity'].upper():8} {f['kind']:14} {f['file']}:{f['line']}  {f['token']}  - {f['detail']}")


if __name__ == "__main__":
    main()
