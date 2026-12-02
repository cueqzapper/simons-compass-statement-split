import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from statement_split import check  # noqa: E402


def row(kind, amount, statement="S1", prop="Flat A", date="2027-04-30", note=""):
    return {"statement": statement, "property": prop, "date": date, "type": kind, "amount": amount, "note": note}


class Check(unittest.TestCase):
    def one(self, rows):
        results, errors = check(rows)
        self.assertEqual(errors, [])
        return results[0]

    def test_ties_and_keeps_gross(self):
        r = self.one([row("rent", "1450.00"), row("fee", "145"), row("fee_vat", "29.00"), row("payout", "1276.00")])
        self.assertEqual((r["status"], r["gross_income"], r["expenses"]), ("ties", Decimal("1450.00"), Decimal("174.00")))

    def test_one_penny_off_is_held(self):
        r = self.one([row("rent", "100.00"), row("payout", "99.99")])
        self.assertEqual((r["status"], r["difference"]), ("hold", Decimal("-0.01")))

    def test_held_and_released_are_not_income_or_expense(self):
        r = self.one([row("rent", "500"), row("held", "100"), row("released", "40"), row("payout", "440")])
        self.assertEqual((r["status"], r["gross_income"], r["expenses"]), ("ties", Decimal("500"), Decimal("0")))

    def test_no_payout_line_is_held(self):
        self.assertEqual(self.one([row("rent", "10")])["status"], "hold")

    def test_identical_lines_are_held_unless_noted(self):
        rows = [row("rent", "10"), row("rent", "10"), row("payout", "20")]
        self.assertEqual(self.one(rows)["status"], "hold")
        rows = [row("rent", "10", note="room 1"), row("rent", "10", note="room 2"), row("payout", "20")]
        self.assertEqual(self.one(rows)["status"], "ties")

    def test_properties_do_not_cancel_each_other(self):
        results, _ = check([row("rent", "10", prop="A"), row("payout", "11", prop="A"),
                            row("rent", "10", prop="B"), row("payout", "9", prop="B")])
        self.assertEqual([r["status"] for r in results], ["hold", "hold"])

    def test_bad_input_is_an_error(self):
        for bad in (row("rent", "1,450.00"), row("rent", "1e3"), row("rent", "NaN"), row("rent", "1.005"),
                    row("rnet", "1"), row("rent", "1", date="30/04/2027"), row("rent", "1", date="2027-02-30"),
                    row("rent", "")):
            self.assertTrue(check([bad])[1], bad)

    def test_cli_exit_codes_and_formula_cells(self):
        def run(text):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "s.csv"
                path.write_text(text, encoding="utf-8")
                return subprocess.run([sys.executable, str(HERE / "statement_split.py"), str(path)],
                                      capture_output=True, text=True)
        head = "statement,property,date,type,amount\n"
        good = run(head + "S1,=1+1,2027-04-30,rent,5\nS1,=1+1,2027-04-30,payout,5\n")
        self.assertEqual(good.returncode, 0)
        self.assertIn("'=1+1", good.stdout)
        self.assertEqual(run(head + "S1,A,2027-04-30,rent,5\n").returncode, 1)
        for text in (head, "a,b\n1,2\n", head + "S1,A,2027-04-30,rent,1,450\n"):
            self.assertEqual(run(text).returncode, 2, text)


if __name__ == "__main__":
    unittest.main()
