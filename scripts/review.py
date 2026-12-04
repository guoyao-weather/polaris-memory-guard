#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
review.py — 收工复盘（AAR 四问 + PDCA + 三道闸自检）

落点：.workguard\\reviews\\YYYY-MM-DD.md（append-only，同日追加）

子命令：
  aar      --task T --expected E --actual A --why W --next N [--keep K]
           记录一条 AAR（美军四问：预期/实际/差距原因/下次怎么做）
  close    --task T --decision D --owner O
           记录一条裁决（用于冲突结案，回答"谁在何时定了什么"）
  daily                          打印当日复盘清单（收工前 self-check）
  weekly                         生成周回顾模板（合并 GTD + PDCA + AAR）
  history  [--days N]            列出近期复盘条目摘要

设计原则：复盘只留结论句，不放过程日志（SOUL 铁律 14）。
"""
import argparse
import datetime
import os
import sys

GUARD_DIR = r".workguard"
REVIEW_DIR = os.path.join(GUARD_DIR, "reviews")


def today_path(base=None):
    d = base or REVIEW_DIR
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, datetime.date.today().isoformat() + ".md")


def append(text, base=None):
    p = today_path(base)
    exists = os.path.exists(p)
    with open(p, "a", encoding="utf-8") as f:
        if not exists:
            f.write("# 复盘 · %s\n\n" % datetime.date.today().isoformat())
        f.write(text)
    return p


def cmd_aar(args):
    ts = datetime.datetime.now().strftime("%H:%M")
    body = """
## %s AAR · %s
- 预期：%s
- 实际：%s
- 差距原因：%s
- 下次怎么做：%s
%s
""" % (ts, args.task, args.expected, args.actual, args.why, args.next,
       ("- 保留：%s" % args.keep) if args.keep else "")
    p = append(body, getattr(args, "review_dir", None))
    print("AAR_LOGGED: " + p)
    return 0


def cmd_close(args):
    ts = datetime.datetime.now().strftime("%H:%M")
    body = """
## %s 裁决 · %s
- 结论：%s
- 裁决人：%s
- 来源/依据：已人工确认
""" % (ts, args.task, args.decision, args.owner)
    p = append(body, getattr(args, "review_dir", None))
    print("DECISION_LOGGED: " + p)
    return 0


def cmd_daily(args):
    print("=== 收工自检（3 分钟）===")
    print("1. 今天生成/改写的文件，是否都过了 gate.py check？")
    print("2. 有没有 CONFLICT 卡片还没裁决？（看 .workguard/conflicts/）")
    print("3. 写进真源表了吗？（UPDATE/ADD 的 claim 要同步）")
    print("4. 有没有新增成果没入成果库索引？")
    print("5. 日志写了当前会话目录 + 主线目录两份吗？")
    print("6. 今天最值得记的一条教训是什么？（review.py aar）")
    return 0


def cmd_weekly(args):
    print("=== 周回顾模板（GTD 收集→处理→组织→回顾 / PDCA / AAR）===")
    print("\n[P] 计划回顾")
    print("  本周目标？哪些达成、哪些没达成？没达成是计划问题还是执行问题？")
    print("\n[D] 执行核对")
    print("  board.py review 输出贴这里；doing 是否超 WIP=3？")
    print("\n[C] 检查（三道闸 + 对账）")
    print("  过期闸：truth.py stale --days 90")
    print("  冲突闸：conflicts/ 待裁决清单")
    print("  越权闸：本周有无 D 级来源试图写入？")
    print("  对账：成果库索引/统计数/磁盘；定期回顾报告上期销项")
    print("\n[A] 处理（下周期动作）")
    print("  停止做什么 / 开始做什么 / 继续做什么（各 ≤2 条，写进看板）")
    print("\n[AAR] 本周最重要一件事")
    print("  预期 / 实际 / 差距原因 / 下次怎么做")
    return 0


def cmd_history(args):
    base = getattr(args, "review_dir", None) or REVIEW_DIR
    if not os.path.isdir(base):
        print("EMPTY: 无复盘记录")
        return 0
    cutoff = datetime.date.today() - datetime.timedelta(days=args.days)
    found = 0
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".md"):
            continue
        try:
            d = datetime.date.fromisoformat(fn[:-3])
        except ValueError:
            continue
        if d < cutoff:
            continue
        with open(os.path.join(base, fn), "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("## "):
                    print("%s %s" % (d, line.strip()))
                    found += 1
    if not found:
        print("NONE: 近 %d 天无复盘条目" % args.days)
    return 0


def main():
    p = argparse.ArgumentParser(description="收工复盘 AAR/PDCA")
    p.add_argument("--review-dir", help="复盘记录目录（测试隔离用，默认 .workguard/reviews）")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("aar")
    for k in ("task", "expected", "actual", "why", "next"):
        sp.add_argument("--" + k, required=True)
    sp.add_argument("--keep"); sp.set_defaults(fn=cmd_aar)
    sp = sub.add_parser("close")
    sp.add_argument("--task", required=True); sp.add_argument("--decision", required=True)
    sp.add_argument("--owner", required=True); sp.set_defaults(fn=cmd_close)
    sub.add_parser("daily").set_defaults(fn=cmd_daily)
    sub.add_parser("weekly").set_defaults(fn=cmd_weekly)
    sp = sub.add_parser("history"); sp.add_argument("--days", type=int, default=14); sp.set_defaults(fn=cmd_history)
    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
