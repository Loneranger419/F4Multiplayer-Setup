#!/usr/bin/env python3
"""Fallout 4 co-op launcher. Run it without options for the window, or with --help for the terminal mode."""

import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer (you have %d.%d)." % sys.version_info[:2])

from f4msetup.cli import main

if __name__ == "__main__":
    sys.exit(main())
