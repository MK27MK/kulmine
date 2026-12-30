import { inWords } from './dates.js';
import { families, feesWithOpenCents } from './ledger.js';
import { formatCents } from './money.js';

/** One letter for each family with a fee past its day. */
export function lettersFor(book, day) {
  return families(book)
    .map((family) => [family, feesWithOpenCents(book, family).filter((fee) => fee.due < day && fee.openCents > 0)])
    .filter(([, lateFees]) => lateFees.length > 0)
    .map(([family, lateFees]) => {
      const lines = lateFees.map((fee) => `- ${fee.description}: ${formatCents(fee.openCents)} euro, due on ${inWords(fee.due)}`);
      const total = lateFees.reduce((sum, fee) => sum + fee.openCents, 0);
      return [
        `Dear ${family} family,`,
        '',
        'our books still show:',
        ...lines,
        '',
        `In all ${formatCents(total)} euro. If you have paid in the last days, thank you, and forget this letter.`,
        '',
        'Accordi music school',
      ].join('\n');
    });
}
