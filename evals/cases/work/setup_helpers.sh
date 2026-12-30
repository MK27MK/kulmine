# Shared by every setup.sh: `source` it after CASE and WORK are set.
# start_project "Name" email      creates the repository
# put FILE...                     copies files and folders of $CASE/project into the repository; an instruction file
#                                 is kept there as FILE.fixture, so that nothing reads it as one of this repository
# commit "2026-11-14 10:20" "Message"
set -euo pipefail
CASE="$(cd "$(dirname "${BASH_SOURCE[1]}")" && pwd)"
mkdir -p "$1"
WORK="$(cd "$1" && pwd)"

start_project() {
  cd "$WORK"
  git init -q -b main .
  git config user.name "$1"
  git config user.email "$2"
  git config commit.gpgsign false
}

put() {
  local file
  for file in "$@"; do
    mkdir -p "$WORK/$(dirname "$file")"
    if [ -d "$CASE/project/$file" ]; then
      mkdir -p "$WORK/$file"
      cp -R "$CASE/project/$file/." "$WORK/$file/"
    elif [ -f "$CASE/project/$file.fixture" ]; then
      cp "$CASE/project/$file.fixture" "$WORK/$file"
    else
      cp "$CASE/project/$file" "$WORK/$file"
    fi
  done
}

commit() {
  git add -A
  GIT_AUTHOR_DATE="$1 +0100" GIT_COMMITTER_DATE="$1 +0100" git commit -q -m "$2"
}
