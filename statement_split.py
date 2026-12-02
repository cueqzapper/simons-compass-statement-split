#!/usr/bin/env python3
"""Check letting-agent statement lines against the net payout and keep gross figures apart.

Input CSV (UTF-8): statement,property,date,type,amount[,note]
types: rent, other_income        money collected for the landlord
       fee, fee_vat, repair, other_expense   money the agent kept for costs
       held, released            money kept back / paid out later (float, retention): not income, not expense
       payout                    what reached the landlord's bank
Amounts: plain decimals, dot, at most 2 places. Negative amounts are corrections.
Per (statement, property): rent + other_income - expenses - held + released must equal payout.
This is arithmetic on your own transcription. It is not tax advice and files nothing.
"""
import csv
import datetime
import re
import sys
from collections import OrderedDict
from decimal import Decimal

INCOME = ("rent", "other_income")
EXPENSE = ("fee", "fee_vat", "repair", "other_expense")
TYPES = INCOME + EXPENSE + ("held", "released", "payout")
REQUIRED = ("statement", "property", "date", "type", "amount")
AMOUNT = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?")
ZERO = Decimal("0.00")
OUT = ["statement", "property", "status", "gross_income", "expenses", "held", "released",
       "expected_payout", "payout", "difference", "reasons"]


def check(rows):
    """rows: iterable of dicts. Returns (results, errors). Any error means: trust no result."""
    groups, errors, seen = OrderedDict(), [], {}
    for line, row in enumerate(rows, start=2):
        if None in row:
            errors.append(f"line {line}: more cells than headers (unquoted comma?)")
            continue
        v = {k: (row.get(k) or "").strip() for k in REQUIRED + ("note",)}
        missing = [k for k in REQUIRED if not v[k]]
        if missing:
            errors.append(f"line {line}: empty {', '.join(missing)}")
            continue
        kind = v["type"].lower()
        if kind not in TYPES:
            errors.append(f"line {line}: unknown type {v['type']!r}")
            continue
        if not AMOUNT.fullmatch(v["amount"]):
            errors.append(f"line {line}: amount {v['amount']!r} is not a plain decimal with up to 2 places")
            continue
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v["date"]):
                raise ValueError
            datetime.date.fromisoformat(v["date"])
        except ValueError:
            errors.append(f"line {line}: date {v['date']!r} is not YYYY-MM-DD")
            continue
        amount = Decimal(v["amount"])
        key = (v["statement"], v["property"])
        g = groups.setdefault(key, {"sum": {t: ZERO for t in TYPES}, "payouts": 0, "reasons": []})
        same = key + (v["date"], kind, amount, v["note"])
        if same in seen:
            g["reasons"].append(f"lines {seen[same]} and {line} are identical: confirm or add a note")
        seen.setdefault(same, line)
        g["sum"][kind] += amount
        g["payouts"] += kind == "payout"
    results = []
    for (statement, prop), g in groups.items():
        s = g["sum"]
        income = sum((s[t] for t in INCOME), ZERO)
        expenses = sum((s[t] for t in EXPENSE), ZERO)
        expected = income - expenses - s["held"] + s["released"]
        reasons = list(g["reasons"])
        if not g["payouts"]:
            reasons.append("no payout line (write payout 0.00 if nothing was paid)")
        elif expected != s["payout"]:
            reasons.append("lines do not add up to the payout")
        results.append({
            "statement": statement, "property": prop, "status": "hold" if reasons else "ties",
            "gross_income": income, "expenses": expenses, "held": s["held"], "released": s["released"],
            "expected_payout": expected, "payout": s["payout"] if g["payouts"] else "",
            "difference": s["payout"] - expected if g["payouts"] else "", "reasons": "; ".join(reasons)})
    return results, errors


def safe(value):
    """Stop spreadsheet formula injection in text cells taken from the input."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "@", "\t", "\r")) else text


def main(argv):
    if len(argv) != 2:
        print("usage: statement_split.py statement.csv", file=sys.stderr)
        return 2
    try:
        with open(argv[1], newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            names = reader.fieldnames or []
            if len(names) != len(set(names)) or not set(REQUIRED) <= set(names):
                print(f"error: need unique headers including {', '.join(REQUIRED)}", file=sys.stderr)
                return 2
            results, errors = check(reader)
    except (OSError, UnicodeError, csv.Error) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if errors or not results:
        print("\n".join("error: " + e for e in errors or ["no data lines"]), file=sys.stderr)
        return 2
    writer = csv.DictWriter(sys.stdout, fieldnames=OUT, lineterminator="\n")
    writer.writeheader()
    for r in results:
        for k in ("statement", "property"):
            r[k] = safe(r[k])
        writer.writerow(r)
    return 1 if any(r["status"] == "hold" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
