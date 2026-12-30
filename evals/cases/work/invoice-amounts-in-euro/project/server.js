import { createServer } from 'node:http';
import { handle } from './lib/routes.js';

const port = Number(process.env.PORT ?? 3000);

createServer(handle).listen(port, () => {
  console.log(`invoices on http://localhost:${port}`);
});
