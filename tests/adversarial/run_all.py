#!/usr/bin/env python3
"""Run the three adversarial suites against the bundle in this repo.

  python tests/adversarial/run_all.py [--root DIR]

They are independent of tests/run_eval.py: they do not use the author's cases, they build their own
documents under the system temp directory and only read the scripts in submission/scripts.
Exit code 0 = every check behaved as expected.

  suite_meaning_and_build.py   no-op fidelity, edit locality, determinism, contract-field fuzz,
                               accept/non-waivable matrix, benign-rewrite false-positive hunt,
                               meaning-change matrix, 3000-sentence scale, CLI/path robustness,
                               LaTeX + DOCX fidelity, integrity/boundary wiring, multi-document,
                               segment offsets
  suite_edits_and_encodings.py duplicate sentences, edit edge cases, encoding matrix (UTF-8 BOM,
                               UTF-16, GB18030, CP1252, CRLF, lone CR), pathological inputs,
                               contract shapes, termbase formats, mode/genre detection,
                               change-log completeness, document-level accept, CRLF editing
  suite_translation_and_status.py  translation mode end to end, multi-document edits, status
                               semantics, fact-map consistency, incremental rebuild, section filter
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = ["suite_meaning_and_build.py", "suite_edits_and_encodings.py", "suite_translation_and_status.py"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", help="bundle root to test (default: the one this file sits in)")
    a = ap.parse_args()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if a.root:
        env["ADV_ROOT"] = os.path.abspath(a.root)
    t0 = time.time()
    failed = []
    for s in SUITES:
        print(f"\n===== {s} =====")
        r = subprocess.run([sys.executable, os.path.join(HERE, s)], env=env)
        if r.returncode != 0:
            failed.append(s)
    print(f"\n===== {len(SUITES) - len(failed)}/{len(SUITES)} suites green in {round(time.time() - t0, 1)}s =====")
    for s in failed:
        print("  failed: " + s)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
