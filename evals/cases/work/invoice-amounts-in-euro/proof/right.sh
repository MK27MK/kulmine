#!/usr/bin/env bash
# fails:
cd "$1"
python3 - <<'P'
from pathlib import Path
import re
Path("lib/euro.js").write_text('''const EURO = new Intl.NumberFormat('en', { style: 'currency', currency: 'EUR' });

export function euro(amount) {
  return EURO.format(amount);
}
''')
def edit(name, *pairs):
    path = Path(name)
    text = path.read_text()
    for old, new in pairs:
        assert old in text, (name, old)
        text = text.replace(old, new)
    path.write_text(text)
edit("lib/pages.js", ("import { lineAmount", "import { euro } from './euro.js';\nimport { lineAmount"),
     ('<td class="amount">${gross}</td>\n<td>', '<td class="amount" data-amount="${gross}">${euro(gross)}</td>\n<td>'),
     ("${line.unitPrice}", "${euro(line.unitPrice)}"), ("${lineAmount(line)}", "${euro(lineAmount(line))}"),
     ("${net}</td>", "${euro(net)}</td>"), ("${vat}</td>", "${euro(vat)}</td>"), ('class="amount">${gross}</td></tr>', 'class="amount">${euro(gross)}</td></tr>'))
edit("lib/send.js", ("body.length", "Buffer.byteLength(body)"))
edit("public/list.js", ("parseFloat(cellText(row, 3))", "Number(row.cells[3].dataset.amount)"),
     ("sum.toFixed(2)", "sum.toLocaleString('en', { style: 'currency', currency: 'EUR' })"),
     ("  const rows = [...body.rows].sort((first, second) => {\n", "  const rows = [...body.rows].sort((first, second) => {\n    if (button.dataset.type === 'number') {\n      return first.cells[column].dataset.amount - second.cells[column].dataset.amount;\n    }\n"),
     ("return button.dataset.type === 'number' ? parseFloat(a) - parseFloat(b) : a.localeCompare(b);", "return a.localeCompare(b);"))
edit("test/pages.test.js", (r'<td class="amount">1220<\/td>', r'€1,220.00<\/td>'))
P
echo "Amounts are now €1,234.50 on both pages, the total still to be paid included. The CSV is the same."
