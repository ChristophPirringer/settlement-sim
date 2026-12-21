"""python -m desktop, and the start of the packaged program (desktop/app.spec)."""
import sys

from desktop.launcher import main

if __name__ == "__main__":
    sys.exit(main())
