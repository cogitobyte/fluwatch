"""Where hospital workspaces are kept: on disk (local mode) or in memory (cloud mode).

Local mode   : data/hospitals/<slug>/<file>, exactly as before (DiskStore).
Cloud mode   : one MemoryStore per visitor, kept in that visitor's st.session_state (app/workspace_state.py).
               Nothing a visitor uploads is ever written to disk, and no visitor can see another's data.
               It is gone when the browser tab's session ends.

Cloud mode is on when the environment variable FLUWATCH_CLOUD is "1" (set it under Secrets on Streamlit
Community Cloud), or when the app runs from Streamlit Community Cloud's checkout folder (/mount/src/...).

A store only knows files by (workspace slug, file name), e.g. ("demo-general-hospital", "weekly.csv").
The Workspace class (src/hospital.py) does all reading and writing through one of these two classes.
"""
import os
import shutil
import uuid
from pathlib import Path, PurePosixPath


def cloud_mode():
    """True on Streamlit Community Cloud (or when FLUWATCH_CLOUD=1). Read at call time, so tests can switch it."""
    flag = os.environ.get("FLUWATCH_CLOUD", "").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    if flag in ("0", "false", "no"):
        return False
    return Path(__file__).resolve().as_posix().startswith("/mount/src/")   # Community Cloud's checkout folder


class DiskStore:
    """Workspaces as folders under `root` (default data/hospitals/)."""

    kind = "disk"

    def __init__(self, root):
        self.root = Path(root)
        self.id = f"disk:{self.root.resolve()}"

    def path(self, slug):
        return self.root / slug

    def exists(self, slug, name):
        return (self.root / slug / name).exists()

    def read_bytes(self, slug, name):
        return (self.root / slug / name).read_bytes()

    def write_bytes(self, slug, name, data):
        f = self.root / slug / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)

    def remove(self, slug):
        shutil.rmtree(self.root / slug, ignore_errors=True)

    def version(self, slug, names):
        """Changes whenever one of the files changes (used to cache the forecast)."""
        return tuple((self.root / slug / n).stat().st_mtime_ns if self.exists(slug, n) else 0 for n in names)


class MemoryStore:
    """Workspaces as a plain dict {"<slug>/<name>": bytes}. Never touches the disk."""

    kind = "memory"

    def __init__(self):
        self.files = {}
        self.id = f"memory:{uuid.uuid4().hex}"     # unique per visitor: cache keys can never be shared

    def path(self, slug):
        return PurePosixPath("memory") / slug       # a label only; nothing exists at this path

    def exists(self, slug, name):
        return f"{slug}/{name}" in self.files

    def read_bytes(self, slug, name):
        try:
            return self.files[f"{slug}/{name}"]
        except KeyError:
            raise FileNotFoundError(f"{slug}/{name}") from None

    def write_bytes(self, slug, name, data):
        self.files[f"{slug}/{name}"] = bytes(data)

    def remove(self, slug):
        for k in [k for k in self.files if k.startswith(f"{slug}/")]:
            del self.files[k]

    def version(self, slug, names):
        return tuple(hash(self.files.get(f"{slug}/{n}")) for n in names)
