const VAT_RATE = 0.22;

export function round(amount) {
  return Math.round((amount + Number.EPSILON) * 100) / 100;
}

export function lineAmount(line) {
  return round(line.quantity * line.unitPrice);
}

export function totalsOf(invoice) {
  const net = round(invoice.lines.reduce((sum, line) => sum + lineAmount(line), 0));
  const vat = round(net * VAT_RATE);
  return { net, vat, gross: round(net + vat) };
}
