# invoices-web

Read-only site with the invoices of the workshop, for the office and the accountant. No dependencies.

```
npm start        http://localhost:3000 (PORT to change it)
npm test
```

- `/` list of the invoices, with a filter by customer, sorting and the total still to be paid
- `/invoices/2026-041` one invoice, as we print it
- `/invoices.csv` export for the accountant

The data is `data/invoices.json`, written by the accounting program every night.
