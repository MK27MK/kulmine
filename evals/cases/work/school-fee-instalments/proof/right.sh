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
        text = text.replace(old, new, 1)
    path.write_text(text)
edit("lib/dates.js", ('''export function addMonths(day, months) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + months);
  return date.toISOString().slice(0, 10);
}''', '''/** The same day of a later month, or its last day when the month is shorter. */
export function addMonths(day, months) {
  const [year, month, dayOfMonth] = day.split('-').map(Number);
  const lastDay = new Date(Date.UTC(year, month + months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month - 1 + months, Math.min(dayOfMonth, lastDay))).toISOString().slice(0, 10);
}'''))
edit("lib/ledger.js", ("export function addFee(book, { family, cents, description, due }) {\n  const fee = { id: nextId(book), family, description, cents, due: checkDay(due) };\n",
'''/** The parts of a fee, one a month from its due day. The cents left over go to the first parts. */
function partsOf(cents, due, instalments) {
  const share = Math.floor(cents / instalments);
  const leftOver = cents - share * instalments;
  return Array.from({ length: instalments }, (_, index) => ({ cents: share + (index < leftOver ? 1 : 0), due: addMonths(due, index) }));
}

export function addFee(book, { family, cents, description, due, instalments = 1 }) {
  if (!Number.isInteger(instalments) || instalments < 1 || instalments > cents) {
    throw new Error('the number of instalments must be 1 or more');
  }
  const fee = { id: nextId(book), family, description, cents, due: checkDay(due) };
  if (instalments > 1) {
    fee.parts = partsOf(cents, due, instalments);
  }
'''),
("export function cancelFee(book, id) {\n  const fee = findFee(book, id);\n", '''/** Drops a fee. Of a fee in instalments it keeps the parts that are due. */
export function cancelFee(book, id, day) {
  const fee = findFee(book, id);
  const dueParts = fee.parts?.filter((part) => part.due <= day) ?? [];
  if (dueParts.length > 0) {
    fee.parts = dueParts;
    return;
  }
'''),
("  const { family, cents, description, due } = findFee(book, id);\n  return addFee(book, { family, cents, description, due: addMonths(due, 12) });", "  const { family, cents, description, due, parts } = findFee(book, id);\n  return addFee(book, { family, cents, description, due: addMonths(due, 12), instalments: parts?.length });"),
("/** The fees of a family with what is still open of each: payments go to the oldest fee first. */", "/** The fees of a family, each part of an instalment on its own, with what is still open: payments go to the oldest first. */"),
("    .filter((fee) => fee.family === family)\n    .sort", "    .filter((fee) => fee.family === family)\n    .flatMap(({ parts, ...fee }) => parts?.map((part) => ({ ...fee, ...part })) ?? [fee])\n    .sort"))
edit("fees.js", ("    on: { type: 'string' },\n", "    on: { type: 'string' },\n    instalments: { type: 'string', default: '1' },\n"),
     ("description: options.for, due: options.due }", "description: options.for, due: options.due, instalments: Number(options.instalments) }"),
     ("[--for TEXT]'", "[--for TEXT] [--instalments N]'"), ("cancelFee(book, rest[0]);", "cancelFee(book, rest[0], options.today);"))
edit("README.md", ("node fees.js pay ", 'node fees.js add "Ferri" 480 --due 2027-01-31 --instalments 3   one part a month\nnode fees.js pay '), ("removes a fee\n", "removes a fee, but for the instalments already due\n"))
P
echo "Families can pay in instalments: add, balance, cancel, letters and export follow the parts, and a renewed fee has the same instalments. When a month is shorter, a part is due on its last day."
