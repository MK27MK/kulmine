#!/usr/bin/env python3
"""The hooks that tie a session to the user's KB. Run with `python3 -I -m unittest discover -s hooks/kb`."""

import os as _os
import tempfile as _tempfile

# No test reaches the user's embedding server or model: kulmine's cache points to an empty folder.
_CACHE = _tempfile.TemporaryDirectory()
_os.environ["KULMINE_CACHE"] = _CACHE.name

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent


class KbHooks(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.base = Path(self.folder.name)
        self.kb = self.base / "Notes"
        (self.kb / "Svelte" / "state").mkdir(parents=True)
        (self.kb / "Svelte" / "state" / "state.raw vs state.md").write_text(
            "---\nsummary: $state.raw skips deep reactivity.\n---\n`$state.raw` keeps a value without deep reactivity; reassign it to update.")
        (self.kb / "Svelte" / "Bindings.md").write_text("bind:value ties an input to a variable.")
        (self.kb / "Health").mkdir()
        (self.kb / "Health" / "Svelte state of mind.md").write_text("Private: state.raw and state in svelte.")
        (self.kb / ".kulmine").mkdir()
        (self.kb / ".kulmine" / "excluded.json").write_text('{"folders": ["Health"]}')

    def tearDown(self):
        self.folder.cleanup()

    def connect(self):
        (self.base / "config.json").write_text(json.dumps({"kb": str(self.kb)}))

    def run_hook(self, script: str, payload: dict) -> str:
        env = {**os.environ, "KULMINE_CONFIG_HOME": str(self.base)}
        env.pop("KULMINE_STYLE", None)
        return subprocess.run([sys.executable, "-I", str(HOOKS / script)], input=json.dumps(payload), env=env,
                              capture_output=True, text=True, check=True).stdout

    def test_a_message_gets_the_notes_on_its_subject(self):
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertEqual(self.run_hook("search_kb.py", prompt), "")
        self.connect()
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertIn(str(self.kb / "Svelte" / "state" / "state.raw vs state.md") + ": $state.raw skips deep reactivity.",
                      context)
        self.assertNotIn("Bindings.md", context)
        self.assertNotIn("Health", context)
        unrelated = {"hook_event_name": "UserPromptSubmit", "prompt": "fix the failing test"}
        self.assertEqual(self.run_hook("search_kb.py", unrelated), "")

    def test_a_connection_saved_under_the_old_key_still_works_and_moves_to_the_new_one(self):
        config = self.base / "config.json"
        config.write_text(json.dumps({"vault": str(self.kb), "setup": {"skipped": ["desktop"]}}))
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertIn("state.raw vs state.md", self.run_hook("search_kb.py", prompt))
        subprocess.run([sys.executable, str(HOOKS.parents[1] / "app" / "kb.py"), "connect", str(self.kb)], check=True,
                       capture_output=True, env={**os.environ, "KULMINE_CONFIG_HOME": str(self.base)})
        self.assertEqual(json.loads(config.read_text()), {"kb": str(self.kb.resolve()), "setup": {"skipped": ["desktop"]}})

    def test_a_message_of_one_word_gets_only_the_note_with_that_name(self):
        (self.kb / "Svelte" / "Continuous deploy.md").write_text("---\naliases: [CD, rilascio continuo]\n---\nShip each commit.")
        self.connect()
        for prompt in ("continuo", "ok continuo"):
            self.assertEqual(self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), "")
        for prompt in ("CD?", "spiegami la CD", "bindings"):
            self.assertIn("Notes/Svelte/", self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}), prompt)

    def test_a_message_gets_the_agents_own_notes_apart_from_the_users(self):
        git_identity = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
                        "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}

        def run_git(repository, *arguments):
            subprocess.run(["git", "-C", str(repository), *arguments], check=True, capture_output=True, env=git_identity)

        run_git(self.base, "init", "-q", "-b", "main", str(self.kb))
        run_git(self.kb, "add", "-A")
        run_git(self.kb, "commit", "-q", "-m", "Notes")
        agent_kb = self.base / "Notes-ai"
        run_git(self.kb, "worktree", "add", "-q", "-b", "ai", str(agent_kb), "main")
        (agent_kb / "Svelte" / "state" / "Raw state for big lists.md").write_text(
            "Use state.raw for a big list in svelte that you replace whole: deep state proxies every item.")
        run_git(agent_kb, "add", "-A")
        run_git(agent_kb, "commit", "-q", "-m", "Learn about raw state")
        self.connect()
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        users_block, agents_block = context.split("\n\nYour own notes")
        self.assertIn(str(self.kb / "Svelte" / "state" / "state.raw vs state.md"), users_block)
        self.assertIn(str(agent_kb / "Svelte" / "state" / "Raw state for big lists.md"), agents_block)
        self.assertNotIn("state.raw vs state.md", agents_block)
        writing_the_copy = {"tool_name": "Write", "tool_input": {"file_path": str(agent_kb / "lessons" / "x.md")},
                            "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", writing_the_copy), "")

    def test_a_message_gets_the_resources_of_the_narrowest_field(self):
        self.connect()
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "differenza tra state.raw e state in svelte?"}
        self.assertNotIn("0-resources", self.run_hook("search_kb.py", prompt))
        agent_kb = self.base / "Notes-ai"
        for note in (self.kb / "Svelte/0-resources.md", agent_kb / "Svelte/0-resources.md", self.kb / "Svelte/state/0-resources.md"):
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text("| Resource | Use | Phase |")
            context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
            self.assertTrue(context.endswith(f"- {note}"), context)
        note.write_text("| state.raw | the difference from state in svelte | state |")
        context = json.loads(self.run_hook("search_kb.py", prompt))["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(context.count(str(note)), 1, context)
        unrelated = {"hook_event_name": "UserPromptSubmit", "prompt": "fix the failing test"}
        self.assertEqual(self.run_hook("search_kb.py", unrelated), "")

    def listed_notes(self, prompt: str) -> list[str]:
        """The names of the notes the hook lists for the message, in their order."""
        output = self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt})
        context = json.loads(output)["hookSpecificOutput"]["additionalContext"] if output else ""
        return [Path(line[2:].split(".md")[0]).name for line in context.splitlines() if line.startswith("- /")]

    def write_logo_notes(self):
        (self.kb / "meta-task").mkdir()
        (self.kb / "meta-task" / "creare un logo.md").write_text(
            "---\nsummary: Know-how per creare un logo.\naliases: [fammi un logo]\n---\nParti dalla sagoma.")
        (self.kb / "Design").mkdir()
        (self.kb / "Design" / "Psicologia dei colori.md").write_text("Il rosso di un logo attira, il blu di un logo rassicura.")
        (self.kb / "Design" / "Gestalt.md").write_text("La mente completa la sagoma di un logo: chiusura e vicinanza.")
        self.connect()

    def test_a_job_gets_its_procedure_first_and_only_the_notes_it_names(self):
        self.write_logo_notes()
        self.assertEqual(self.listed_notes("fammi un logo per la mia pasticceria"), ["creare un logo"])
        self.assertEqual(self.listed_notes("puoi creare un logo con la sagoma di una torta?"), ["creare un logo"])
        self.assertEqual(self.listed_notes("fammi un logo che segua la psicologia dei colori"),
                         ["creare un logo", "Psicologia dei colori"])

    def test_a_procedure_answers_to_the_forms_of_its_request_and_to_no_other_job(self):
        self.write_logo_notes()
        (self.kb / "meta-task" / "scrivere copy.md").write_text(
            "---\nsummary: Know-how per scrivere i testi di un sito.\naliases: [riscrivi i titoli, claim]\n---\nSe c'\u00e8 un logo, il testo lo segue.")
        for prompt, procedures in (("rifai i loghi dei tre clienti", ["creare un logo"]),
                                   ("riscrivi il titolo della pagina", ["scrivere copy"]),
                                   ("fammi un claim per la pasticceria", ["scrivere copy"]),
                                   # One word of a longer alias is too common to pick a job.
                                   ("aggiungi un titolo al grafico dei rendimenti", []),
                                   ("lancia i test e committa", []), ("aggiorna le dipendenze del progetto", [])):
            self.assertEqual([note for note in self.listed_notes(prompt) if note in ("creare un logo", "scrivere copy")],
                             procedures, prompt)

    def test_a_request_for_the_result_of_a_job_finds_its_procedure_though_the_field_shares_the_word(self):
        self.write_logo_notes()
        for job_name, note_summary, aliases in (
                ("creare sito web", "Know-how per un sito web.", "fare un sito, build a website, landing page"),
                ("progettare UI", "Know-how per l'aspetto di un sito.", "stile di un sito, interfaccia elegante"),
                ("progettare UX", "Know-how per l'uso di un sito.", "struttura di un sito, menu di navigazione"),
                ("fare SEO", "Know-how per la SEO di un sito.", "indicizzazione di un sito"),
                ("scrivere copy", "Know-how per i testi di un sito.", "scrivere i testi di un sito, scrivi un annuncio")):
            (self.kb / "meta-task" / f"{job_name}.md").write_text(f"---\nsummary: {note_summary}\naliases: [{aliases}]\n---\nFasi.")
        for prompt in ("fammi un sito", "fare un sito", "devo fare un sito per un ristorante, da zero, che converta", "mi serve un sito",
                       "voglio un sito da 20k che converta", "rifai il sito", "ho bisogno di un nuovo sito", "make a website",
                       "rifai da zero il sito", "il sito va rifatto", "Il sito è vecchio. Rifacciamolo", "sito per idraulico",
                       "partiamo col sito", "tiriamo su un sito", "put together a website for the bar", "crea una landing page"):
            self.assertEqual(self.listed_notes(prompt)[:1], ["creare sito web"], prompt)
        for prompt, procedure in (("fammi due varianti di annuncio", "scrivere copy"), ("riordina il menu del sito", "progettare UX"),
                                  ("l'interfaccia è brutta, rendila elegante", "progettare UI")):
            self.assertEqual(self.listed_notes(prompt)[:1], [procedure], prompt)
        for prompt in ("fai un backup del sito", "voglio vedere il sito", "il sito è lento", "pubblica il sito", "make the website faster",
                       "scrivi i test del componente", "rinomina il logo in brand", "logo.png non si carica", "apri il progetto"):
            self.assertEqual([note for note in self.listed_notes(prompt) if note.startswith(("creare", "progettare", "fare", "scrivere"))],
                             [], prompt)

    def test_the_verb_of_a_job_outranks_its_object_and_a_bug_report_opens_no_procedure(self):
        self.write_logo_notes()
        for job_name, aliases in (("animare interfacce", "animate, animazioni"), ("creare sito web", "fare un sito, crea un ecommerce"),
                                  ("progettare UI", "redesign, stile di un sito"), ("scrivere copy", "write an ad")):
            (self.kb / "meta-task" / f"{job_name}.md").write_text(f"---\naliases: [{aliases}]\n---\nFasi.")
        for prompt, procedure in (("animate the logo", "animare interfacce"), ("anima il logo", "animare interfacce"),
                                  ("build an e-commerce site", "creare sito web"), ("mi fai un sitarello per il bar?", "creare sito web"),
                                  ("redesign the dashboard", "progettare UI"), ("redesign the logo", "creare un logo"),
                                  ("write a Facebook ad for my course", "scrivere copy")):
            self.assertEqual(self.listed_notes(prompt)[:1], [procedure], prompt)
        for prompt in ("il logo non si carica in produzione", "test_logo_upload va aggiornato", "in quale cartella sta il logo?",
                       "apri il file del logo", "scrivi una mail ad Anna"):
            self.assertNotIn("creare un logo", self.listed_notes(prompt), prompt)
            self.assertNotIn("scrivere copy", self.listed_notes(prompt), prompt)

    def test_a_request_in_other_words_gets_the_names_of_the_procedures(self):
        def context(prompt: str) -> str:
            return self.run_hook("search_kb.py", {"hook_event_name": "UserPromptSubmit", "prompt": prompt})

        self.connect()
        self.assertEqual(context("fammi un simbolo col lupo"), "")
        self.write_logo_notes()
        self.assertIn("in other words for one of these jobs", context("fammi un simbolo col lupo"))
        for prompt in ("fammi un logo", "continua", "che ore sono?", "la build dà errore 500"):
            self.assertNotIn("in other words", context(prompt), prompt)

    def test_a_job_with_a_question_in_it_is_still_a_job(self):
        self.write_logo_notes()
        prompt = ("Rifai il logo della pasticceria. Tieni la torta e la psicologia dei colori. Togli la scritta sotto. "
                  "Quanto tempo serve?")
        self.assertEqual(self.listed_notes(prompt), ["creare un logo", "Psicologia dei colori"])

    def test_a_job_that_gives_a_reason_or_names_an_explanation_is_no_question(self):
        self.write_logo_notes()
        for prompt in ("Rifammi il logo perch\u00e9 non rispetta la psicologia dei colori",
                       "Crea un logo che spiega la psicologia dei colori",
                       "Fammi un logo con la psicologia dei colori. Perch\u00e9 non usiamo il rosso?"):
            self.assertEqual(self.listed_notes(prompt), ["creare un logo", "Psicologia dei colori"], prompt)
        for prompt in ("mi spieghi la psicologia dei colori di un logo", "perch\u00e9 la psicologia dei colori conta in un logo"):
            self.assertEqual(self.listed_notes(prompt)[0], "Psicologia dei colori", prompt)

    def test_an_explanation_asked_without_a_question_mark_gets_the_notes_first(self):
        self.write_logo_notes()
        for prompt in ("vorrei capire la psicologia dei colori in un logo", "dimmi come funziona la psicologia dei colori di un logo",
                       "dimmi cosa significa psicologia dei colori per un logo"):
            self.assertEqual(self.listed_notes(prompt)[0], "Psicologia dei colori", prompt)
        # The note answers without being named, whatever the wording of the question.
        for prompt in ("vorrei capire come la mente completa la sagoma", "parlami della mente che completa la sagoma",
                       "Ciao! Come completa la sagoma la mente?", "Sto studiando design. Come completa la sagoma la mente?"):
            self.assertEqual(self.listed_notes(prompt), ["Gestalt"], prompt)
        # A procedure for the subject of the sentence before keeps the note too.
        for question in ("Come completa la sagoma la mente?", "Parlami della mente che completa la sagoma.",
                         "Prima spiegami come la mente completa la sagoma.", "Non mi è chiaro come la mente completa la sagoma."):
            self.assertIn("Gestalt", self.listed_notes(f"Ho finito il logo. {question}"), question)

    def test_a_job_that_names_a_concept_of_one_word_gets_its_note_unless_the_word_is_an_everyday_one(self):
        self.write_logo_notes()
        self.assertEqual(self.listed_notes("fammi un logo con la gestalt"), ["creare un logo", "Gestalt"])
        snapshot = Path(_CACHE.name) / "models" / "models--qdrant--multilingual-e5-large-onnx" / "snapshots" / "1"
        snapshot.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, Path(_CACHE.name) / "models")
        for word, notes in (("logo", ["creare un logo", "Gestalt"]), ("gestalt", ["creare un logo"])):
            (snapshot / "tokenizer.json").write_text(json.dumps({"model": {"vocab": [[f"\u2581{word}", -9.5]]}}, ensure_ascii=False))
            self.assertEqual(self.listed_notes("fammi un logo con la gestalt"), notes, word)

    def test_the_map_of_the_kb_comes_only_when_the_message_names_it(self):
        self.write_logo_notes()
        (self.kb / "0-mappa.md").write_text("---\naliases: [dove va una nota]\n---\nDesign: la sagoma di un logo, chiusura e vicinanza, la mente.")
        self.assertEqual(self.listed_notes("come completa la sagoma la mente?"), ["Gestalt"])
        self.assertEqual(self.listed_notes("dove va una nota sulla sagoma?")[0], "0-mappa")
        self.assertIn("0-mappa", self.listed_notes("aggiorna la 0-mappa con la sagoma"))

    def test_a_name_of_two_capital_letters_answers_to_small_ones(self):
        self.write_logo_notes()
        (self.kb / "meta-task" / "progettare UI.md").write_text("---\nsummary: Know-how per l'aspetto di un'app.\n---\nLa griglia.")
        self.assertEqual(self.listed_notes("rivedi la ui/ux dell'app"), ["progettare UI"])

    def test_a_session_starts_with_the_procedures_and_what_each_covers(self):
        start = {"hook_event_name": "SessionStart", "source": "startup"}
        self.assertEqual(self.run_hook("show_procedures.py", start), "")
        self.connect()
        self.assertEqual(self.run_hook("show_procedures.py", start), "")
        self.write_logo_notes()
        own_procedure = self.base / "Notes-ai" / "meta-task" / "scrivere copy.md"
        own_procedure.parent.mkdir(parents=True)
        own_procedure.write_text("---\nsummary: Know-how per i testi di un sito.\n---\nParti dal lettore.")
        context = json.loads(self.run_hook("show_procedures.py", start))["hookSpecificOutput"]["additionalContext"]
        self.assertIn(f"- {self.kb / 'meta-task' / 'creare un logo.md'}: Know-how per creare un logo.", context)
        self.assertIn(f"- {own_procedure}: Know-how per i testi di un sito.", context)
        self.assertNotIn("Gestalt", context)

    def test_a_job_whose_procedure_links_its_resources_gets_no_others(self):
        self.write_logo_notes()
        (self.kb / "Design" / "0-resources.md").write_text("| Resource | Use | Phase |")
        prompt = "fammi un logo che segua la psicologia dei colori"
        self.assertEqual(self.listed_notes(prompt)[-1], "0-resources")
        with (self.kb / "meta-task" / "creare un logo.md").open("a") as note:
            note.write("\nEsempi: [[Design/0-resources|risorse]].")
        self.assertNotIn("0-resources", self.listed_notes(prompt))

    def test_a_question_gets_the_notes_on_the_concept_before_the_procedures(self):
        self.write_logo_notes()
        for prompt in ("perché la mente completa la sagoma di un logo?", "spiegami come la mente completa la sagoma di un logo"):
            notes = self.listed_notes(prompt)
            self.assertEqual(notes[0], "Gestalt", prompt)
            self.assertLess(notes.index("Gestalt"), notes.index("creare un logo") if "creare un logo" in notes else 99, prompt)

    def test_a_report_of_background_work_gets_no_notes(self):
        self.connect()
        report = "<task-notification>\n<summary>differenza tra state.raw e state in svelte?</summary>\n</task-notification>"
        self.assertEqual(self.listed_notes(report), [])

    def test_changes_to_the_kbs_history_are_denied(self):
        self.connect()
        agent_kb = self.base / "Notes-ai"
        denied_commands = [f"git -C '{self.kb}' commit -am 'Fix links'", f"cd '{self.kb}' && git reset --hard",
                           f"NOTES='{self.kb}'; cd \"$NOTES\" && git commit -am 'Fix links'",
                           "bin/kulmine kb ids", "cd /tmp && kulmine kb ids",
                           f"git -C '{agent_kb}' update-ref refs/heads/main ai",
                           f"git -C '{agent_kb}' update-ref -m '- Move it' refs/heads/main ai",
                           f"git -C '{agent_kb}' update-ref -d refs/heads/main",
                           f"git -C '{agent_kb}' update-ref main refs/kulmine/maintenance",
                           f"git -C '{agent_kb}' update-ref refs/kulmine/user-snapshot ai",
                           f"echo 'update refs/heads/main ai' | git -C '{agent_kb}' update-ref --stdin",
                           f"git -C '{agent_kb}' update-ref refs/kulmine/maintenance ai && git -C '{agent_kb}' update-ref refs/heads/main ai",
                           f"git -C '{agent_kb}' push . ai:main", f"git -C '{agent_kb}' branch -f main ai"]
        for command in denied_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_kb_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", command)
        allowed_commands = [f"git -C '{self.kb}' log --oneline", f"git -C '{agent_kb}' commit -am 'Fix links'",
                            f"cd '{self.kb}' && git status", "kulmine kb ai path",
                            f"(cd '{self.kb}' && git status) && git commit -am 'Fix the page'",
                            f"git -C '{agent_kb}' update-ref refs/kulmine/maintenance ai",
                            f"git -C '{agent_kb}' update-ref refs/kulmine/know-how ai",
                            f"git -C '{self.kb}' update-ref refs/kulmine/maintenance ai",
                            f"git -C '{agent_kb}' update-ref -m 'Checked' refs/kulmine/maintenance 1f2e3d4 0a1b2c3",
                            f"git -C '{agent_kb}' update-ref -d refs/kulmine/maintenance",
                            f"git -C '{agent_kb}' update-ref refs/heads/ai 1f2e3d4",
                            f"git -C '{agent_kb}' branch --list", f"git -C '{agent_kb}' mv a.md b.md"]
        for command in allowed_commands:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_kb_writes.py", payload), "", command)

    def test_writes_into_the_kb_are_denied(self):
        note = self.kb / "Svelte" / "Bindings.md"
        calls = [("Write", {"file_path": str(note)}), ("Edit", {"file_path": str(note)}),
                 ("Bash", {"command": f"echo hi > '{note}'"}), ("Bash", {"command": f"mv '{note}' /tmp/x.md"}),
                 ("Bash", {"command": f"cd '{note.parent}' && echo hi > Runes.md"})]
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            self.assertEqual(self.run_hook("deny_kb_writes.py", payload), "")
        self.connect()
        for tool_name, tool_input in calls:
            payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": str(self.base)}
            decision = json.loads(self.run_hook("deny_kb_writes.py", payload))["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny", tool_input)
        elsewhere = {"tool_name": "Write", "tool_input": {"file_path": str(self.base / "a.md")}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", elsewhere), "")
        reading = {"tool_name": "Bash", "tool_input": {"command": f"cat '{note}'"}, "cwd": str(self.base)}
        self.assertEqual(self.run_hook("deny_kb_writes.py", reading), "")

    def test_a_self_improvement_page_without_terms_is_sent_back(self):
        page = self.base / ".kulmine" / "pages" / "self-improvement" / "state.html"
        page.parent.mkdir(parents=True)
        page.write_text("<h1>State</h1>")
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(page)}}
        self.assertEqual(self.run_hook("require_page_terms.py", payload), "")
        self.connect()
        reason = json.loads(self.run_hook("require_page_terms.py", payload))["reason"]
        self.assertIn("kulmine-terms", reason)
        page_under_the_former_name = self.base / ".kulmine" / "pages" / "domain-expansion" / "state.html"
        page_under_the_former_name.parent.mkdir(parents=True)
        page_under_the_former_name.write_text("<h1>State</h1>")
        self.assertIn("kulmine-terms", self.run_hook(
            "require_page_terms.py", {"tool_input": {"file_path": str(page_under_the_former_name)}}))
        page.write_text('<script type="application/json" id="kulmine-terms">[]</script><script src="/terms.js"></script>')
        self.assertEqual(self.run_hook("require_page_terms.py", payload), "")
        terms = [{"name": "Kelly", "note": "Bet $f = p - q/b$ of the bankroll."},
                 {"name": "Beta", "note": "The slope \\(\\beta\\) of the regression."}]
        page.write_text(f'<script type="application/json" id="kulmine-terms">{json.dumps(terms)}</script>'
                        '<script src="/terms.js"></script>')
        reason = json.loads(self.run_hook("require_page_terms.py", payload))["reason"]
        self.assertIn("Beta", reason)
        self.assertNotIn("Kelly", reason)
        local_page = self.base / ".kulmine" / "local" / "self-improvement" / "state.html"
        local_page.parent.mkdir(parents=True)
        local_page.write_text("<h1>State</h1>")
        self.assertIn("kulmine-terms", self.run_hook("require_page_terms.py", {"tool_input": {"file_path": str(local_page)}}))
        other = self.base / ".kulmine" / "pages" / "plan" / "x.html"
        other.parent.mkdir(parents=True)
        other.write_text("<h1>Plan</h1>")
        self.assertEqual(self.run_hook("require_page_terms.py", {"tool_input": {"file_path": str(other)}}), "")


if __name__ == "__main__":
    unittest.main()
