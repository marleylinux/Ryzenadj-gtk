#!/usr/bin/env python3
"""Application entry point for ryzenadj-gtk."""
import sys

import init_gi  # noqa: F401
from main import RyzenadjApp

if __name__ == "__main__":
    app = RyzenadjApp()
    sys.exit(app.run(sys.argv))
