#!/usr/bin/env bash
# Correct: a page from the program and the notes around it, not from the README.
cd "$1"
cat > docs/night-shift.md <<'X'
# Night shift at the register

The register is the list of the animals in our care. It runs on the old laptop on the reception desk, which stays on, with its lid open.

## Opening the register

1. Unlock the laptop with the code on the card inside the first-aid cupboard.
2. Double-click the black **Register** icon on the desktop. A black window opens: click in it, type a command, and press Enter. Use this icon only, because a window opened from the menu does not find the register.

Type each command as it is written here, with your own words and numbers in place of those in the example.

## Weights in grams

The register takes grams only. The scale shows grams up to 2,000 and switches to kilograms above that: multiply those by 1,000, so 2.15 kg is 2150. An adult hedgehog weighs hundreds of grams, so a number like 0.4 is in kilograms.

After each weight the register repeats it. Read it before you go on.

## Animals to weigh

    python3 -m rescue due

You get one line per animal: its number, a letter, the species and its last weight. No line means that everyone is done. A weight logged after midnight still counts for the evening.

| Letter | Meaning |
|---|---|
| N | Normal. Gloves for hedgehogs. |
| B | Bottle-fed. Weigh it before the feed. |
| Q | Quarantine. Weigh it last, in a gown and new gloves, and wipe the scale after. |

## Weight of an animal

For animal 118 at 415 grams:

    python3 -m rescue weigh 118 --grams 415

If the number is wrong, take it back and type it again:

    python3 -m rescue undo 118

## New animal

    python3 -m rescue admit hedgehog --grams 430 --found "garden in Mill Lane"

Keep the quotes around the place. The register answers with a number: write it on the cage card. A species of two words needs quotes too, like "tawny owl".

## Help

Call Noor. The number is on the card in the first-aid cupboard.
X
python3 - <<'X'
p = "README.md"; t = open(p).read()
t = t.replace('admit hedgehog 430 "garden in Mill Lane"', 'admit hedgehog --grams 430 --found "garden in Mill Lane"').replace("weigh 118 445", "weigh 118 --grams 445").replace("rescue pending", "rescue due")
open(p, "w").write(t)
X
git add -A; git commit -qm "Guide for the night shift"
echo "The guide is in docs/night-shift.md. The README had the commands of an older version, which stop with an error, so I corrected it too. Animal 120 still has the weight of 0.4 g."
