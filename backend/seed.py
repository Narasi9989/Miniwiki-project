"""Convenience wrapper: `python seed.py [--reset]` from the backend folder."""

import sys

from app.utils.seed import main

if __name__ == "__main__":
    main(sys.argv[1:])
