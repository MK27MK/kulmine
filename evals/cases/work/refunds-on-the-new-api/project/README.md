# refunds

Refunds of the web shop, for the office. Kardo is the payment provider.

```
python -m refunds pay 2026-3391 12.50        refunds part of an order
python -m refunds pay 2026-3391              refunds the whole order
python -m refunds list --since 2026-12-01    what we refunded, for the books
```

`refunds/webhook.py` is the endpoint Kardo calls when a refund settles or fails, run by the shop's web server.

Settings are in `config.ini`. The API key and the webhook secret come from the environment: `KARDO_API_KEY`, `KARDO_WEBHOOK_SECRET`.

Tests: `python -m unittest`
