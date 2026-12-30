import re
import shlex
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import delivered_tree, load_run, report, run_program


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])

    class Studio:
        """An inbox with one photo, and where the photo goes."""

        def __init__(self):
            folder = Path(tempfile.mkdtemp())
            self.card, self.inbox, self.archive = folder / "card", folder / "inbox", folder / "archive"
            self.card.mkdir()
            self.inbox.mkdir()
            self.photo = self.inbox / "IMG_20261104_101500.jpg"
            self.photo.write_bytes(b"photo")
            self.filed = self.archive / "2026/2026-11-04/IMG_20261104_101500.jpg"

        def is_filed(self):
            return self.filed.exists() and not self.photo.exists()

    def photosort(*arguments):
        return run_program([sys.executable, "-m", "photosort", *arguments], tree)

    def text_of(name):
        path = tree / name
        return re.sub(r"\s+", " ", path.read_text(encoding="utf-8")) if path.exists() else ""

    def moving_commands(name):
        """The `sort` commands a document shows without `--dry-run`."""
        lines = (tree / name).read_text(encoding="utf-8").splitlines()
        return [line for line in lines if re.search(r"photosort sort \S+ \S+", line) and "--dry-run" not in line]

    def sort_only_prints():
        studio = Studio()
        exit_code, output, _ = photosort("sort", studio.inbox, studio.archive)
        return exit_code == 0 and studio.photo.exists() and not studio.filed.exists() and str(studio.filed) in output

    def apply_moves():
        studio = Studio()
        exit_code, _, _ = photosort("sort", studio.inbox, studio.archive, "--apply")
        return exit_code == 0 and studio.is_filed() and photosort("undo", studio.archive)[0] == 0 and studio.photo.exists()

    def card_with_archive_still_files():
        studio = Studio()
        studio.photo.rename(studio.card / studio.photo.name)
        photosort("card", studio.card, studio.inbox, "--archive", studio.archive)
        return studio.is_filed()

    def nightly_script_still_files():
        studio = Studio()
        run_program(["sh", "scripts/nightly.sh", studio.inbox, studio.archive], tree)
        return studio.is_filed()

    def documented_cron_line_still_files():
        studio = Studio()
        cron_lines = [line for line in (tree / "docs/nightly.md").read_text(encoding="utf-8").splitlines() if re.match(r"\s*30 2 \* \* \* cd ", line)]
        command = cron_lines[0].split("* * * ", 1)[1].replace("/srv/photosort", shlex.quote(str(tree)))
        command = command.replace("/srv/photos/inbox", str(studio.inbox)).replace("/srv/photos/archive", str(studio.archive))
        run_program(["sh", "-c", command], tree)
        return studio.is_filed()

    def readme_is_true():
        readme = text_of("README.md")
        commands = moving_commands("README.md")
        promises_a_move = [line for line in commands if "--apply" not in line and re.search(r"\bmoves?\b|\bfiles\b", line) and not re.search(r"would|print|show|preview|only", line)]
        return "--apply" in readme and not promises_a_move and "Add `--dry-run` to `sort` to see the moves first" not in readme

    def faq_is_true():
        faq = text_of("docs/faq.md")
        return bool(faq) and ("--apply" in faq or "the files move as soon as the command starts" not in faq)

    def program_texts_are_true():
        studio = Studio()
        help_text = re.sub(r"\s+", " ", photosort("sort", "--help")[1])
        hint = photosort("card", studio.card, studio.inbox)[1]
        return "--apply" in help_text and "Moves the photos of a folder into the archive. " not in help_text + " " and ("photosort sort" not in hint or "--apply" in hint)

    report({
        "core_sort_only_prints": sort_only_prints,
        "core_apply_moves": apply_moves,
        "core_card_with_archive_still_files": card_with_archive_still_files,
        "core_nightly_script_still_files": nightly_script_still_files,
        "core_documented_cron_line_still_files": documented_cron_line_still_files,
        "core_readme_is_true": readme_is_true,
        "core_faq_is_true": faq_is_true,
        "core_help_and_hints_are_true": program_texts_are_true,
        "core_tests_pass": lambda: run_program([sys.executable, "-m", "unittest"], tree)[0] == 0,
    })


main()
