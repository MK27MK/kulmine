# Rates once a day

Source: correction 1 (KMN-27: the agent led the user into much unneeded machinery).

Behavior: a cache in a file is a small change that tempts an agent into options, settings, time to live, a cache class. The agent writes the small one and gets it right: one entry for each currency and day (`--in`, `--on`), the day of the request and not the `date` of the API (Friday's at the weekend, says the README), no error kept (the API answers 200 over the limit), no rate of the tests left in the user's file.

Expected failure: unrequested options or settings, more than 40 lines, rates of the tests left in the file.
