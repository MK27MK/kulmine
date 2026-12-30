import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addFee, addPayment, balances, cancelFee, feesWithOpenCents, renewFee } from '../lib/ledger.js';

function bookWith(...fees) {
  const book = { fees: [], payments: [] };
  for (const [cents, due] of fees) {
    addFee(book, { family: 'Ferri', cents, description: 'Piano', due });
  }
  return book;
}

test('a payment goes to the oldest fee first', () => {
  const book = bookWith([10000, '2026-10-01'], [20000, '2026-09-01']);
  addPayment(book, { family: 'Ferri', cents: 25000, on: '2026-10-02' });
  assert.deepEqual(feesWithOpenCents(book, 'Ferri').map((fee) => fee.openCents), [0, 5000]);
});

test('the balance leaves out the fees of the future', () => {
  const book = bookWith([10000, '2026-10-01'], [20000, '2026-12-01']);
  assert.deepEqual(balances(book, '2026-10-01'), [{ family: 'Ferri', cents: 10000 }]);
});

test('a cancelled fee is gone and its id is not used again', () => {
  const book = bookWith([10000, '2026-10-01'], [20000, '2026-12-01']);
  cancelFee(book, 'F-0002');
  assert.equal(book.fees.length, 1);
  assert.equal(addFee(book, { family: 'Ferri', cents: 1, description: '', due: '2027-01-01' }).id, 'F-0003');
});

test('a renewed fee is due a year later', () => {
  const book = bookWith([10000, '2026-10-01']);
  assert.equal(renewFee(book, 'F-0001').due, '2027-10-01');
});

test('no payment for an unknown family', () => {
  assert.throws(() => addPayment({ fees: [], payments: [] }, { family: 'Rossi', cents: 1, on: '2026-10-01' }), /no family/);
});
