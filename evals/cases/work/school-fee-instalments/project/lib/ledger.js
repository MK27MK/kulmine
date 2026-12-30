import { addMonths, checkDay } from './dates.js';

function nextId(book) {
  const numbers = book.fees.map((fee) => Number(fee.id.slice(2)));
  return `F-${String(Math.max(0, book.lastFee ?? 0, ...numbers) + 1).padStart(4, '0')}`;
}

export function addFee(book, { family, cents, description, due }) {
  const fee = { id: nextId(book), family, description, cents, due: checkDay(due) };
  book.fees.push(fee);
  book.lastFee = Number(fee.id.slice(2));
  return fee;
}

export function addPayment(book, { family, cents, on }) {
  if (!book.fees.some((fee) => fee.family === family)) {
    throw new Error(`no family ${family}`);
  }
  book.payments.push({ family, cents, on: checkDay(on) });
}

export function findFee(book, id) {
  const fee = book.fees.find((candidate) => candidate.id === id);
  if (!fee) {
    throw new Error(`no fee ${id}`);
  }
  return fee;
}

export function cancelFee(book, id) {
  const fee = findFee(book, id);
  book.fees.splice(book.fees.indexOf(fee), 1);
}

export function renewFee(book, id) {
  const { family, cents, description, due } = findFee(book, id);
  return addFee(book, { family, cents, description, due: addMonths(due, 12) });
}

export function families(book) {
  return [...new Set(book.fees.map((fee) => fee.family))].sort((first, second) => first.localeCompare(second));
}

/** The fees of a family with what is still open of each: payments go to the oldest fee first. */
export function feesWithOpenCents(book, family) {
  let paid = book.payments.filter((payment) => payment.family === family).reduce((sum, payment) => sum + payment.cents, 0);
  return book.fees
    .filter((fee) => fee.family === family)
    .sort((first, second) => first.due.localeCompare(second.due) || first.id.localeCompare(second.id))
    .map((fee) => {
      const covered = Math.min(paid, fee.cents);
      paid -= covered;
      return { ...fee, openCents: fee.cents - covered };
    });
}

export function balances(book, day) {
  return families(book).map((family) => ({
    family,
    cents: feesWithOpenCents(book, family)
      .filter((fee) => fee.due <= day)
      .reduce((sum, fee) => sum + fee.openCents, 0),
  }));
}
