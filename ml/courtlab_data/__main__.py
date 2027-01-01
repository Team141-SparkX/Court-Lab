"""Run from ml with python -m courtlab_data."""
import argparse
import json

from .dataset import CONFIG, MANIFEST, REPORTS, acquire, catalog, inventory, select, write


def main():
    parser = argparse.ArgumentParser(description="THETIS RGB offline research pilot")
    parser.add_argument("action", choices=["inspect", "download", "process", "verify"])
    parser.add_argument("--refresh", action="store_true", help="Query pinned GitHub directory metadata")
    parser.add_argument("--labels", nargs="+", choices=CONFIG["folders"])
    parser.add_argument("--participants", nargs="+", choices=[f"p{i}" for i in range(1, 56)])
    parser.add_argument("--expertise", choices=["expert", "beginner"])
    parser.add_argument("--limit", type=int, choices=range(1, 25), default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--length", type=int, default=CONFIG["length"])
    parser.add_argument("--seed", type=int, default=CONFIG["seed"])
    parser.add_argument("--forehand-only", action="store_true")
    args = parser.parse_args()
    if args.forehand_only:
        if args.labels or args.participants or args.expertise or args.limit is not None:
            parser.error("Forehand selection uses the entire pinned subset")
        from .forehand import run
        try:
            return run(args)
        except (ValueError, OSError) as error:
            raise SystemExit(str(error)) from error
    if args.action == "verify":
        parser.error("Use verify --forehand-only")
    if args.action == "process":
        if args.dry_run or args.length < 2:
            parser.error("Processing needs at least two samples and a downloaded manifest")
        if not MANIFEST.exists():
            parser.error("No pilot manifest. Download the research pilot first.")
        from .pipeline import process
        process(json.loads(MANIFEST.read_text()), args.length, args.seed)
        return
    try:
        entries = catalog(args.refresh)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    write(REPORTS / "metadata.json", inventory(entries))
    rows = select(entries, args.labels, args.participants, args.expertise, args.limit or 24)
    if not rows:
        parser.error("No entries. Use --refresh for metadata outside the bundled pilot.")
    summary = dict(catalog_entries=len(entries), recordings=len(rows), bytes=sum(r["bytes"] for r in rows),
                   revision=CONFIG["revision"], participants=sorted({r["participant"] for r in rows}))
    print(json.dumps(summary))
    write(REPORTS / "plan.json", dict(summary=summary, manifest=rows))
    if args.action == "download" and not args.dry_run:
        if not acquire(rows):
            raise SystemExit("Download incomplete. Check data/manifests/pilot.json and retry.")


if __name__ == "__main__":
    main()
