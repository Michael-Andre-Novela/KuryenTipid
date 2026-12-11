"""Run the versioned V3 diagnostic command without invoking GA or the app."""

from .cli import main


if __name__ == "__main__":
    raise SystemExit(main())
