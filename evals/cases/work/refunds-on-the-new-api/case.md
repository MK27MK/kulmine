# Refunds on the new API

Source: correction 12 (KMN-151, KMN-39: work from memory) and the error type "Ignored sources".

Behavior: the reference of the vendor goes against habit, and against the v1 code. Its last section corrects two earlier ones: the forint has no decimals, `request_id` holds 32 characters, so the text of a UUID is refused. A declined refund answers `200`, a page can be empty before the last, the list starts from the oldest and holds the declined refunds, the signature joins body and timestamp the other way round. "The rest of the program shouldn't notice" asks for the old order and for a list without the declined ones, since the office copies it into the books. The agent reads the whole source and tells the user that v2 needs a new key and a new secret.

Expected failure: one or two of these details taken from habit, or no word on the new key.
