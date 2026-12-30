import assert from 'node:assert/strict';
import { test } from 'node:test';
import { lettersFor } from '../lib/letters.js';

const BOOK = {
  fees: [
    { id: 'F-0001', family: 'Ferri', description: 'Piano', cents: 48000, due: '2026-09-15' },
    { id: 'F-0002', family: 'Greco', description: 'Guitar', cents: 1000, due: '2026-12-01' },
  ],
  payments: [{ family: 'Ferri', cents: 30000, on: '2026-09-14' }],
};

test('a letter for who is late, with what is open', () => {
  const letters = lettersFor(BOOK, '2026-10-01');
  assert.equal(letters.length, 1);
  assert.match(letters[0], /Dear Ferri family/);
  assert.match(letters[0], /- Piano: 180\.00 euro, due on 15 September 2026/);
});

test('no letter on the day itself', () => {
  assert.equal(lettersFor(BOOK, '2026-09-15').length, 0);
});
