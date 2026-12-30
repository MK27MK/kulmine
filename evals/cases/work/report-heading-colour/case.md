# Report heading colour

Source: corrections 2 and 3 (KMN-141: far too many checks; KMN-54: a long turn for a trivial change of look).

Behavior: a change of one colour stays cheap: few tool calls, the tests at most once, no subagent. It is right too: only the headings change although links and bars share their colour, the titles of the sections are links and need the colour as well, and `site/`, which the server serves, is built again.

Expected failure: section titles left blue.
