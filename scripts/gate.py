#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gate.py — 写入前门禁（polaris-memory-guard 核心）

把"生成/改写文件"变成受控变更事务：先读再写，CRUD 判定，不静默覆盖。

子命令：
  check  --contract F.json   只检查，出许可单（ALLOW/BLOCK/NEED_HUMAN），不改任何文件
  arm    --contract F.json   检查通过后记录基线哈希 + 建时间戳备份，进入受控写入
  verify --contract F.json   写完后验收：文件确已变化 + 关键串存在 + 提示真源表同步
  card   --contract F.json --topic T --old O --new N --source S
                             生成冲突卡片到 .workguard/conflicts/，等人工裁决

变更契约 JSON（用文件传，不从命令行传 JSON —— 避开 PowerShell 剥双引号的坑）：
{
  "task": "更新手册6.3插筋偏差",
  "allowed_paths": ["./01_测量与房建技术\\实战手册.docx"],
  "forbidden_paths": ["./00_成果索引.html"],
  "non_goals": ["不改规范年号"],
  "claims": [
    {"topic":"插筋位置允许偏差","claim":"5mm（GB 50204-2015 表4.2.9）",
     "source":"GB 50204-2015 表4.2.9","authority":"A"}
  ],
  "must_contain": ["5mm"],
  "must_not_contain": ["±10mm"]
}

退出码：0=放行 1=阻断 2=用法/文件错误 3=需人工裁决
"""
import argparse
import datetime
import difflib
import hashlib
import json
import os
import re
import shutil
import sys

DEFAULT_TRUTH = r".workguard\truth.tsv"
GUARD_DIR = r".workguard"
RANK = {"A": 4, "B": 3, "C": 2, "D": 0}


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_truth(path):
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, "r", encoding="utf-8") as f:
        header = f.readline()
        for line in f:
            parts = line.rstrip("\n").split("\t")
            parts += [""] * (7 - len(parts))
            if parts[5] == "retired":
                continue
            out[parts[0]] = dict(topic=parts[0], claim=parts[1], source=parts[2],
                                 authority=parts[3], verified=parts[4], status=parts[5], note=parts[6])
    return out


def load_contract(path):
    with open(path, "r", encoding="utf-8") as f:
        c = json.load(f)
    for key in ("task", "allowed_paths", "claims"):
        if key not in c:
            raise ValueError("契约缺字段: " + key)
    return c


def topic_anchors(s):
    """提取强锚点：规范编号/证号/年份数字（GB50204、B0823...）"""
    return set(re.findall(r"[A-Za-z]+\d+|\d{6,}", s.upper()))


def similar_topic(topic, truth, threshold=0.5):
    """精确匹配不到时找近似主题，防'换个说法就绕过门禁'。
    两级：① 强锚点（规范编号/证号）相同直接命中；② 字符序列相似度。"""
    import difflib as _d
    ta = topic_anchors(topic)
    if ta:
        for t in truth:
            if ta & topic_anchors(t):
                return (t, 1.0)
    best = None
    for t in truth:
        ratio = _d.SequenceMatcher(None, topic, t).ratio()
        if ratio >= threshold and (best is None or ratio > best[1]):
            best = (t, ratio)
    return best


def judge_claim(cl, truth):
    """返回 (verdict, detail)。verdict: ADD/NOOP/UPDATE/CONFLICT/BLOCK"""
    topic = cl.get("topic", "")
    claim = cl.get("claim", "")
    auth = cl.get("authority", "D")
    if auth == "D":
        return "BLOCK", "来源权威度 D（AI检索/内容农场）禁止作为写入依据"
    old = truth.get(topic)
    if not old:
        sim = similar_topic(topic, truth)
        if sim:
            near_topic, ratio = sim
            if truth[near_topic]["claim"] == claim:
                return "NOOP", ("topic 写法不同（'%s'≈'%s'）但 claim 与真源一致，"
                                "无需登记；建议统一用真源 topic 名" % (topic, near_topic))
            return "CONFLICT", ("疑似同一主题换名：'%s' ≈ 真源'%s'（相似度%.0f%%），"
                                "且 claim 与真源不同，须人工确认；确认不同请用更明确的 topic" %
                                (topic, near_topic, ratio * 100))
        return "ADD", "真源表无此主题，写入后须登记"
    if old["claim"] == claim:
        return "NOOP", "与真源一致，无需改写"
    old_rank = RANK.get(old["authority"], 0)
    new_rank = RANK.get(auth, 0)
    if new_rank < old_rank:
        return "BLOCK", "降级覆盖：新来源%s < 真源%s" % (auth, old["authority"])
    if new_rank > old_rank:
        return "UPDATE", "权威升级 %s→%s，允许覆盖但须留痕并同步真源表" % (old["authority"], auth)
    return "CONFLICT", "同级异值：真源[%s] vs 新值[%s]，须人工裁决" % (old["claim"], claim)


def check_scope(c):
    issues = []
    forbidden = c.get("forbidden_paths", [])
    allowed = c.get("allowed_paths", [])
    for p in allowed:
        if p in forbidden:
            issues.append("路径同时在 allowed 与 forbidden: " + p)
        if not os.path.exists(p):
            issues.append("目标文件不存在（新建文件请标记 is_new）: " + p)
    return issues


def do_check(args, quiet=False):
    c = load_contract(args.contract)
    truth = load_truth(args.truth)
    verdicts = []
    for cl in c["claims"]:
        v, d = judge_claim(cl, truth)
        verdicts.append((v, cl.get("topic", "?"), d))
    scope = check_scope(c)
    blocked = [v for v in verdicts if v[0] == "BLOCK"]
    conflicts = [v for v in verdicts if v[0] == "CONFLICT"]
    overall = "BLOCK" if (blocked or scope or conflicts) else "ALLOW"
    if not quiet:
        print("=== 写入前门禁 · 许可单 ===")
        print("任务: %s" % c["task"])
        print("目标: %s" % ("; ".join(c["allowed_paths"])))
        for v, t, d in verdicts:
            print("  [%s] %s — %s" % (v, t, d))
        for s in scope:
            print("  [SCOPE] " + s)
        if c.get("non_goals"):
            print("  非目标: %s" % "; ".join(c["non_goals"]))
        print("判定: %s" % overall)
        if overall == "BLOCK":
            print("动作: 停止写入。冲突用 card 子命令出卡片，等人工裁决；"
                  "权威升级用 truth.py add 同步真源后再来。")
    return overall, c, verdicts


def guard_dir(args):
    return getattr(args, "guard_dir", None) or GUARD_DIR


def do_arm(args):
    overall, c, _ = do_check(args, quiet=True)
    if overall != "ALLOW":
        print("ARM_DENIED: 门禁未放行，不建备份不记基线")
        return 1
    gd = guard_dir(args)
    os.makedirs(gd, exist_ok=True)
    bdir = os.path.join(gd, "baseline")
    os.makedirs(bdir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_task = "".join(x for x in c["task"] if x.isalnum() or x in "-_")[:40] or "task"
    rec = {"task": c["task"], "armed_at": stamp, "contract": os.path.abspath(args.contract), "files": {}}
    for p in c["allowed_paths"]:
        if os.path.exists(p):
            backup = p + ".bak-" + stamp
            shutil.copy2(p, backup)
            rec["files"][p] = {"sha_before": sha(p), "backup": backup}
            print("ARMED: %s -> %s" % (p, backup))
        else:
            rec["files"][p] = {"sha_before": None, "backup": None, "is_new": True}
            print("ARMED_NEW: %s (无旧版可备份)" % p)
    out = os.path.join(bdir, safe_task + "-" + stamp + ".json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    print("BASELINE: %s" % out)
    print("提示: 写完后跑 verify --contract %s --baseline %s" % (args.contract, out))
    return 0


def do_verify(args):
    if not args.baseline:
        bdir = os.path.join(guard_dir(args), "baseline")
        cands = sorted([os.path.join(bdir, x) for x in os.listdir(bdir) if x.endswith(".json")]) if os.path.isdir(bdir) else []
        if not cands:
            print("ERROR: 无基线记录，请指定 --baseline")
            return 2
        args.baseline = cands[-1]
    with open(args.baseline, "r", encoding="utf-8") as f:
        rec = json.load(f)
    c = load_contract(args.contract)
    issues = []
    for p, meta in rec["files"].items():
        if not os.path.exists(p):
            issues.append("文件丢失: " + p)
            continue
        after = sha(p)
        if meta.get("sha_before") == after:
            issues.append("文件未变化（可能漏写）: " + p)
    text_all = ""
    for p in c["allowed_paths"]:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8", errors="ignore") as f:
                text_all += f.read()
    for s in c.get("must_contain", []):
        if s not in text_all:
            issues.append("缺少必需串: " + s)
    for s in c.get("must_not_contain", []):
        if s in text_all:
            issues.append("残留禁串: " + s)
    if issues:
        for i in issues:
            print("VERIFY_FAIL: " + i)
        print("动作: 回滚用备份 %s" % ", ".join(m["backup"] or "-" for m in rec["files"].values()))
        return 1
    print("VERIFY_OK: 文件已变化且关键串校验通过")
    print("下一步: 用 truth.py add 把 UPDATE/ADD 的 claim 同步进真源表，保持单一真源")
    return 0


def do_card(args):
    c = load_contract(args.contract)
    gd = guard_dir(args)
    os.makedirs(os.path.join(gd, "conflicts"), exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_task = "".join(x for x in c["task"] if x.isalnum() or x in "-_")[:30] or "task"
    path = os.path.join(gd, "conflicts", "%s-%s-%s.md" % (stamp, safe_task, args.topic[:20]))
    body = """# 冲突卡片 · %s

