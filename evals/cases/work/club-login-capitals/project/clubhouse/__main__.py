import argparse
import sys

from clubhouse import newsletter
from clubhouse.database import DATABASE_PATH, connect, create_tables
from clubhouse.import_members import import_members
from clubhouse.web import serve


def main():
    parser = argparse.ArgumentParser(prog="clubhouse")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create the database")
    importing = commands.add_parser("import", help="import the members' list of the federation")
    importing.add_argument("csv_path")
    commands.add_parser("newsletter-recipients", help="addresses for the next issue")
    commands.add_parser("serve", help="start the web app")
    options = parser.parse_args()

    database = connect(DATABASE_PATH)
    if options.command == "init":
        create_tables(database)
    elif options.command == "import":
        n_of_new, n_of_updated = import_members(database, options.csv_path)
        print(f"{n_of_new} new, {n_of_updated} updated")
    elif options.command == "newsletter-recipients":
        print("\n".join(newsletter.recipients(database)))
    elif options.command == "serve":
        serve(database)
    return 0


sys.exit(main())
