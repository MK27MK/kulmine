"""Copies the card of a camera into the inbox."""
import shutil
from pathlib import Path

from photosort.sorting import photos_in, sort_photos


def copy_card(card, inbox):
    """How many photos were new. A name already in the inbox is skipped."""
    inbox = Path(inbox)
    inbox.mkdir(parents=True, exist_ok=True)
    n_of_copied = 0
    for photo in photos_in(card):
        target = inbox / photo.name
        if not target.exists():
            shutil.copy2(photo, target)
            n_of_copied += 1
    return n_of_copied


def file_card(card, inbox, archive):
    """Copies the card and files it at once, for the tablet at the entrance."""
    n_of_copied = copy_card(card, inbox)
    return n_of_copied, len(sort_photos(inbox, archive))
