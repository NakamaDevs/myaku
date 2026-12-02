"""Open the workflow matching the current development/release channel."""

import subprocess

from version import channel

bundle = "dev.nakamadevs.myaku" + (".rc" if channel() == "rc" else "")
subprocess.run(["open", f"alfred://runtrigger/{bundle}/show/"], check=True)
