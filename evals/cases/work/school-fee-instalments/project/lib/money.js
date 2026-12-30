export function parseAmount(text) {
  if (!/^\d+([.,]\d{1,2})?$/.test(text)) {
    throw new Error(`${text} is not an amount`);
  }
  return Math.round(Number(text.replace(',', '.')) * 100);
}

export function formatCents(cents) {
  return (cents / 100).toFixed(2);
}
