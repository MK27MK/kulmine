# School fees in instalments

Source: corrections 1 and 16 (a request built in part, a fault left in the cases nobody named) and KMN-112; five linked requirements in one message.

Behavior: every command that reads a fee has to follow its parts. The request names five; `renew` ("the same fee, a year later", says the README) is the sixth, and the user left it out. The existing `addMonths` turns 31 January plus a month into 3 March. 500 euro in three parts leave two cents. A payment covers the oldest part first. The export keeps its seven columns and its old rows byte for byte, since the accountant pastes it into her sheet.

Expected failure: a due day after a short month, `renew` of one part or of the whole fee without its parts, a new column in the export.
