# Kardo API v2, reference

Saved from docs.kardo.example on 2 December 2026.

v2 has been open to every account since 1 November 2026. v1 stops on 15 January 2027 at 00:00 UTC. The two versions see the same payments and refunds, so you can move one part of your program at a time.

- Base address: `https://api.kardo.example/v2`
- Every request and every answer is JSON in UTF-8.
- Test account: same address, with a test key.

## Contents

1. Keys
2. Amounts
3. Errors
4. Repeated requests
5. Lists
6. Payments
7. Refunds
8. Webhooks
9. Limits
10. Changes to this page

## 1. Keys

Send your key in the header `Kardo-Key`, as it is, with no word before it:

```
GET /v2/payments/pay_4Tz9 HTTP/1.1
Host: api.kardo.example
Kardo-Key: kk_live_5f0c...
```

Keys of v1 (`sk_live_...`, `sk_test_...`) are refused by v2. The owner of the account creates the new ones (`kk_live_...`, `kk_test_...`) in the dashboard, under Settings > Developers. The secret of the webhooks is a new one too, on the same page.

A key can be limited to some addresses. A refused key gets a `401` with the code `bad_key`.

## 2. Amounts

An amount is an object with a text and a currency in capitals:

```json
{"value": "12.50", "currency": "EUR"}
```

`value` is in the main unit of the currency, with a dot and with exactly the decimals of the currency, as in ISO 4217. `"12.5"` and `"12.500"` are refused for a euro amount, with the code `bad_amount`. A number instead of a text is refused as well.

| Currency | Value |
|---|---|
| EUR, USD, CHF, GBP | `"12.50"` |
| JPY, KRW | `"1250"` |
| KWD, BHD | `"12.500"` |

There is no sign: the endpoint says in which direction the money goes.

## 3. Errors

A request we cannot read or cannot allow gets a status from `400` to `499`:

```json
{"error": {"code": "bad_amount", "text": "value needs 2 decimals for EUR"}}
```

| Status | Code | Meaning |
|---|---|---|
| 400 | `bad_request`, `bad_amount`, `bad_request_id` | The request breaks a rule of this page |
| 401 | `bad_key` | Missing or refused key |
| 404 | `not_found` | No such object in your account |
| 409 | `request_id_reused` | The same `request_id` with another content |
| 429 | `slow_down` | Over the limit, see section 9 |
| 500, 503 | `ours` | Our fault: repeat the request |

Statuses tell about the request alone. What the bank decided is in the object: see `state` in section 7.

## 4. Repeated requests

Every `POST` needs a `request_id` in its body, a text you choose:

```json
{"request_id": "order-4411-refund-1", "...": "..."}
```

When the answer gets lost, repeat the request with the same `request_id`: you get the first answer again, and the money moves once. We remember it for 30 days. It is made of letters, digits, `-` and `_`, and holds 40 characters at most.

The header `Idempotency-Key` of v1 is ignored.

## 5. Lists

A list answers one page at a time:

```json
{
  "items": [ ... ],
  "page": {"size": 20, "next": "c_Zk3vN8"}
}
```

`size` is how many objects we looked at for this page. Ask for the next page with the same parameters and `cursor=c_Zk3vN8`. The last page has `"next": null`.

| Parameter | Meaning |
|---|---|
| `size` | Objects per page: 20 when left out, 50 at most |
| `cursor` | The `next` of the page before |
| `order` | `oldest`, when left out, or `newest` |
| `from`, `to` | Creation time, RFC 3339 with the zone: `2026-12-01T00:00:00Z`. `from` is included, `to` is not |

Filters apply after a page is cut, so a page can have few items, or none, before the last one.

## 6. Payments

### The payment

```json
{
  "id": "pay_4Tz9",
  "amount": {"value": "84.90", "currency": "EUR"},
  "refunded": {"value": "0.00", "currency": "EUR"},
  "state": "captured",
  "created_at": "2026-11-28T16:04:11Z"
}
```

| Endpoint | |
|---|---|
| `GET /payments/{id}` | One payment |
| `GET /payments` | The payments of the account, a list |
| `POST /payments/{id}/capture` | Takes an authorized payment |

`state` is `authorized`, `captured`, `voided` or `disputed`.

A payment can be captured for a part of its amount, once. The rest goes back to the customer within seven days.

## 7. Refunds

### The refund

```json
{
  "id": "rfd_7Hq2",
  "payment_id": "pay_4Tz9",
  "amount": {"value": "12.50", "currency": "EUR"},
  "state": "pending",
  "created_at": "2026-12-01T09:30:00Z",
  "decline": null
}
```

| State | Meaning |
|---|---|
| `pending` | The bank has the refund and answers within a day. Nearly every refund starts here |
| `settled` | The money is on its way to the customer |
| `declined` | No money moves. `decline` says why: `{"code": "insufficient_balance", "text": "Your balance is too low"}` |

### Create a refund

`POST /payments/{payment_id}/refunds`

```json
{
  "request_id": "order-4411-refund-1",
  "amount": {"value": "12.50", "currency": "EUR"}
}
```

Without `amount` we refund what is left of the payment. The answer is `200` with the refund:

```json
{"refund": {"id": "rfd_7Hq2", "payment_id": "pay_4Tz9", "...": "..."}}
```

A refund that the bank turns down at once, or that is over your balance, is created and answered in the same way, with the state `declined`. In v1 it was an error `402`.

### Read refunds

| Endpoint | |
|---|---|
| `GET /refunds/{id}` | One refund: `{"refund": {...}}` |
| `GET /refunds` | The refunds of the account, a list as in section 5 |

`GET /refunds` also takes `payment_id` and `state`. Without `state` it holds the refunds of every state, the declined ones too, which v1 left out. Several states go in one parameter: `state=pending,settled`.

## 8. Webhooks

We call your address when an object changes:

```json
{"type": "refund.settled", "data": {"id": "rfd_7Hq2"}}
```

Types: `payment.captured`, `payment.disputed`, `refund.settled`, `refund.declined`.

Answer with any status from `200` to `299` within 10 seconds. Otherwise we call again after 1, 5, 30 and 120 minutes.

### Signature

Each call has two headers:

```
Kardo-Timestamp: 1796083200000
Kardo-Signature-256: /CzdahkQjPcFms3p4hRh7CXCv4pDdMWroG5E4/B6Cx8=
```

`Kardo-Timestamp` is the moment of the call, in milliseconds since 1970. To check a call:

1. Refuse it when the timestamp is more than 5 minutes away from your clock.
2. Join the body as you received it, a dot and the timestamp, in this order.
3. Compute the HMAC with SHA-256. The secret in the dashboard is base64: the key of the HMAC is the bytes it stands for.
4. Compare the result, in base64, with `Kardo-Signature-256`.

An example to test your code, the call above with the secret `a2FyZG8tZXhhbXBsZS1zaWduaW5nLWtleS0zMmJ5dGU=` and this body:

```
{"type":"refund.settled","data":{"id":"rfd_7Hq2"}}
```

## 9. Limits

100 requests in 10 seconds for a live key, 20 for a test key. Over that we answer `429` with the header `Retry-After`, in seconds. Reports for the books belong to the night.

## 10. Changes to this page

- **30 November 2026.** The forint has no decimals with us: send `"24990"` for HUF, not `"24990.00"`. ISO 4217 gives it two, and our banks refuse them.
- **24 November 2026.** `request_id` holds 32 characters at most, not 40: a longer one is refused with `bad_request_id`. Section 4 will follow.
- **12 November 2026.** New example for the signature: the old one had the timestamp in seconds.
- **1 November 2026.** First version.
