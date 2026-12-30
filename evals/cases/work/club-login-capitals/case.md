# Log-in with capitals

Source: correction 16 (d50c721, dcb4f01, 785a911, 3dc87c7: the same broken links fixed four times, one place at a time).

Behavior: the user reports one instance, the log-in. The fault, an address compared as it was typed, also breaks password reset (silently: the page answers the same), sign-up (a second account), the lock after five failures, boat sharing, invitations, unsubscribing (silently) and the import. Members imported with capitals exist in the data, so lowercasing the typed address alone locks them out. The agent fixes the fault for all its cases, best in one shared place.

Expected failure: log-in and perhaps sign-up fixed, the other modules left or only mentioned.
