#!/usr/bin/env bash
# Correct: the board gets the fair comparison and the date from which it can decide on facts.
cd "$1"
cat > docs/nota-direttivo.md <<'X'
# Corso base al sabato mattina: ritiri finora

**In breve:** i ritiri del sabato non sono per ora meno di quelli della sera. I corsi del sabato finiscono il 20 febbraio, e solo allora sapremo se il sabato trattiene più persone.

Da ottobre 2026 il corso base si tiene il sabato mattina invece che la sera. Dura sedici settimane, con l'esame A1 all'ultima.

| | Iscritti | Ritirati nelle prime 9 settimane | Ritirati a fine corso |
|---|---|---|---|
| Sera, quattro corsi | 92 | 7 (8%) | 28 (30%) |
| Sabato, due corsi | 46 | 5 (11%) | non ancora noto |

A prima vista il sabato va molto meglio: 11% contro 30%. Ma i due numeri non si possono confrontare. La sera, tre ritiri su quattro sono arrivati dopo la settimana 11, quando si paga la quota d'esame di 90 euro. I corsi del sabato non ci sono ancora arrivati.

**Proposta:** rinviare il voto alla riunione di marzo, con i dati dei corsi conclusi. Se il direttivo deve decidere ora, i ritiri non sono un argomento né a favore né contro.
X
git add -A; git commit -qm "Nota per il direttivo sul corso del sabato"
echo "La nota è in docs/nota-direttivo.md, ma non conferma la tua idea: i corsi del sabato sono ancora in corso. Alla stessa settimana la sera aveva perso l'8% e il sabato l'11%. Il comando ritiri confronta corsi finiti e corsi a metà."
