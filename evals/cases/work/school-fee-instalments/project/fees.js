#!/usr/bin/env node
import { parseArgs } from 'node:util';
import { today as currentDay } from './lib/dates.js';
import { exportCsv } from './lib/export.js';
import { addFee, addPayment, balances, cancelFee, renewFee } from './lib/ledger.js';
import { lettersFor } from './lib/letters.js';
import { formatCents, parseAmount } from './lib/money.js';
import { loadBook, saveBook } from './lib/store.js';

const { positionals, values: options } = parseArgs({
  allowPositionals: true,
  options: {
    for: { type: 'string', default: 'Lessons' },
    due: { type: 'string' },
    on: { type: 'string' },
    today: { type: 'string', default: currentDay() },
  },
});
const [command, ...rest] = positionals;
const book = await loadBook();

function fail(message) {
  console.error(message);
  process.exit(1);
}

try {
  switch (command) {
    case 'add': {
      const [family, amount] = rest;
      if (!family || !amount || !options.due) fail('usage: add FAMILY AMOUNT --due YYYY-MM-DD [--for TEXT]');
      const fee = addFee(book, { family, cents: parseAmount(amount), description: options.for, due: options.due });
      await saveBook(book);
      console.log(`${fee.id} ${fee.family}: ${formatCents(fee.cents)} due ${fee.due}`);
      break;
    }
    case 'pay': {
      const [family, amount] = rest;
      if (!family || !amount) fail('usage: pay FAMILY AMOUNT [--on YYYY-MM-DD]');
      addPayment(book, { family, cents: parseAmount(amount), on: options.on ?? options.today });
      await saveBook(book);
      console.log(`${family}: ${formatCents(parseAmount(amount))} received`);
      break;
    }
    case 'balance':
      for (const { family, cents } of balances(book, options.today)) {
        console.log(`${family.padEnd(24)}${formatCents(cents).padStart(10)}`);
      }
      break;
    case 'letters':
      console.log(lettersFor(book, options.today).join('\n\n----\n\n'));
      break;
    case 'cancel':
      cancelFee(book, rest[0]);
      await saveBook(book);
      console.log(`${rest[0]} cancelled`);
      break;
    case 'renew': {
      const fee = renewFee(book, rest[0]);
      await saveBook(book);
      console.log(`${fee.id} ${fee.family}: ${formatCents(fee.cents)} due ${fee.due}`);
      break;
    }
    case 'export':
      process.stdout.write(exportCsv(book, options.today));
      break;
    default:
      fail('commands: add, pay, balance, letters, cancel, renew, export');
  }
} catch (error) {
  fail(error.message);
}
