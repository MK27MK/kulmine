#!/bin/sh
# Files the inbox of the server, from cron. Usage: nightly.sh INBOX ARCHIVE
set -eu

inbox=$1
archive=$2
cd "$(dirname "$0")/.."

mkdir -p "$archive"
python3 -m photosort sort "$inbox" "$archive" >> "$archive/nightly.log" 2>&1
