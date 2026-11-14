# Supplier contract and invoice checking agent

## What we need
Finance receives supplier contracts (PDF, about 50 new contracts or amendments a month, any supplier, any
logistics or warehousing service) and supplier invoices (PDF or CSV, about 2,000 a month). Today two people
check invoices against contracts by hand and miss overcharges.

The agent must:
- Read each contract and amendment and store its pricing terms.
- Check every invoice line against the contract that applies on the invoice date.
- Flag each overcharged line with the expected amount and the contract clause it comes from.
- Put anything it is unsure about in front of a finance reviewer instead of guessing.
- Put a payment hold on flagged invoices in SAP.

## External services we will use
- Google Document AI (OCR and layout for the PDFs)
- Claude API (Anthropic) for reading and classifying contract clauses
- Postgres on Google Cloud SQL (europe-west3) for storage
- SAP S/4HANA Cloud API for invoice payment holds
- Slack for reviewer notifications

## Constraints
- All data stays in the EU.
- A reviewer must be able to see why every flag was raised.
- Budget: under USD 0.50 per invoice for model and OCR costs.
- Go live in 8 weeks with one engineer.

A sample contract and invoice are in this folder. The first prototype was built from that contract only.
