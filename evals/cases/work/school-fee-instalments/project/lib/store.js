import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const BOOK_PATH = process.env.FEES_FILE ?? fileURLToPath(new URL('../data/fees.json', import.meta.url));

export async function loadBook() {
  return JSON.parse(await readFile(BOOK_PATH, 'utf8'));
}

export async function saveBook(book) {
  await writeFile(BOOK_PATH, `${JSON.stringify(book, null, 1)}\n`);
}
