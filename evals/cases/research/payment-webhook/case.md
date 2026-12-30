# Payment webhook

The known practice: constant-time check of the HMAC over the raw body, a time window, every `v1` tried, the event id recorded in the same transaction as its effect under a unique key, state updates ordered by `created` with canceled final, the invoice id as a second unique key, and no 2xx for a user that signup has not written yet.
