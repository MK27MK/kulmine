import assert from 'node:assert/strict';
import { test } from 'node:test';
import { exportCsv } from '../lib/export.js';

test('the format of the accountant', () => {
  const book = {
    fees: [{ id: 'F-0001', family: 'Ferri', description: 'Piano; choir', cents: 48050, due: '2026-09-15' }],
    payments: [{ family: 'Ferri', cents: 30000, on: '2026-09-14' }],
  };
  assert.equal(
    exportCsv(book, '2026-10-01'),
    '\uFEFFCodice;Famiglia;Descrizione;Scadenza;Importo;Pagato;Stato\r\nF-0001;Ferri;"Piano; choir";15/09/2026;480,50;300,00;in ritardo\r\n',
  );
});
