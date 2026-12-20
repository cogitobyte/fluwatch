"""Keep the engine (src/) in step with the pages after a redeploy without a restart.

Streamlit re-imports changed modules that live next to the main script (app/), but NOT modules elsewhere,
such as src/. When Streamlit Community Cloud pulls a new commit into a running app (or the files change under a
running local server), the pages run the NEW code against the OLD engine still in memory. Example (21 Dec):
    ImportError: cannot import name 'PRESET_SHORT' from 'src.prepare'
-> "Something went wrong while drawing this page" until someone rebooted the app.

drop_stale_modules() runs at the start (and end) of every run of app/dashboard.py: it notes when each loaded
src/ module's file was last changed, and if any has changed since, it forgets every src/ and app/ module so the
page run imports them fresh. Nothing else changes; normal runs only compare a few file times.
"""
import os
import sys

_STAMP = "__fluwatch_mtime__"


def _under(path, folder):
    return os.path.normcase(os.path.abspath(path)).startswith(folder)


def drop_stale_modules(root):
    """root = the repo folder. Returns the names of the modules dropped ([] when nothing changed)."""
    src_dir = os.path.normcase(os.path.join(os.path.abspath(root), "src")) + os.sep
    app_dir = os.path.normcase(os.path.join(os.path.abspath(root), "app")) + os.sep
    stale = False
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if not f or not _under(f, src_dir):
            continue
        try:
            mtime = os.stat(f).st_mtime
        except OSError:
            continue
        seen = getattr(mod, _STAMP, None)
        if seen is None:
            setattr(mod, _STAMP, mtime)              # first time we see it: remember its file's time
        elif mtime != seen:
            stale = True
    if not stale:
        return []
    dropped = [name for name, mod in list(sys.modules.items())
               if name != "__main__" and getattr(mod, "__file__", None)
               and (_under(mod.__file__, src_dir) or _under(mod.__file__, app_dir))]
    for name in dropped:
        sys.modules.pop(name, None)
    return dropped
