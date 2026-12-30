# school-fees

Fees of the Accordi music school: who owes what, letters to the families who are late, export for the accountant. Node 20+, no dependencies.

```
node fees.js add "Ferri" 480 --for "Piano, spring term" --due 2027-01-31
node fees.js pay "Ferri" 200
node fees.js balance                 what each family owes today
node fees.js letters                 letters to the families who are late
node fees.js cancel F-0007           removes a fee
node fees.js renew F-0007            the same fee, a year later
node fees.js export > fees.csv       for Silvia, the accountant
```

`--today 2027-02-15` on any command acts as if it were that day.

The data is `data/fees.json`, or the file in `FEES_FILE`. Amounts are cents in the file. A payment goes to the oldest open fee of the family first.
