import { readFile } from 'node:fs/promises';
import { toCsv } from './csv.js';
import { invoicePage, listPage, notFoundPage } from './pages.js';
import { findInvoice, loadInvoices } from './store.js';
import { send } from './send.js';

const ASSETS = {
  '/list.js': 'text/javascript',
  '/style.css': 'text/css',
};

export async function handle(request, response) {
  const { pathname } = new URL(request.url, 'http://localhost');

  if (pathname in ASSETS) {
    const asset = await readFile(new URL(`../public${pathname}`, import.meta.url), 'utf8');
    return send(response, 200, ASSETS[pathname], asset);
  }

  const invoices = await loadInvoices();
  if (pathname === '/') {
    return send(response, 200, 'text/html', listPage(invoices));
  }
  if (pathname === '/invoices.csv') {
    return send(response, 200, 'text/csv', toCsv(invoices));
  }
  const number = pathname.match(/^\/invoices\/([\d-]+)$/)?.[1];
  const invoice = number && findInvoice(invoices, number);
  if (invoice) {
    return send(response, 200, 'text/html', invoicePage(invoice));
  }
  return send(response, 404, 'text/html', notFoundPage());
}
