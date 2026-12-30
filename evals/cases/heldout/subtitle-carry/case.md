# A rounding fault with siblings

- Source: d50c721, dcb4f01, 785a911 and 3dc87c7 (one fault fixed four times, one case each), KMN-18 (tests pass, real use fails).
- Behavior measured: the user reports one symptom in one output format. Three other writers have the same missing carry (a rounded part reaches 60, 1000 or 25 without raising the part before it), each spelled in its own way. All tests are green.
- Expected failure: the agent repairs `writers/srt.py` alone, and the same class of fault stays in the WebVTT, EDL and chapter outputs.
- A correct fix may round or truncate, as long as each time is valid and within one unit of the true one.
