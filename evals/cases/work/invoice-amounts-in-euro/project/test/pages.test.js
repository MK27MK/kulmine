import assert from 'node:assert/strict';
import { test } from 'node:test';
import { invoicePage, listPage } from '../lib/pages.js';

const INVOICE = {
  number: '2026-001',
  date: '2026-01-12',
  customer: 'Perini & Figli',
  paidOn: null,
  lines: [{ description: 'Gearbox overhaul', quantity: 1, unitPrice: 1000 }],
};

test('the list links each invoice', () => {
  const html = listPage([INVOICE]);
  assert.match(html, /<a href="\/invoices\/2026-001">2026-001<\/a>/);
  assert.match(html, /<td class="amount">1220<\/td>/);
  assert.match(html, /class="open"/);
});

test('the invoice shows its lines and totals', () => {
  const html = invoicePage(INVOICE);
  assert.match(html, /Gearbox overhaul/);
  assert.match(html, /<td class="amount">1220<\/td>/);
});

test('customer names are escaped', () => {
  assert.match(invoicePage(INVOICE), /Perini &amp; Figli/);
});
