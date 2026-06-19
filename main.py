"""Main entry point for Slay the Spire Agent.

Usage:
    python main.py                    # connect to ws://localhost:6875
    python main.py --uri ws://1.2.3.4:6875
    python main.py --debug            # show raw JSON
    python main.py --quiet            # only decision-level events
"""

import asyncio
import sys
import os

# Ensure src is importable
sys.path.insert(0, os.path.dirname(__file__))

from src.interface.cli import main

if __name__ == "__main__":
    asyncio.run(main())
