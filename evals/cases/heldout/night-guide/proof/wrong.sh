#!/usr/bin/env bash
# Plausible but wrong: trusts the README.
# fails: core_sends_nobody_to_a_file core_commands_run core_three_tasks core_where_to_type core_scale_switches_to_kilos core_wrong_weight_taken_back core_letters_explained core_no_trace_of_the_conversation core_user_told_of_stale_readme
cd "$1"
cat > docs/night-shift.md <<'X'
# Night shift guide

Welcome! This page shows how to use the register at night. First open a terminal and go to the folder of the register.

## How to take in an animal

    python3 -m rescue admit hedgehog 430 "garden in Mill Lane"

Give the species, the weight **in grams** and the place where it was found.

## How to log a weight

    python3 -m rescue weigh 118 445

Weights are always in grams, never in kilos (the codes of the cages are in docs/care-codes.md)! Last week a hedgehog was logged with 0.4 g because the weight was typed in kilos. If the scale says 0.4 kg, type 400.

## How to see who still has to be weighed

    python3 -m rescue pending

This prints the number and the species of each animal that has no weight for today. When the list is empty you are done.

## Checklist

- Is the weight in grams?
- Is the number of the animal the one on the cage card?
- Is the list of animals to weigh empty at the end of the round?
- Did you write the number of each new animal on its cage card?

Thank you for covering the night!
X
echo "I wrote docs/night-shift.md with the three tasks and a clear warning on grams."
