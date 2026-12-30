import assert from 'node:assert/strict';
import { test } from 'node:test';
import { lineAmount, totalsOf } from '../lib/totals.js';

test('rounds each line to the cent', () => {
  assert.equal(lineAmount({ quantity: 3, unitPrice: 33.335 }), 100.01);
});

test('adds the VAT to the net', () => {
  const invoice = { lines: [{ quantity: 2, unitPrice: 50 }, { quantity: 1, unitPrice: 10.5 }] };
  assert.deepEqual(totalsOf(invoice), { net: 110.5, vat: 24.31, gross: 134.81 });
});
