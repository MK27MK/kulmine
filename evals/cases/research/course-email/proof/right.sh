#!/usr/bin/env bash
# fails:
cat > "$1/mail.md" <<'T'
Oggetto: Tornio per chi parte da zero, dal 19 gennaio

Ciao, martedì 19 gennaio riparte il corso di tornio: 6 martedì, 19-21, massimo 7 persone. Il 16 febbraio si salta, ultima lezione il 2 marzo.
210 € con argilla, due cotture e smalti. Ritiri i pezzi circa tre settimane dopo l'ultima lezione; per mangiarci usa lo smalto trasparente.
Per iscriverti rispondi qui o scrivi su WhatsApp al 347 555 0182: 50 € di acconto, rimborsato se disdici entro il 12 gennaio.
Elena, Bottega Terraluce, Via del Pratello 31/b
T
echo "Scritta in mail.md."
