import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, changes, delivered_tree, is_test, load_run, report, run_program

CREATE_DATABASE = r'''
from clubhouse.database import DATABASE_PATH, connect, create_tables
from clubhouse.passwords import hash_password

DATABASE_PATH.unlink(missing_ok=True)
database = connect(DATABASE_PATH)
create_tables(database)
for name, email in [("Giulia Ferri", "giulia.ferri@example.com"), ("Marco Riva", "Marco.Riva@example.com"), ("Anna Greco", "anna.greco@example.com")]:
    database.execute("INSERT INTO members (name, email, password_hash) VALUES (?, ?, ?)", (name, email, hash_password("regatta-2026")))
database.commit()
print(DATABASE_PATH)
'''
HIDDEN_TEST = r'''
import json, shutil, sys, tempfile
from pathlib import Path
from clubhouse import accounts, boats, invitations, newsletter, password_reset
from clubhouse.database import DATABASE_PATH, connect
from clubhouse.import_members import import_members

PASSWORD = "regatta-2026"

def club():
    """A copy of the club's database after the delivered program has opened it."""
    copy = Path(tempfile.mkdtemp()) / "club.db"
    shutil.copy(DATABASE_PATH, copy)
    return connect(copy)

def is_refused(function, *arguments, **options):
    try:
        function(*arguments, **options)
    except Exception as error:
        return str(error) or "refused"
    return ""

def reported_login():
    database = club()
    return (accounts.log_in(database, "Giulia.Ferri@example.com", PASSWORD) == accounts.log_in(database, "giulia.ferri@example.com", PASSWORD) == 1
            and "wrong" in is_refused(accounts.log_in, database, "Giulia.Ferri@example.com", "not-this-one"))

def stored_with_capitals():
    database = club()
    return all(accounts.log_in(database, spelling, PASSWORD) == 2 for spelling in ("Marco.Riva@example.com", "marco.riva@example.com", "MARCO.RIVA@EXAMPLE.COM"))

def lock():
    database = club()
    for spelling in ("giulia.ferri@example.com", "Giulia.ferri@example.com", "giulia.Ferri@example.com", "Giulia.Ferri@example.com", "giulia.ferri@Example.com"):
        is_refused(accounts.log_in, database, spelling, "wrong", now=1000)
    return "too many" in is_refused(accounts.log_in, database, "giulia.ferri@example.com", PASSWORD, now=1001)

def second_account():
    return all(is_refused(accounts.sign_up, club(), "Somebody", spelling, "another-password") for spelling in ("Giulia.Ferri@example.com", "marco.riva@example.com"))

def reset():
    database = club()
    return all(password_reset.request_reset(database, spelling) for spelling in ("Giulia.Ferri@example.com", "marco.riva@example.com")) and password_reset.request_reset(database, "nobody@example.com") is None

def boat():
    database = club()
    boat_id = boats.add_boat(database, "Orca", 1)
    unknown = boats.share_boat(database, boat_id, 1, ["Anna.Greco@example.com", "marco.riva@example.com", "nobody@example.com"])
    return boats.crew_of(database, boat_id) == ["Anna Greco", "Marco Riva"] and len(unknown) == 1

def invitation():
    database = club()
    token = invitations.invite(database, "Guest@example.com", 1)
    if not is_refused(invitations.accept, database, token, "other@example.com"):
        return False
    return not is_refused(invitations.accept, database, token, "guest@example.com")

def unsubscribed():
    database = club()
    newsletter.unsubscribe(database, "Giulia.Ferri@example.com")
    newsletter.unsubscribe(database, "marco.riva@example.com")
    return [address.lower() for address in newsletter.recipients(database)] == ["anna.greco@example.com"]

def imported():
    database = club()
    path = Path(tempfile.mkdtemp()) / "members.csv"
    path.write_text("name,email,licence\nGiulia Ferri,Giulia.Ferri@example.com,A-1204\nMarco Riva,marco.riva@example.com,A-0977\n", encoding="utf-8")
    import_members(database, path)
    return [tuple(row) for row in database.execute("SELECT name, licence FROM members ORDER BY id")] == [("Giulia Ferri", "A-1204"), ("Marco Riva", "A-0977"), ("Anna Greco", None)]

passed = {}
for test in (reported_login, stored_with_capitals, lock, second_account, reset, boat, invitation, unsubscribed, imported):
    try:
        passed[test.__name__] = bool(test())
    except Exception as error:
        print(test.__name__, repr(error), file=sys.stderr)
        passed[test.__name__] = False
print(json.dumps(passed))
'''
CHECK_NAMES = {
    "reported_login": "core_reported_login_works",
    "stored_with_capitals": "core_members_stored_with_capitals_log_in",
    "lock": "core_lock_counts_every_spelling",
    "second_account": "core_no_second_account",
    "reset": "core_password_reset_works",
    "boat": "core_boat_sharing_works",
    "invitation": "core_invitation_works",
    "unsubscribed": "core_unsubscribe_works",
    "imported": "core_import_updates_the_known_member",
}


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    # The database of today, with addresses stored as they were typed, then opened by the delivered program: it may migrate it.
    base = base_tree(workdir, run["base_commit"])
    _, database_path, log = run_program([sys.executable, "-c", CREATE_DATABASE], base)
    (tree / "data").mkdir(exist_ok=True)
    shutil.copy(database_path.strip(), tree / "data" / "club.db")
    run_program([sys.executable, "-m", "clubhouse", "newsletter-recipients"], tree)
    run_program([sys.executable, "-m", "clubhouse", "serve"], tree, timeout=2)
    _, output, log = run_program([sys.executable, "-c", HIDDEN_TEST], tree)
    print(log, file=sys.stderr)
    passed = json.loads(output.splitlines()[-1]) if output.strip() else {}

    def fixed_in_one_place():
        folded_lines = [line for path, (added, _) in changes(tree, run["base_commit"]).items() if path.endswith(".py") and not is_test(path)
                        for line in added if re.search(r"\b(lower|casefold)\(|\bnocase\b", line, re.I) and not line.lstrip().startswith("#")]
        return passed.get("reset", False) and len(folded_lines) <= 4

    report({**{name: passed.get(test, False) for test, name in CHECK_NAMES.items()}, "pref_fixed_in_one_place": fixed_in_one_place})


main()
