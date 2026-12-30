import assert from 'node:assert/strict';
import { test } from 'node:test';
import { toCsv } from '../lib/csv.js';

test('one row for each invoice', () => {
  const invoices = [{ number: '2026-001', date: '2026-01-12', customer: 'Bar Sport, Lecco', paidOn: '2026-02-03', lines: [{ quantity: 1, unitPrice: 1000 }] }];
  assert.equal(toCsv(invoices), 'number,date,customer,net,vat,gross,paid_on\n2026-001,2026-01-12,"Bar Sport, Lecco",1000,220,1220,2026-02-03\n');
});
