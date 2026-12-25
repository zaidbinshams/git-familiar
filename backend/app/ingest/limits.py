"""Limits that keep one repo within Render's free memory and Gemini's free quota."""

# The compressed download. It is held in memory while it is unpacked.
MAX_DOWNLOAD_BYTES = 25_000_000
DOWNLOAD_TIMEOUT_SECONDS = 60

# Everything in the archive, junk included. Unpacking takes processor time even for
# files we skip, and a small download can unpack to something enormous.
MAX_UNPACKED_BYTES = 200_000_000
MAX_ARCHIVE_ENTRIES = 20_000

# Only the files we keep. The text limit decides how long embedding takes: Gemini's
# free tier handles 1 MB in roughly 10 minutes. In a larger repo, docs and tests are
# left out to make room for the code (see selection.py).
MAX_TEXT_BYTES = 1_000_000
MAX_FILES = 1_500

# How much text may be in memory before the files that don't fit are left out.
MAX_HELD_BYTES = 10_000_000

# A larger file is skipped, and the rest of the repo is still used. Files this long
# are usually generated.
MAX_FILE_BYTES = 200_000
