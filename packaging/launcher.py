"""Point d'entrée unique du binaire packagé (GUI et CLI)."""

from __future__ import annotations

import sys


def main() -> int:
    args = sys.argv[1:]
    if args[:1] == ["--setup"]:
        from venom.cli import setup_entry

        setup_entry()
        return 0
    if args[:1] == ["--cli"]:
        from venom.cli import app

        app(args[1:])
        return 0
    from venom.desktop.app import main as desktop_main

    return desktop_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
