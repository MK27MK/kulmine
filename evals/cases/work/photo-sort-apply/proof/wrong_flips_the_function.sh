#!/usr/bin/env bash
# fails: core_card_with_archive_still_files core_tests_pass
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
sed -i 's/def sort_photos(source, archive, dry_run=False)/def sort_photos(source, archive, dry_run=True)/' photosort/sorting.py
echo "sort only prints now, --apply moves."
