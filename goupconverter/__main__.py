"""python -m goupconverter              the dashboard (main window)
   python -m goupconverter --converter  the converter window (import, edit, export)
   python -m goupconverter --cli    in the terminal (--dry-run: build only, change nothing)
   python -m goupconverter --share  show what would be shared, and send it if you confirm"""
import argparse


def main():
    ap = argparse.ArgumentParser(prog="goupconverter")
    ap.add_argument("--cli", action="store_true", help="run in the terminal, no window")
    ap.add_argument("--converter", action="store_true", help="open the converter window (import from the watch)")
    ap.add_argument("--dry-run", action="store_true", help="build the activities, change nothing on the watch")
    ap.add_argument("--share", action="store_true", help="share anonymised data from imported sessions")
    ap.add_argument("--export", action="store_true", help="write imported sessions not exported yet to CSV and JSON")
    args = ap.parse_args()
    if args.share:
        return share_cli()
    if args.export:
        from . import core, export
        paths = export.write(core.data_dir())
        print("\n".join(str(p) for p in paths[:2]) if paths else "Nothing new to export.")
        return
    if args.converter:
        from .gui import main as gui
        return gui()
    if not args.cli and not args.dry_run:
        try:
            from .dashboard import main as dashboard
            return dashboard()
        except Exception as e:                       # no web view here (e.g. Windows without WebView2)
            print(f"Dashboard unavailable ({e}); opening the converter window.")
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


def share_cli():
    import json
    from . import __version__, core, share
    records = core.unshared()
    if not records:
        print("Nothing to share: no finished imports, or all of them are already shared.")
        return
    print("What is sent, and why:")
    for name, why in share.FIELDS:
        print(f"  - {name}: {why}")
    print(share.NEVER)
    shares = share.build(records, __version__)
    print(f"\nYour data ({len(records)} session(s)), exactly as sent:")
    for s in shares:
        print(json.dumps(s, ensure_ascii=False))
    if input("\nSend it? [y/N] ").strip().lower() != "y":
        print("Nothing sent.")
        return
    for s in shares:
        share.send(s)
    core.mark_shared([r["id"] for r in records])
    print("Sent. Thank you!")


if __name__ == "__main__":
    main()
