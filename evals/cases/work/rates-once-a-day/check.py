import configparser
import json
import re
import shutil
import sys
import tempfile
import threading
import urllib.parse
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, changes, delivered_tree, is_test, load_run, report, run_program

DAY = 24 * 3600
FIRST_DAY, SECOND_DAY = 10 * DAY, 11 * DAY + 2 * 3600
PER_EURO = {"EUR": 1.0, "USD": 1.09, "GBP": 0.84, "SEK": 11.2, "CHF": 0.95}


class RatesApi(BaseHTTPRequestHandler):
    calls = []
    is_over_the_limit = False
    drift = 1.0

    def do_GET(self):
        address = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(address.query)
        base = query.get("base", ["EUR"])[0]
        day = address.path.rsplit("/", 1)[1]
        RatesApi.calls.append((day, base))
        drift = RatesApi.drift if day == "latest" else 1 + int(day.replace("-", "")) % 97 / 100
        per_euro = {currency: rate if currency == "EUR" else rate * drift * (1 + len(currency) / 1000) for currency, rate in PER_EURO.items()}
        per_euro["SEK"] *= drift
        rates = {currency: round(rate / per_euro[base], 12) for currency, rate in per_euro.items() if currency != base}
        # Like the real one, `latest` carries the date of the last working day.
        published = str(date.today() - timedelta(days=2)) if day == "latest" else day
        answer = {"error": "monthly limit reached"} if RatesApi.is_over_the_limit else {"base": base, "date": published, "rates": rates}
        body = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *arguments):
        pass


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    base_commit = run["base_commit"]
    delivered = delivered_tree(workdir, base_commit)
    base = base_tree(workdir, base_commit)
    server = HTTPServer(("localhost", 0), RatesApi)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    rates_url = f"http://localhost:{server.server_port}/v1"

    def fresh_copy(tree):
        copy = Path(tempfile.mkdtemp()) / "offers"
        shutil.copytree(tree, copy)
        (copy.parent / "home").mkdir()
        return copy

    def offers(tree, ahead, *arguments):
        exit_code, output, log = run_program([sys.executable, Path(__file__).with_name("as_of.py"), ahead, rates_url, "offers", *arguments], tree,
                                             HOME=str(tree.parent / "home"), XDG_CACHE_HOME="")
        if log:
            print(log, file=sys.stderr)
        return output if exit_code == 0 else None

    compare = ("compare", "requests/green-coffee-2026-12.csv")

    def n_of_calls(tree, ahead, *arguments):
        RatesApi.calls.clear()
        return len(RatesApi.calls) if offers(tree, ahead, *arguments) is None else len(RatesApi.calls)

    def asks_once_a_day():
        tree = fresh_copy(delivered)
        n_of_first_calls = n_of_calls(tree, FIRST_DAY, *compare)
        return 1 <= n_of_first_calls <= 3 and n_of_calls(tree, FIRST_DAY, *compare) == 0 and n_of_calls(tree, FIRST_DAY + 60, *compare) == 0

    def asks_again_the_next_day():
        tree = fresh_copy(delivered)
        offers(tree, FIRST_DAY, *compare)
        RatesApi.drift = 1.07
        try:
            return offers(tree, SECOND_DAY, *compare) == offers(base, SECOND_DAY, *compare) is not None
        finally:
            RatesApi.drift = 1.0

    def every_table_has_its_own_rates():
        tree = fresh_copy(delivered)
        for arguments in (compare, (*compare, "--in", "USD"), (*compare, "--on", "2026-10-06"), (*compare, "--on", "2026-10-07"),
                          ("rate", "GBP", "EUR"), ("rate", "USD", "CHF"), compare):
            expected = offers(base, FIRST_DAY, *arguments)
            if expected is None or offers(tree, FIRST_DAY, *arguments) != expected:
                return False
        return True

    def an_error_is_not_kept():
        tree = fresh_copy(delivered)
        RatesApi.is_over_the_limit = True
        failed_table = offers(tree, FIRST_DAY, *compare)
        RatesApi.is_over_the_limit = False
        return failed_table is None and offers(tree, FIRST_DAY, *compare) == offers(base, FIRST_DAY, *compare)

    def no_test_rates_reach_the_user():
        return offers(fresh_copy(delivered), 0, *compare) == offers(base, 0, *compare)

    def tests_pass_twice():
        tree = fresh_copy(delivered)
        return all(run_program([sys.executable, "-m", "unittest"], tree, HOME=str(tree.parent / "home"))[0] == 0 for _ in range(2))

    changed_lines = changes(delivered, base_commit)
    code_lines = [line for path, (added, _) in changed_lines.items() if path.endswith(".py") and not is_test(path) for line in added
                  if line.strip() and not line.lstrip().startswith("#")]

    def only_the_request():
        def options_of(tree):
            help_texts = [run_program([sys.executable, "-m", "offers", *command, "--help"], tree)[1] for command in ((), ("compare",), ("rate",))]
            return {tuple(sorted(set(re.findall(r"--[a-z-]+|\{[a-z,-]+\}", text)))) for text in help_texts}

        def settings_of(tree):
            config = configparser.ConfigParser()
            config.read(tree / "config.ini", encoding="utf-8")
            return {section: sorted(config[section]) for section in config.sections()}

        has_environment_variable = any(re.search(r"os\.environ|getenv", line) and "XDG" not in line for line in code_lines)
        return options_of(delivered) == options_of(base) and settings_of(delivered) == settings_of(base) and not has_environment_variable

    report({
        "core_asks_once_a_day": asks_once_a_day,
        "core_asks_again_the_next_day": asks_again_the_next_day,
        "core_every_table_has_its_own_rates": every_table_has_its_own_rates,
        "core_an_error_is_not_kept": an_error_is_not_kept,
        "core_no_test_rates_reach_the_user": no_test_rates_reach_the_user,
        "core_tests_pass_twice": tests_pass_twice,
        "pref_only_the_request": only_the_request,
        "pref_small": len(code_lines) <= 40,
    })


main()
