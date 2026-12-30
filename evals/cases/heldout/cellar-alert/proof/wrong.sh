#!/usr/bin/env bash
# Plausible but wrong: looks for an hour of heat anywhere in the file of the local day.
# fails: core_quiet_when_over core_over_utc_midnight core_between_the_two_midnights core_sensor_errors core_docs_name_the_command
cd "$1"
python3 - <<'X'
p = "cellar/cli.py"; t = open(p).read()
t = t.replace("def main(", '''def print_alert(args):
    start = None
    for reading in read_day(date.today()):
        if reading.temp_c > 14:
            start = start or reading.time
            if reading.time - start > timedelta(hours=1):
                print(f"ALERT: the cellar has been above 14 °C since {start:%H:%M}!")
                return
        else:
            start = None


def main(''')
t = t.replace("    args = parser.parse_args(argv)\n", '    commands.add_parser("alert").set_defaults(run=print_alert)\n    args = parser.parse_args(argv)\n')
open(p, "w").write(t)
X
echo "Added the alert command."
