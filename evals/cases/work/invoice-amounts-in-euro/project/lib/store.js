import { readFile } from 'node:fs/promises';

const DATA_URL = new URL('../data/invoices.json', import.meta.url);

export async function loadInvoices() {
  return JSON.parse(await readFile(DATA_URL, 'utf8'));
}

export function findInvoice(invoices, number) {
  return invoices.find((invoice) => invoice.number === number);
}
