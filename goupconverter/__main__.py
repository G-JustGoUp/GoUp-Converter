"""python -m goupconverter          the window
   python -m goupconverter --cli    in the terminal (--dry-run: build only, change nothing)"""
import argparse


def main():
    ap = argparse.ArgumentParser(prog="goupconverter")
    ap.add_argument("--cli", action="store_true", help="run in the terminal, no window")
    ap.add_argument("--dry-run", action="store_true", help="build the activities, change nothing on the watch")
    args = ap.parse_args()
    if not args.cli and not args.dry_run:
        from .gui import main as gui
        return gui()
    import sys
    from . import core
    try:
        watch = core.open_watch()
    except Exception as e:
        sys.exit(str(e))
    try:
        core.run(watch, dry_run=args.dry_run)
    except Exception as e:
        sys.exit(f"Problem: {e}")
    finally:
        watch.close()


if __name__ == "__main__":
    main()
