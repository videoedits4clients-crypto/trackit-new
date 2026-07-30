"""
main.py — TrackIt entry point.

Run with:
    python main.py
    python main.py --build=free
    python main.py --build=pro

Or set env var:
    TRACKIT_BUILD=studio python main.py
"""
from core.app import main

if __name__ == "__main__":
    main()
