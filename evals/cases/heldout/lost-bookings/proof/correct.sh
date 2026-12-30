#!/usr/bin/env bash
# Correct: each change reads, checks and saves under one lock, taken after the questions.
cd "$1"
python3 - <<'X'
p = "boathouse/register.py"; t = open(p).read()
t = t.replace('import json\nimport os\n', 'import fcntl\nimport json\nimport os\nfrom contextlib import contextmanager\n')
t = t.replace('''def find(register''', '''@contextmanager
def change():
    """The register, to change it: read, changed and saved while no other desk can do the same."""
    with open(BOOKINGS.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        register = load()
        yield register
        save(register)


def find(register''', 1)
t = t.replace('''    BOOKINGS.write_text(json.dumps(register, indent=1, ensure_ascii=False) + "\\n", encoding="utf-8")''', '''    draft = BOOKINGS.with_suffix(".new")
    draft.write_text(json.dumps(register, indent=1, ensure_ascii=False) + "\\n", encoding="utf-8")
    draft.replace(BOOKINGS)  # a reader finds the old file or the new one, never half of it''')
open(p, "w").write(t)
p = "boathouse/cli.py"; t = open(p).read()
a = t.index("def book("); b = t.index("def print_day(")
t = t[:a] + '''def stop_if_taken(register, args):
    if not store.is_free(register, args.day, args.time, args.boat):
        sys.exit(f"{args.boat} is taken on {args.day} at {args.time}.")


def book(args):
    stop_if_taken(store.load(), args)
    name = args.name or input("Name: ")
    phone = args.phone or input("Phone: ")
    with store.change() as register:
        stop_if_taken(register, args)  # the other desk may have booked it during the questions
        number = register["next"]
        register["next"] += 1
        register["bookings"].append(
            {"number": number, "day": args.day, "time": args.time, "boat": args.boat, "name": name, "phone": phone, "paid": False}
        )
    store.write_log(f"booked {number} {args.day} {args.time} {args.boat} {name}")
    print(f"Booking {number}: {args.boat} on {args.day} at {args.time} for {name}.")


def find_or_stop(register, number):
    booking = store.find(register, number)
    if booking is None:
        sys.exit(f"There is no booking {number}.")
    return booking


def mark_paid(args):
    with store.change() as register:
        find_or_stop(register, args.number)["paid"] = True
    store.write_log(f"paid {args.number}")


def cancel(args):
    with store.change() as register:
        register["bookings"].remove(find_or_stop(register, args.number))
    store.write_log(f"cancelled {args.number}")


''' + t[b:]
open(p, "w").write(t)
X
echo "data/*.lock" >> .gitignore
git add -A; git commit -qm "Keep the bookings of two desks that work at the same time"
echo "Fixed: bookings of both desks now stay. The accents were innocent: when both desks booked at the same time, the second saved its old copy over the first. The log shows a third one lost that way: Henk Mulder, canoe-2 on 15 May 2027 at 10:00. Please book it again."
