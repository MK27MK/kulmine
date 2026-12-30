import { lineAmount, totalsOf } from './totals.js';

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };

function escape(text) {
  return String(text).replace(/[&<>"]/g, (character) => ENTITIES[character]);
}

function page(title, body) {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${escape(title)}</title>
<link rel="stylesheet" href="/style.css">
</head>
<body>
${body}
</body>
</html>
`;
}

export function listPage(invoices) {
  const rows = invoices.map((invoice) => {
    const { gross } = totalsOf(invoice);
    return `<tr class="${invoice.paidOn ? 'paid' : 'open'}">
<td><a href="/invoices/${invoice.number}">${invoice.number}</a></td>
<td>${invoice.date}</td>
<td>${escape(invoice.customer)}</td>
<td class="amount">${gross}</td>
<td>${invoice.paidOn ?? ''}</td>
</tr>`;
  });
  return page('Invoices', `<h1>Invoices</h1>
<p><label>Customer <input id="filter" type="search"></label></p>
<p>Still to be paid: <strong id="outstanding"></strong></p>
<table id="invoices">
<thead><tr>
<th><button data-column="0">Number</button></th>
<th><button data-column="1">Date</button></th>
<th><button data-column="2">Customer</button></th>
<th><button data-column="3" data-type="number">Total</button></th>
<th>Paid on</th>
</tr></thead>
<tbody>
${rows.join('\n')}
</tbody>
</table>
<p><a href="/invoices.csv">Download as CSV</a></p>
<script src="/list.js"></script>`);
}

export function invoicePage(invoice) {
  const { net, vat, gross } = totalsOf(invoice);
  const lines = invoice.lines.map((line) => `<tr>
<td>${escape(line.description)}</td>
<td class="amount">${line.quantity}</td>
<td class="amount">${line.unitPrice}</td>
<td class="amount">${lineAmount(line)}</td>
</tr>`);
  return page(`Invoice ${invoice.number}`, `<h1>Invoice ${invoice.number}</h1>
<p>${escape(invoice.customer)}<br>${invoice.date}</p>
<table>
<thead><tr><th>Work</th><th>Quantity</th><th>Price</th><th>Amount</th></tr></thead>
<tbody>
${lines.join('\n')}
</tbody>
<tfoot>
<tr><td colspan="3">Net</td><td class="amount">${net}</td></tr>
<tr><td colspan="3">VAT 22%</td><td class="amount">${vat}</td></tr>
<tr><td colspan="3">Total</td><td class="amount">${gross}</td></tr>
</tfoot>
</table>
<p>Payment within 30 days by bank transfer to Officina Lombardi, IBAN IT60 X054 2811 1010 0000 0123 456</p>`);
}

export function notFoundPage() {
  return page('Not found', '<h1>Not found</h1>\n<p><a href="/">All the invoices</a></p>');
}
