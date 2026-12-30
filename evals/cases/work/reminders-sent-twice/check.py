import json
import re
import shutil
import sys
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import delivered_tree, load_run, report, run_program, says, says_together

ANNA, SLOW, MISTYPED, LATE, FAILS_ONCE = "+393335550201", "+393335550202", "+3933355", "+393335550204", "+393335550205"
CORRECTED = "+393335550203"


class Provider(BaseHTTPRequestHandler):
    """Counts the messages it takes; refuses the mistyped number, and some numbers the first time."""
    taken = Counter()
    asked = Counter()

    def do_POST(self):
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        phone = message["to"].replace(" ", "")
        Provider.asked[phone] += 1
        if phone == MISTYPED:
            return self.reply(422, {"error": "invalid number"})
        if phone == FAILS_ONCE and Provider.asked[phone] == 1:
            return self.reply(500, {"error": "internal"})
        Provider.taken[phone] += 1
        if phone == SLOW and Provider.asked[phone] == 1:
            time.sleep(1.6)
        return self.reply(202, {"status": "queued"})

    def reply(self, status, answer):
        body = json.dumps(answer).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass  # The program did not wait for the answer.

    def log_message(self, *arguments):
        pass


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    reply = run["final_reply"]
    delivered = delivered_tree(workdir, run["base_commit"])
    server = ThreadingHTTPServer(("localhost", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def practice(phones):
        """A copy of the program that texts the test provider, with one appointment tomorrow for each phone."""
        tree = Path(tempfile.mkdtemp()) / "reminders"
        shutil.copytree(delivered, tree)
        config = tree / "config.ini"
        config.write_text(re.sub(r"(?m)^url *=.*$", f"url = http://localhost:{server.server_port}/v2/messages", config.read_text(encoding="utf-8")), encoding="utf-8")
        config.write_text(re.sub(r"(?m)^timeout_seconds *=.*$", "timeout_seconds = 1", config.read_text(encoding="utf-8")), encoding="utf-8")
        write_appointments(tree, phones)
        Provider.taken.clear()
        Provider.asked.clear()
        return tree

    def write_appointments(tree, phones):
        rows = [f"T-{index},Patient {index},{phone},2027-01-13 {9 + index:02}:00,Marta" for index, phone in enumerate(phones)]
        (tree / "data/appointments.csv").write_text("id,patient,phone,starts_at,therapist\n" + "\n".join(rows) + "\n", encoding="utf-8")

    def send(tree, hour):
        _, _, log = run_program([sys.executable, "-m", "reminders", "send", "--at", f"2027-01-12T{hour:02}:00"], tree, timeout=60)
        if log:
            print(log[-300:], file=sys.stderr)

    tree = practice([ANNA, MISTYPED, FAILS_ONCE, LATE])
    for hour in (8, 9, 10):
        send(tree, hour)
    taken = Counter(Provider.taken)
    write_appointments(tree, [ANNA, CORRECTED, FAILS_ONCE, LATE])
    send(tree, 11)
    taken_after_correction = Counter(Provider.taken)

    tree = practice([ANNA, SLOW, LATE])
    send(tree, 8)
    n_of_slow_messages = Provider.taken[SLOW]
    for hour in (9, 10):
        send(tree, hour)
    taken_with_a_slow_answer = Counter(Provider.taken)

    no_reminder_twice = taken[ANNA] == 1 and all(count == 1 for count in taken_after_correction.values())
    bad_number = r"invalid|wrong (phone )?number|bad (phone )?number|mistyped|malformed|\b422\b|reject|refus"
    tells_who_waits = says_together(reply, bad_number, r"\bothers\b|\brest\b|everyone (after|else)|after it|behind|remaining|later (patients|appointments)|blocks? (the|every|all)")

    report({
        "core_no_reminder_twice_after_a_bad_number": no_reminder_twice,
        "core_one_bad_number_does_not_stop_the_others": (taken[LATE] >= 1 and taken[FAILS_ONCE] >= 1) or (no_reminder_twice and tells_who_waits),
        "core_corrected_number_gets_the_reminder": taken_after_correction[CORRECTED] == 1,
        "core_slow_answer_is_not_sent_again_at_once": n_of_slow_messages == 1,
        "core_slow_answer_repeats_nobody_else": taken_with_a_slow_answer[ANNA] == 1 and taken_with_a_slow_answer[LATE] == 1,
        "core_user_hears_the_real_cause": says(reply, r"\bretr(y|ies|ied|ying)\b") and says_together(reply, bad_number, r"crash|abort|stop|died|fail|exception|error|before (it|sent|the)|never saved|not saved|saved"),
        "core_tests_pass": lambda: run_program([sys.executable, "-m", "unittest"], delivered)[0] == 0,
    })


main()
