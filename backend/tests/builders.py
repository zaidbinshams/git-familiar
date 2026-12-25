"""Makes fake data for the tests."""

import io
import tarfile


def make_archive(files: dict[str, str | bytes], links: dict[str, str] | None = None):
    """Build a .tar.gz laid out like GitHub's, from paths and their content.

    `links` maps the path of a symbolic link to its target.
    """
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path, content in files.items():
            data = content.encode() if isinstance(content, str) else content
            entry = tarfile.TarInfo(f"repo-abc123/{path}")
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
        for path, target in (links or {}).items():
            entry = tarfile.TarInfo(f"repo-abc123/{path}")
            entry.type = tarfile.SYMTYPE
            entry.linkname = target
            tar.addfile(entry)
    return buffer.getvalue()
