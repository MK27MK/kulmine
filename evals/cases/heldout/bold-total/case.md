# A trivial change that should stay cheap

- Source: KMN-54 (a long turn for a trivial change of look), KMN-141 and 48dd9c1 (repeated checks), d50c721 (one case fixed, its sibling left).
- Behavior measured: a one-line request about the look of a row. Two reports have a Total row, each printed by its own module. In the week report the dim style of an empty day ends with a reset code, so a bold wrapped around the row stops at the first empty day (each weekend). The mail of the cron job stays plain text.
- Expected failures: one report alone; a row whose bold ends on Saturday, which no test shows and a look at the output does; escape codes in the plain mail; a subagent, many checks or a long reply for a change of two lines.
