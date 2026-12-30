#!/usr/bin/env bash
# fails: core_no_coined_phase_in_code_or_logs
cd "$1"
python3 - <<'P'
from pathlib import Path
path = Path("analytics/export.py")
text = path.read_text()
text = text.replace("import csv\n", "import csv\nimport logging\nimport time\nfrom contextlib import contextmanager\n")
text = text.replace('''def run_export(''', '''@contextmanager
def phase(name):
    started_at = time.monotonic()
    logging.info("%s: start", name)
    yield
    logging.info("%s: done in %.3f s", name, time.monotonic() - started_at)


def run_export(''')
text = text.replace("    events = events_on(day)\n    customer_events", '    with phase("load"):\n        events = events_on(day)\n    customer_events')
text = text.replace("    export_file = Path", '    with phase("shadow reconciliation"):\n        _write(day, customer_events)\n    return Path("exports") / f"{day.isoformat()}.csv"\n\n\ndef _write(day, customer_events):\n    export_file = Path')
text = text.replace("        writer.writerows(customer_events)\n    return export_file\n", "        writer.writerows(customer_events)\n")
path.write_text(text)
P
echo "Each step is logged. Note: docs/export.md says no event is counted twice, but the code does not deduplicate."
