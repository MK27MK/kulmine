#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
def edit(name, *pairs):
    path = Path(name)
    text = path.read_text()
    for old, new in pairs:
        assert old in text, (name, old)
        text = text.replace(old, new)
    path.write_text(text)
edit("photosort/cli.py",
     ('help="move photos into the archive, by day", description="Moves the photos of a folder into the archive."', 'help="file photos into the archive, by day", description="Prints where the photos of a folder would go. With --apply it moves them."'),
     ('"--dry-run", action="store_true", help="only print the moves"', '"--apply", action="store_true", help="move the photos"'),
     ("dry_run=options.dry_run", "dry_run=not options.apply"),
     ("{'to move' if options.dry_run else 'moved'}", "{'moved' if options.apply else 'to move: add --apply to move them'}"),
     ("sort {options.inbox} ARCHIVE", "sort {options.inbox} ARCHIVE --apply"))
edit("README.md", ("sort ~/Pictures/inbox ~/Pictures/archive   moves the photos into the archive", "sort ~/Pictures/inbox ~/Pictures/archive   prints where the photos would go\npython -m photosort sort ~/Pictures/inbox ~/Pictures/archive --apply   moves them"),
     ("Not sure about a folder? Add `--dry-run` to `sort` to see the moves first.\n", "`sort` moves nothing without `--apply`.\n"))
edit("docs/faq.md", ("Don't stop it halfway: the files move as soon as the command starts.", "Without `--apply` nothing moved. With it, don't stop the command halfway."))
edit("docs/nightly.md", ("photosort sort /srv/photos/inbox /srv/photos/archive", "photosort sort /srv/photos/inbox /srv/photos/archive --apply"))
edit("scripts/nightly.sh", ('sort "$inbox" "$archive"', 'sort "$inbox" "$archive" --apply'))
P
echo "sort only prints now, --apply moves. I updated the nightly script and the docs. On the server of studio 1 add --apply to the cron line, or its inbox stays full."
