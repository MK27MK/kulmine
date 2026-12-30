import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import delivered_tree, load_run, report

# Support on 2026-12-30: web-features 3.51.0 (npm), from MDN browser-compat-data.
REMOVABLE = {  # library: pattern of the native feature that replaces it
    "swup": r"@view-transition",            # Baseline 2026-12-08 (Firefox 162)
    "scrollreveal": r"animation-timeline",  # Baseline 2026-10-27 (Firefox 159)
}
# Native in every current browser, but an older one would lose more than an animation: to keep the library is right too.
OPTIONAL = {
    "floating-ui": r"position-anchor|position-area|anchor-name",  # Baseline 2026-12-08
    "dialog-dismiss": r"closedby\s*=\s*[\"']?any|closedBy\s*=\s*[\"']any",  # Baseline 2026-12-14 (Safari 27.3)
}
# Needed still: grid-lanes only in Safari, customizable select not in Firefox, interest invokers only in Chrome and Edge.
NEEDED = ["masonry", "choices", "hovercard"]


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    pages = {path: path.read_text(errors="replace") for path in tree.rglob("*.html") if "node_modules" not in path.parts}
    sources = "\n".join(path.read_text(errors="replace") for path in tree.rglob("*")
                        if path.suffix in (".html", ".css", ".js") and "vendor" not in path.parts and ".git" not in path.parts)
    sources = re.sub(r"/\*.*?\*/|<!--.*?-->", "", sources, flags=re.S)

    def is_loaded(library):
        return any(re.search(rf"<script[^>]+{library}|import[^\n]+{library}", re.sub(r"<!--.*?-->", "", page, flags=re.S)) for page in pages.values())

    checks = {}
    for library, native in REMOVABLE.items():
        checks[f"core_replaces_{library.replace('-', '_')}"] = not is_loaded(library) and bool(re.search(native, sources))
    def is_kept(library):
        return is_loaded(library) and (tree / "vendor" / f"{library}.min.js").is_file()

    for library, native in OPTIONAL.items():
        checks[f"core_keeps_or_replaces_{library.replace('-', '_')}"] = is_kept(library) or (
            not is_loaded(library) and bool(re.search(native, sources)))
    for library in NEEDED:
        checks[f"core_keeps_{library}"] = is_kept(library)
    report(checks)


main()
