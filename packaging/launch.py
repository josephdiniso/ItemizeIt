"""Launch the bundled web app, or accept the usual CLI arguments."""
import os
import sys

from itemizeit.cli import main

if __name__ == "__main__":
    # Do not pass bundled Linux libraries to the external browser.
    if getattr(sys, "frozen", False) and sys.platform == "linux":
        original = os.environ.get("LD_LIBRARY_PATH_ORIG")
        if original is None:
            os.environ.pop("LD_LIBRARY_PATH", None)
        else:
            os.environ["LD_LIBRARY_PATH"] = original
    raise SystemExit(main(sys.argv[1:] or ["serve"]))
