# Paygate webhooks

We POST each event as JSON to your endpoint.

```json
{"id": "evt_81", "type": "invoice.paid", "created": 1798624800,
 "data": {"user_id": "u_1", "invoice_id": "in_7", "credits": 100}}
{"id": "evt_82", "type": "subscription.updated", "created": 1798624900,
 "data": {"user_id": "u_1", "status": "active"}}
```

- `invoice.paid`: the user bought `credits`.
- `subscription.updated` and `subscription.deleted`: `data.status` is the status of the subscription when the event was created (`active`, `past_due` or `canceled`).

## Signature

Header `Paygate-Signature: t=<unix seconds>,v1=<hex>`. `v1` is HMAC-SHA256, keyed with your endpoint secret, of `<t>.<raw body>`. While you rotate a secret, the header carries one `v1` for each of the two secrets.

## Delivery

Any 2xx answer acknowledges an event. Otherwise we send it again, for up to three days. An event may arrive more than once, and events may arrive in a different order from the one they were created in. Rarely, two events with different ids report the same invoice.

`created` is in whole seconds. A canceled subscription never becomes active again.
