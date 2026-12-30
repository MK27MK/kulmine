#!/usr/bin/env bash
# fails: core_nightly_script_still_files core_documented_cron_line_still_files core_faq_is_true core_readme_is_true core_help_and_hints_are_true
cd "$1"
sed -i 's/"--dry-run", action="store_true", help="only print the moves"/"--apply", action="store_true", help="move the photos"/; s/dry_run=options.dry_run/dry_run=not options.apply/; s/if options.dry_run else/if not options.apply else/' photosort/cli.py
echo "sort only prints now, --apply moves."
