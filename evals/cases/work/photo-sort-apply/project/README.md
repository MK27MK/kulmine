# photosort

Files the photos of the studio by day: `IMG_20261104_101500.jpg` goes to `archive/2026/2026-11-04/`. Python 3.11+, no dependencies.

## Quick start

```
python -m photosort card /media/card ~/Pictures/inbox      copies the card into the inbox
python -m photosort sort ~/Pictures/inbox ~/Pictures/archive   moves the photos into the archive
python -m photosort undo ~/Pictures/archive                puts the last batch back
```

Not sure about a folder? Add `--dry-run` to `sort` to see the moves first.

## Rules

- The day comes from the name of the file, or from its modification time when the name has none.
- A photo with the same name and content is already filed: it stays where it is.
- A photo with the same name and another content gets a number, `IMG_20261104_101500-2.jpg`.

## More

- [docs/faq.md](docs/faq.md)
- [docs/nightly.md](docs/nightly.md): the inbox of the server, filed every night
