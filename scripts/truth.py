#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
truth.py — 事实真源表管理（polaris-memory-guard 的地基）

真源表是一个 TSV 文件，每行一条原子事实：
  topic \t claim \t source \t authority \t verified \t status \t note

authority 权威度：A=发布机关官网原文 / B=公司正式发文或正式成果 / C=本人确认 / D=AI检索或内容农场（禁作来源）
status：active / stale / conflict / retired

子命令：
  init                        建表（含首批高风险事实）
  add   --topic T --claim C --source S --authority A|C|B --date YYYY-MM-DD [--note N]
  get   --topic T             精确查主题
  scan  --keyword K           模糊扫描主题/断言，供写入前门禁调用
  all                         列出全部
  stale [--days N]            列过期事实（默认 90 天）
  retire --topic T            退役某条（不删除，标 retired 留痕）
  check                       全表健康自检

默认路径：.workguard\\truth.tsv
可用 --truth 覆盖（测试时用）。
"""
import argparse
import csv
import datetime
import os
import re
import sys

DEFAULT_TRUTH = r".workguard\truth.tsv"
FIELDS = ["topic", "claim", "source", "authority", "verified", "status", "note"]
VALID_AUTHORITY = {"A", "B", "C", "D"}
AUTHORITY_RANK = {"A": 4, "B": 3, "C": 2, "D": 0}

# 示例种子：只放可公开的通用事实，用于演示 init 后的表结构。
# 真实使用者请在 init 后按自己的权威来源 add 事实，不要照抄示例。
SEED = [
    ("示例_项目截止日期", "2026-12-31（示意值，非真实事实）", "示例数据", "C", "2026-12-04", "active",
     "演示用占位事实；请替换为你自己的权威来源"),
]


def ensure_dir(path):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)


def load(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", fieldnames=FIELDS)
        rows = [r for r in reader if r.get("topic") != "topic"]
    return rows


def save(path, rows):
    ensure_dir(path)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, delimiter="\t")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def cmd_init(args):
    if os.path.exists(args.truth) and not args.force:
        print("ALREADY_EXISTS: %s (add --force to reseed)" % args.truth)
        return 1
    save(args.truth, [dict(zip(FIELDS, s)) for s in SEED])
    print("INIT_OK: %s (%d facts)" % (args.truth, len(SEED)))
    return 0


def cmd_add(args):
    if args.authority not in VALID_AUTHORITY:
        print("ERROR: authority must be one of A/B/C/D")
        return 2
    if args.authority == "D":
        print("ERROR: authority D (AI检索/内容农场) 禁止写入真源表")
        return 2
    rows = load(args.truth)
    today = args.date or datetime.date.today().isoformat()
    hit = next((r for r in rows if r["topic"] == args.topic and r["status"] != "retired"), None)
    if hit:
        if hit["claim"] == args.claim:
            print("NOOP: 已存在相同事实")
            return 0
        old_rank = AUTHORITY_RANK.get(hit["authority"], 0)
        new_rank = AUTHORITY_RANK.get(args.authority, 0)
        if new_rank < old_rank:
            print("BLOCKED: 新来源权威度 %s < 现有 %s，禁止降级覆盖" % (args.authority, hit["authority"]))
            return 3
        hist = hit.get("note", "")
        hit.update(claim=args.claim, source=args.source, authority=args.authority,
                   verified=today, status="active",
                   note="[旧:%s|%s] %s" % (hit["claim"], hit["verified"], args.note or hist))
        save(args.truth, rows)
        print("UPDATE_OK: %s" % args.topic)
    else:
        rows.append(dict(topic=args.topic, claim=args.claim, source=args.source,
                         authority=args.authority, verified=today, status="active", note=args.note or ""))
        save(args.truth, rows)
        print("ADD_OK: %s" % args.topic)
    return 0


def cmd_get(args):
    rows = load(args.truth)
    hit = next((r for r in rows if r["topic"] == args.topic and r["status"] != "retired"), None)
    if not hit:
        print("NOT_FOUND: %s" % args.topic)
        return 1
    for k in FIELDS:
        print("%s: %s" % (k, hit[k]))
    return 0


def cmd_scan(args):
    rows = load(args.truth)
    kw = args.keyword.lower()
    hits = [r for r in rows if r["status"] != "retired" and
            (kw in r["topic"].lower() or kw in r["claim"].lower() or kw in r.get("note", "").lower())]
    if not hits:
        print("SCAN_NONE: 真源表无匹配 '%s'" % args.keyword)
        return 1
    for r in hits:
        print("[%s|%s] %s = %s  (源:%s, 核:%s)" %
              (r["authority"], r["status"], r["topic"], r["claim"], r["source"], r["verified"]))
    return 0


def cmd_all(args):
    rows = load(args.truth)
    if not rows:
        print("EMPTY: 真源表未初始化，先跑 init")
        return 1
    for r in rows:
        print("[%s|%s] %s = %s" % (r["authority"], r["status"], r["topic"], r["claim"]))
    print("--- %d rows (active=%d) ---" %
          (len(rows), sum(1 for r in rows if r["status"] == "active")))
    return 0


def cmd_stale(args):
    rows = load(args.truth)
    today = datetime.date.today()
    out = []
    for r in rows:
        if r["status"] != "active":
            continue
        try:
            d = datetime.date.fromisoformat(r["verified"])
        except ValueError:
            out.append((r["topic"], "INVALID_DATE"))
            continue
        if (today - d).days > args.days:
            out.append((r["topic"], "%d天未核" % (today - d).days))
    if not out:
        print("STALE_NONE: 无过期事实")
        return 0
    for t, why in out:
        print("STALE: %s (%s)" % (t, why))
    return 0


def cmd_retire(args):
    rows = load(args.truth)
    hit = next((r for r in rows if r["topic"] == args.topic), None)
    if not hit:
        print("NOT_FOUND: %s" % args.topic)
        return 1
    hit["status"] = "retired"
    save(args.truth, rows)
    print("RETIRE_OK: %s (留痕不删除)" % args.topic)
    return 0


def cmd_check(args):
    rows = load(args.truth)
    issues = []
    seen = {}
    for r in rows:
        if r["authority"] not in VALID_AUTHORITY:
            issues.append("%s: 非法权威度 %s" % (r["topic"], r["authority"]))
        if r["status"] == "active":
            if r["topic"] in seen:
                issues.append("%s: active 主题重复 (与 %s)" % (r["topic"], seen[r["topic"]]))
            seen[r["topic"]] = r["verified"]
            if r["authority"] == "D":
                issues.append("%s: D级来源不得为 active" % r["topic"])
            try:
                datetime.date.fromisoformat(r["verified"])
            except ValueError:
                issues.append("%s: verified 日期非法 %s" % (r["topic"], r["verified"]))
    if issues:
        for i in issues:
            print("ISSUE: " + i)
        print("HEALTH: FAIL (%d issues)" % len(issues))
        return 1
    print("HEALTH: OK (%d active)" % len(seen))
    return 0


def main():
    p = argparse.ArgumentParser(description="事实真源表管理")
    p.add_argument("--truth", default=DEFAULT_TRUTH, help="真源表路径")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init"); sp.add_argument("--force", action="store_true"); sp.set_defaults(fn=cmd_init)

    sp = sub.add_parser("add")
    sp.add_argument("--topic", required=True); sp.add_argument("--claim", required=True)
    sp.add_argument("--source", required=True); sp.add_argument("--authority", required=True)
    sp.add_argument("--date"); sp.add_argument("--note"); sp.set_defaults(fn=cmd_add)

    sp = sub.add_parser("get"); sp.add_argument("--topic", required=True); sp.set_defaults(fn=cmd_get)
    sp = sub.add_parser("scan"); sp.add_argument("--keyword", required=True); sp.set_defaults(fn=cmd_scan)
    sub.add_parser("all").set_defaults(fn=cmd_all)
    sp = sub.add_parser("stale"); sp.add_argument("--days", type=int, default=90); sp.set_defaults(fn=cmd_stale)
    sp = sub.add_parser("retire"); sp.add_argument("--topic", required=True); sp.set_defaults(fn=cmd_retire)
    sub.add_parser("check").set_defaults(fn=cmd_check)

    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
