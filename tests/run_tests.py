#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""冒烟测试：验证五个脚本在隔离目录里能跑通，且不依赖任何个人数据。"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
PY = sys.executable


def run(args):
    p = subprocess.run([PY] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main():
    with tempfile.TemporaryDirectory() as t:
        truth = os.path.join(t, "truth.tsv")
        gd = os.path.join(t, "guard")
        board = os.path.join(t, "board.tsv")
        reviews = os.path.join(t, "reviews")
        ev = os.path.join(t, "evolve")
        skills = os.path.join(t, "skills", "demo-skill", "references")
        os.makedirs(skills, exist_ok=True)

        checks = [
            ("truth init", [SCRIPTS + "/truth.py", "--truth", truth, "init"]),
            ("truth check", [SCRIPTS + "/truth.py", "--truth", truth, "check"]),
            ("board init", [SCRIPTS + "/board.py", "--board", board, "init"]),
            ("board add", [SCRIPTS + "/board.py", "--board", board, "add", "--title", "冒烟测试", "--next", "推进"]),
            ("review aar", [SCRIPTS + "/review.py", "--review-dir", reviews, "aar", "--task", "T", "--expected", "E", "--actual", "A", "--why", "W", "--next", "N"]),
            ("evolve init", [SCRIPTS + "/evolve.py", "--evolve-dir", ev, "--skills-dir", os.path.join(t, "skills"), "init"]),
            ("evolve capture", [SCRIPTS + "/evolve.py", "--evolve-dir", ev, "--skills-dir", os.path.join(t, "skills"), "capture", "--input", os.path.join(ROOT, "examples", "capture.json")]),
            ("evolve distill", [SCRIPTS + "/evolve.py", "--evolve-dir", ev, "--skills-dir", os.path.join(t, "skills"), "distill"]),
            ("evolve audit", [SCRIPTS + "/evolve.py", "--evolve-dir", ev, "--skills-dir", os.path.join(t, "skills"), "audit"]),
        ]
        failed = []
        for name, args in checks:
            rc, out = run(args)
            ok = rc == 0
            print(("[PASS] " if ok else "[FAIL] ") + name)
            if not ok:
                print(out.strip()[:300])
                failed.append(name)

        print("\n%d/%d passed" % (len(checks) - len(failed), len(checks)))
        return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
