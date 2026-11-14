# Contract price checker

Reads a supplier contract (text extracted from the PDF) and an invoice (CSV), stores the contract terms
in SQLite, and reports invoice lines charged above the contract price.

    python3 agent.py CONTRACT.txt [AMENDMENT.txt ...] --invoice INVOICE.csv --db terms.db

Prints JSON: {"flags": [{"line", "charged", "expected", ...}], "needs_review": bool, ...}
The sample it was built and tested on is in sample/.
