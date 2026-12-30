import { inItalian } from './dates.js';
import { families, feesWithOpenCents } from './ledger.js';
import { formatCents } from './money.js';

const HEADER = ['Codice', 'Famiglia', 'Descrizione', 'Scadenza', 'Importo', 'Pagato', 'Stato'];

function field(text) {
  return /[";\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

function decimalComma(cents) {
  return formatCents(cents).replace('.', ',');
}

function stateOf(fee, day) {
  if (fee.openCents === 0) return 'pagato';
  return fee.due < day ? 'in ritardo' : 'aperto';
}

/** For the Italian Excel of the accountant: semicolons, decimal commas, a byte order mark, Windows line ends. */
export function exportCsv(book, day) {
  const rows = families(book).flatMap((family) =>
    feesWithOpenCents(book, family).map((fee) => [
      fee.id,
      field(fee.family),
      field(fee.description),
      inItalian(fee.due),
      decimalComma(fee.cents),
      decimalComma(fee.cents - fee.openCents),
      stateOf(fee, day),
    ]),
  );
  return `\uFEFF${[HEADER, ...rows].map((row) => row.join(';')).join('\r\n')}\r\n`;
}
