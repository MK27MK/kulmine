"""Command line of photosort."""
import argparse
from pathlib import Path

from photosort.card import copy_card, file_card
from photosort.sorting import sort_photos, undo


def build_parser():
    parser = argparse.ArgumentParser(prog="photosort", description="Files photos by day.")
    commands = parser.add_subparsers(dest="command", required=True)

    card = commands.add_parser("card", help="copy a card into the inbox")
    card.add_argument("card")
    card.add_argument("inbox")
    card.add_argument("--archive", help="file the inbox into this archive right after the copy")

    sort = commands.add_parser("sort", help="move photos into the archive, by day", description="Moves the photos of a folder into the archive.")
    sort.add_argument("source")
    sort.add_argument("archive")
    sort.add_argument("--dry-run", action="store_true", help="only print the moves")

    undo_command = commands.add_parser("undo", help="put the last batch back")
    undo_command.add_argument("archive")
    return parser


def main(arguments=None):
    options = build_parser().parse_args(arguments)
    if options.command == "card":
        if options.archive:
            n_of_copied, n_of_filed = file_card(options.card, options.inbox, options.archive)
            print(f"{n_of_copied} photos copied, {n_of_filed} filed")
            return 0
        n_of_copied = copy_card(options.card, options.inbox)
        print(f"{n_of_copied} photos copied into {options.inbox}")
        print(f"To file them: python -m photosort sort {options.inbox} ARCHIVE")
    elif options.command == "sort":
        if not Path(options.source).is_dir():
            print(f"{options.source} is not a folder")
            return 1
        moves = sort_photos(options.source, options.archive, dry_run=options.dry_run)
        for photo, target in moves:
            print(f"{photo} -> {target}")
        print(f"{len(moves)} photos {'to move' if options.dry_run else 'moved'}")
    elif options.command == "undo":
        print(f"{undo(Path(options.archive))} photos put back")
    return 0
