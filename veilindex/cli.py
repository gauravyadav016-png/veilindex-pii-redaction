"""Command line: python -m veilindex.cli <command>"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sh(*parts: str) -> None:
    print("+", " ".join(parts), flush=True)
    subprocess.run([sys.executable, "-W", "ignore", *parts], cwd=ROOT, check=True)


def sanitise(a):
    """Detect and replace without a human review. Prints clean text only, plus counts on stderr."""
    from .audit import report
    from .detect import RegexDetector
    from .gate import Gate
    from .ingest import IngestError
    p = Path(a.file)
    g = Gate(strategy=a.strategy)
    try:
        d = g.ingest(p.read_bytes(), p.name)
    except IngestError as e:
        sys.exit(f"Not accepted: {e}")
    clean = g.preview(d)
    r = report(d.raw, d.spans, clean, [RegexDetector(), g.detector])
    print(clean)
    print(f"\n{r['detected']} details replaced, {len(r['residual'])} possible misses flagged. "
          "This output has NOT been reviewed by a person.", file=sys.stderr)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="veilindex", description="Local privacy gateway for document retrieval")
    sub = ap.add_subparsers(required=True)

    def cmd(name, fn, text):
        p = sub.add_parser(name, help=text)
        p.set_defaults(fn=fn)
        return p
    cmd("setup", lambda _: sh("scripts/download_models.py"), "download the models (needs internet)")
    cmd("app", lambda _: sh("-m", "streamlit", "run", "app.py"), "open the dashboard")
    p = cmd("sanitise", sanitise, "print a clean copy of one local file")
    p.add_argument("file")
    p.add_argument("--strategy", default="mask", choices=["alias", "mask", "typed", "context"])
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    a.fn(a)


if __name__ == "__main__":
    main()