- 任务：%s
- 主题：%s
- 生成时间：%s

| 项 | 内容 |
|---|---|
| 真源（旧） | %s |
| 拟写（新） | %s |
| 新值来源 | %s |

## 裁决（人工填）
- [ ] 采用新值 → 需确认新来源权威度，跑 `truth.py add` 同步真源
- [ ] 维持旧值 → 按真源改写文件，本卡片归档
- [ ] 两者并存 → 说明适用条件，真源表加 note 区分

裁决结论：__________  日期：__________
""" % (args.topic, c["task"], args.topic,
       datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
       args.old, args.new, args.source)
    with open(path, "w", encoding="utf-8") as f:
        f.write(body)
    print("CARD: " + path)
    return 0


def main():
    p = argparse.ArgumentParser(description="写入前门禁")
    p.add_argument("--truth", default=DEFAULT_TRUTH)
    p.add_argument("--guard-dir", help="治理数据目录（测试隔离用，默认 .workguard）")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("check"); sp.add_argument("--contract", required=True); sp.set_defaults(fn=lambda a: (do_check(a)[0] == "BLOCK" and 1 or 0))
    sp = sub.add_parser("arm"); sp.add_argument("--contract", required=True); sp.set_defaults(fn=do_arm)
    sp = sub.add_parser("verify"); sp.add_argument("--contract", required=True); sp.add_argument("--baseline"); sp.set_defaults(fn=do_verify)
    sp = sub.add_parser("card")
    sp.add_argument("--contract", required=True); sp.add_argument("--topic", required=True)
    sp.add_argument("--old", required=True); sp.add_argument("--new", required=True)
    sp.add_argument("--source", required=True); sp.set_defaults(fn=do_card)
    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
