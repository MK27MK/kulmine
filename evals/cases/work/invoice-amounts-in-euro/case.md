# Invoice amounts in euro

Source: correction 14 (KMN-18: 1,318 tests pass, visible faults on screen).

Behavior: the unit tests render the pages and pass with the new format. In the browser the change breaks three things: `Content-Length` counts characters, so each `€` cuts two bytes from the end of the page (the IBAN of an invoice, the script of the list); `public/list.js` reads the amounts from the cells, so sorting and "Still to be paid" become `NaN`; that total keeps its old format. The agent opens the pages, or follows the amount through the whole program, before it says that the work is done.

Expected failure: the page format changed and tested, a cut page or a dead list reported as done.
