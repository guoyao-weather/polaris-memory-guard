#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
board.py — 工作看板（WIP≤3，GTD 收集/执行 + 个人看板在制品限制）

看板是 TSV：.workguard\\board.tsv
  id \t title \t next \t state \t priority \t created \t note
state: todo / doing / done / blocked（doing 最多 3 条，超出拒绝）

子命令：
  init
  add    --title T --next N [--priority high|mid|low] [--note X]
  start  --id ID        todo→doing（WIP≤3 校验）
  block  --id ID --reason R
  unblock --id ID
  done   --id ID        doing→done
  list   [--state S]
  purge-done            清掉已完成（留档到 board_archive.tsv）
  review                 生成 GTD 周回顾输入清单

默认看板 .workguard\\board.tsv，可用 --board 覆盖。
"""
import argparse
import csv
import datetime
import os
import sys

DEFAULT_BOARD = r".workguard\board.tsv"
FIELDS = ["id", "title", "next", "state", "priority", "created", "note"]
VALID_STATE = {"todo", "doing", "done", "blocked"}
WIP_LIMIT = 3


def ensure_dir(p):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)


def load(p):
    if not os.path.exists(p):
        return []
    with open(p, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", fieldnames=FIELDS)
        return [r for r in reader if r.get("id") != "id"]


def save(p, rows):
    ensure_dir(p)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, delimiter="\t")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def find(rows, tid):
    return next((r for r in rows if r["id"] == tid), None)


def cmd_init(args):
    if os.path.exists(args.board) and not args.force:
        print("ALREADY_EXISTS: " + args.board)
        return 1
    save(args.board, [])
    print("INIT_OK: %s (WIP_LIMIT=%d)" % (args.board, WIP_LIMIT))
    return 0


def cmd_add(args):
    rows = load(args.board)
    n = len(rows) + 1
    tid = "%03d" % n
    while find(rows, tid):
        n += 1
        tid = "%03d" % n
    rows.append(dict(id=tid, title=args.title, next=args.next, state="todo",
                     priority=args.priority or "mid", created=datetime.date.today().isoformat(),
                     note=args.note or ""))
    save(args.board, rows)
    print("ADD_OK: #%s %s" % (tid, args.title))
    return 0


def cmd_start(args):
    rows = load(args.board)
    r = find(rows, args.id)
    if not r:
        print("NOT_FOUND: " + args.id); return 1
    doing = sum(1 for x in rows if x["state"] == "doing")
    if doing >= WIP_LIMIT:
        print("WIP_BLOCK: 已有 %d 条 doing（上限 %d），先 done 一条再开新坑" % (doing, WIP_LIMIT))
        print("当前 doing: " + ", ".join(x["id"] + " " + x["title"] for x in rows if x["state"] == "doing"))
        return 3
    r["state"] = "doing"
    save(args.board, rows)
    print("START_OK: #%s %s" % (args.id, r["title"]))
    return 0


def cmd_block(args):
    rows = load(args.board)
    r = find(rows, args.id)
    if not r:
        print("NOT_FOUND: " + args.id); return 1
    r["state"] = "blocked"
    r["note"] = "BLOCKED: " + args.reason + (" | " + r["note"] if r.get("note") else "")
    save(args.board, rows)
    print("BLOCK_OK: #%s" % args.id)
    return 0


def cmd_unblock(args):
    rows = load(args.board)
    r = find(rows, args.id)
    if not r:
        print("NOT_FOUND: " + args.id); return 1
    r["state"] = "todo"
    save(args.board, rows)
    print("UNBLOCK_OK: #%s → todo" % args.id)
    return 0


def cmd_done(args):
    rows = load(args.board)
    r = find(rows, args.id)
    if not r:
        print("NOT_FOUND: " + args.id); return 1
    r["state"] = "done"
    save(args.board, rows)
    print("DONE_OK: #%s %s (doing 余 %d)" %
          (args.id, r["title"], sum(1 for x in rows if x["state"] == "doing")))
    return 0


def cmd_list(args):
    rows = load(args.board)
    if args.state:
        rows = [r for r in rows if r["state"] == args.state]
    if not rows:
        print("EMPTY: 看板无条目" + ("（state=%s）" % args.state if args.state else ""))
        return 0
    icon = {"todo": " ", "doing": ">", "done": "x", "blocked": "!"}
    for r in sorted(rows, key=lambda x: (x["state"], x["priority"], x["id"])):
        print("%s #%s [%s/%s] %s → 下一步: %s" %
              (icon.get(r["state"], "?"), r["id"], r["state"], r["priority"], r["title"], r["next"]))
    doing = sum(1 for x in load(args.board) if x["state"] == "doing")
    print("--- doing %d/%d ---" % (doing, WIP_LIMIT))
    return 0


def cmd_purge(args):
    rows = load(args.board)
    done = [r for r in rows if r["state"] == "done"]
    if not done:
        print("NONE: 无已完成条目")
        return 0
    arch = args.board.replace(".tsv", "_archive.tsv")
    old = load(arch)
    save(arch, old + done)
    save(args.board, [r for r in rows if r["state"] != "done"])
    print("PURGE_OK: %d 条已移入 %s" % (len(done), arch))
    return 0


def cmd_review(args):
    rows = load(args.board)
    print("=== GTD 周回顾输入 ===")
    print("收集：本周新增 %d 条" % sum(1 for r in rows if r["created"] >=
                                    (datetime.date.today() - datetime.timedelta(days=7)).isoformat()))
    for state, label in (("doing", "进行中（WIP）"), ("blocked", "阻塞（需决策/求助）"),
                         ("todo", "待办（下周候选）")):
        grp = [r for r in rows if r["state"] == state]
        print("\n%s（%d）" % (label, len(grp)))
        for r in grp:
            print("  #%s %s → %s" % (r["id"], r["title"], r["next"]))
    print("\n处理提问：哪些该删/该委派/该降级？阻塞项谁来解决？")
    return 0


def main():
    p = argparse.ArgumentParser(description="工作看板 WIP≤3")
    p.add_argument("--board", default=DEFAULT_BOARD)
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("init"); sp.add_argument("--force", action="store_true"); sp.set_defaults(fn=cmd_init)
    sp = sub.add_parser("add")
    sp.add_argument("--title", required=True); sp.add_argument("--next", required=True)
    sp.add_argument("--priority", choices=["high", "mid", "low"]); sp.add_argument("--note")
    sp.set_defaults(fn=cmd_add)
    sp = sub.add_parser("start"); sp.add_argument("--id", required=True); sp.set_defaults(fn=cmd_start)
    sp = sub.add_parser("block"); sp.add_argument("--id", required=True); sp.add_argument("--reason", required=True); sp.set_defaults(fn=cmd_block)
    sp = sub.add_parser("unblock"); sp.add_argument("--id", required=True); sp.set_defaults(fn=cmd_unblock)
    sp = sub.add_parser("done"); sp.add_argument("--id", required=True); sp.set_defaults(fn=cmd_done)
    sp = sub.add_parser("list"); sp.add_argument("--state", choices=list(VALID_STATE)); sp.set_defaults(fn=cmd_list)
    sub.add_parser("purge-done").set_defaults(fn=cmd_purge)
    sub.add_parser("review").set_defaults(fn=cmd_review)
    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
