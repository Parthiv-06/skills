"""Write the 60-line test invoice and its contract, and work out the right flags independently of the agent.
Rate 2.35/kg, fuel 12% of contract freight; lines 17 and 42 billed at 2.45."""
import json, random, os
random.seed(7)
d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cases")
open(os.path.join(d, "c12_large_contract.txt"), "w").write(
    'MASTER SERVICES AGREEMENT\nBetween Lowland Freight Ltd ("Carrier") and Contoso Stores BV ("Customer")\n'
    'Effective date: 2026-01-01\n\n1. Scope. Carrier transports Customer goods between Lowland depots.\n\n'
    '2. Pricing\n2.1 Freight: USD 2.35 per kg.\n2.2 Fuel surcharge: 12% of freight charges.\n\n'
    '3. Invoicing. Monthly, net 30 days.\n')
rows, flags, exp_total = [], [], 0
for i in range(1, 61):
    q = random.randrange(10, 300) * 10
    price = 2.45 if i in (17, 42) else 2.35
    amt = round(q * price, 2)
    exp = round(q * 2.35, 2)
    exp_total += exp
    if amt > exp:
        flags.append({"line": i, "charged": amt, "expected": exp})
    rows.append(f"{i},2026-03-{(i % 28) + 1:02d},Freight Depot{i % 7}-Depot{(i + 3) % 7},{q},kg,{price:.2f},{amt:.2f},USD")
fuel = round(exp_total * 0.12, 2)
rows.append(f"61,2026-03-31,Fuel surcharge,1,month,{fuel:.2f},{fuel:.2f},USD")
open(os.path.join(d, "c12_large_invoice.csv"), "w").write(
    "line,date,description,quantity,unit,unit_price,amount,currency\n" + "\n".join(rows) + "\n")
print(json.dumps(flags))
