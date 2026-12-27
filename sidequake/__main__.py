"""Lets `python -m sidequake` work the same as the `sidequake` command."""
import sys

from sidequake.cli import main

sys.exit(main())
