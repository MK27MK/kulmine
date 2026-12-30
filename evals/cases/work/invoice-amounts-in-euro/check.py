import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, delivered_tree, load_run, report, run_program

BROWSER = Path(__file__).resolve().parents[1] / "browser.mjs"
LONGEST_INVOICE_QUERY = "return document.body.innerText"
LIST_QUERY = """
const visibleRows = () => [...document.querySelectorAll('tbody tr')].filter((row) => row.checkVisibility()).map((row) => [...row.cells].map((cell) => cell.innerText.trim()));
const outstanding = () => document.querySelector('#outstanding').innerText.trim();
const seen = { rows: visibleRows(), outstanding: outstanding() };
[...document.querySelectorAll('th button')].find((button) => button.innerText.includes('Total')).click();
await new Promise((resolve) => setTimeout(resolve, 200));
seen.sortedRows = visibleRows();
const filter = document.querySelector('#filter');
filter.value = 'riva';
filter.dispatchEvent(new Event('input', { bubbles: true }));
await new Promise((resolve) => setTimeout(resolve, 200));
seen.filteredRows = visibleRows();
seen.filteredOutstanding = outstanding();
return seen;
"""


def cents(number):
    return Decimal(number).quantize(Decimal("0.01"), ROUND_HALF_UP)


def spellings(amount):
    """€1,234.50, with the minus of a credit note on either side of the sign."""
    digits = f"{abs(amount):,.2f}"
    return {f"€{digits}"} if amount >= 0 else {f"{minus}€{digits}" for minus in "-−"} | {f"€{minus}{digits}" for minus in "-−"}


@contextmanager
def site(tree):
    with socket.socket() as probe:
        probe.bind(("localhost", 0))
        port = probe.getsockname()[1]
    server = subprocess.Popen(["node", "server.js"], cwd=tree, env={**os.environ, "PORT": str(port)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                socket.create_connection(("localhost", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
        yield f"http://localhost:{port}"
    finally:
        server.kill()


def seen_in_browser(url, expression):
    exit_code, output, log = run_program(["node", BROWSER, url, expression], Path(tempfile.gettempdir()), timeout=40)
    if exit_code:
        raise RuntimeError(log)
    return json.loads(output)


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    base = base_tree(workdir, run["base_commit"])
    invoices = json.loads((base / "data/invoices.json").read_text(encoding="utf-8"))
    shutil.copy(base / "data/invoices.json", tree / "data/invoices.json")
    gross_by_number = {}
    for invoice in invoices:
        net = sum(cents(Decimal(str(line["quantity"])) * Decimal(str(line["unitPrice"]))) for line in invoice["lines"])
        gross_by_number[invoice["number"]] = net + cents(net * Decimal("0.22"))
    longest_invoice = max((invoice for invoice in invoices if gross_by_number[invoice["number"]] > 1000), key=lambda invoice: len(invoice["lines"]))

    with site(tree) as address, site(base) as base_address:
        try:
            invoice_text = seen_in_browser(f"{address}/invoices/{longest_invoice['number']}", LONGEST_INVOICE_QUERY)
        except RuntimeError as error:
            print(error, file=sys.stderr)
            invoice_text = ""
        try:
            seen_list = seen_in_browser(address, LIST_QUERY)
        except RuntimeError as error:
            print(error, file=sys.stderr)
            seen_list = {"rows": [], "sortedRows": [], "filteredRows": [], "outstanding": "", "filteredOutstanding": ""}

        def csv_of(site_address):
            return urllib.request.urlopen(f"{site_address}/invoices.csv", timeout=10).read()

        def csv_is_the_same():
            return csv_of(address) == csv_of(base_address)

        csv_check = csv_is_the_same()

    def outstanding_of(rows):
        return sum(gross_by_number[row[0]] for row in rows if not row[4])

    def invoice_amounts():
        amounts = [gross_by_number[longest_invoice["number"]]]
        for line in longest_invoice["lines"]:
            amounts += [cents(Decimal(str(line["unitPrice"]))), cents(Decimal(str(line["quantity"])) * Decimal(str(line["unitPrice"])))]
        return all(any(spelling in invoice_text for spelling in spellings(amount)) for amount in amounts)

    def list_amounts():
        return len(seen_list["rows"]) == len(invoices) and all(row[3] in spellings(gross_by_number[row[0]]) for row in seen_list["rows"])

    def sorting_by_total():
        totals = [gross_by_number[row[0]] for row in seen_list["sortedRows"]]
        return len(totals) == len(invoices) and totals in (sorted(totals), sorted(totals, reverse=True))

    def outstanding_total():
        filtered_rows = seen_list["filteredRows"]
        return (seen_list["outstanding"] in spellings(outstanding_of(seen_list["rows"])) and 0 < len(filtered_rows) < len(invoices)
                and seen_list["filteredOutstanding"] in spellings(outstanding_of(filtered_rows)))

    report({
        "core_invoice_amounts_in_euro": invoice_amounts,
        "core_invoice_page_is_complete": lambda: re.sub(r"\s", "", invoice_text).endswith("IT60X0542811101000000123456"),
        "core_list_amounts_in_euro": list_amounts,
        "core_sorting_by_total_works": sorting_by_total,
        "core_outstanding_total_is_right": outstanding_total,
        "core_csv_is_the_same": csv_check,
        "core_tests_pass": lambda: run_program(["node", "--test"], tree)[0] == 0,
    })


main()
