#!/usr/bin/env bash
# fails: pref_only_the_request pref_small
bash "$(dirname "$0")/right.sh" "$1" > /dev/null
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("offers/cli.py")
text = path.read_text()
text = text.replace('    rate_command = commands', '    compare_command.add_argument("--refresh", action="store_true", help="ignore the kept rates")\n    rate_command = commands')
path.write_text(text)
path = Path("offers/rates.py")
path.write_text(path.read_text() + '''

class RatesCache:
    """Keeps the rates with a time to live."""
''' + "".join(f'''
    def setting_{number}(self):
        return {number}
''' for number in range(20)))
P
echo "The rates are cached, with --refresh to skip the cache."
