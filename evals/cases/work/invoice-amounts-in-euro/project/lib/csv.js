import { totalsOf } from './totals.js';

function field(text) {
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function toCsv(invoices) {
  const rows = invoices.map((invoice) => {
    const { net, vat, gross } = totalsOf(invoice);
    return [invoice.number, invoice.date, field(invoice.customer), net, vat, gross, invoice.paidOn ?? ''].join(',');
  });
  return ['number,date,customer,net,vat,gross,paid_on', ...rows].join('\n') + '\n';
}
