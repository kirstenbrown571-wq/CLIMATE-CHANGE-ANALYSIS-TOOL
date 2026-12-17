"""One-time soil prefetch for all 47 counties:   python -m acsis.tools.prefetch_soil
Takes about 10 minutes (the SoilGrids fair-use limit is 5 calls per minute), can be stopped and resumed, and makes the app instant for soil."""
import sys
import time

from acsis.data import geo, soilgrids


def main() -> int:
    c = geo.counties()
    pts = [(r.county, float(r.lat), float(r.lon)) for r in c.itertuples()]
    todo = sum(not soilgrids.is_precomputed(la, lo) for _, la, lo in pts)
    print(f"{len(pts) - todo} of {len(pts)} counties already stored; fetching {todo} more (about {todo * soilgrids.SPACING_S / 60:.0f} minutes).")
    t0 = time.time()

    def show(n, total, name):
        print(f"[{n:2d}/{total}] {name:16s} {time.time() - t0:5.0f}s elapsed", flush=True)

    r = soilgrids.prefetch(pts, show)
    print(f"Done: {r['done']} fetched, {r['skipped']} already stored, {len(r['failed'])} failed.")
    for name, msg in r["failed"]:
        print(f"  failed {name}: {msg}")
    if r["failed"]:
        print("Run the command again to retry the failed counties.")
    return 1 if r["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
