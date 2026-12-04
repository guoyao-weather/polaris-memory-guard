#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Agent·日常进化引擎 (evolve.py)

把用户日常说的习惯/规则/偏好/纠正/事实，自动收集、提炼、沉淀；
并对技能库做冗余体检。

数据源 = 日常原话与本地文件，不是网上更新。

治理边界（基于分层治理哲学）：
  P0 自动   capture / distill / audit / apply(仅技能参考文件沉淀)
  P1 只累积 SOUL/USER/MEMORY 核心层修改候选，等人工裁决
  P2 人工   技能合并/归档/删除、身份铁律新增

所有数据落 .workguard\\evolve\\，不入成果库索引。
"""
from __future__ import annotations
import argparse
import datetime
import difflib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

EVOLVE_DEFAULT = r".workguard\evolve"
SKILLS_DEFAULT = os.path.join(os.path.expanduser("~"), ".workbuddy", "skills")
PERSONAL_DEFAULT = os.path.join(
    os.path.expanduser("~"), ".workbuddy",
    "user-9c7f4c6b-1b75-41fa-8b08-06f71e83c601-personal",
)

# 来源可信度（与 polaris-memory-guard 同口径）
AUTH_OK = {"用户", "用户本人", "本人", "A"}
AUTH_FILE = {"文件", "成果库", "公司库", "B"}
AUTH_BAN = {"AI", "AI检索", "内容农场", "D", "网络", "搜索"}

KIND_RULES = [
    ("correction", ["不对", "错了", "应该是", "搞错", "记错", "不是这样", "纠正", "推翻", "作废", "改成"]),
    ("rule", ["必须", "禁止", "不要", "不许", "不能", "一律", "严禁", "以后都", "每次都要"]),
    ("habit", ["习惯", "每次都", "总是", "我一般", "我通常", "向来", "平时都"]),
    ("preference", ["喜欢", "偏好", "倾向于", "宁可", "更喜欢", "我希望", "最好"]),
    ("procedure", ["命令", "脚本", "路径", "步骤", "先跑", "执行", "python", "--"]),
    ("fact", ["年号", "规范", "编号", "证号", "日期", "万/年", "元/年"]),
]


# ---------- 基础工具 ----------

def now_iso():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def today():
    return datetime.date.today().isoformat()


def atomic_write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def append_jsonl(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def backup(path):
    """改前备份，返回备份路径。不删原件。"""
    if not os.path.exists(path):
        return None
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak = path + ".bak-" + stamp
    shutil.copy2(path, bak)
    return bak


def norm_text(s):
    return re.sub(r"[\s，。；、：,.;:/\\（）()\[\]【】\"'“”‘’]", "", s or "").lower()


def similarity(a, b):
    return difflib.SequenceMatcher(None, norm_text(a), norm_text(b)).ratio()


def infer_kind(text):
    """按中文关键词规则判类型，不依赖网络/模型。"""
    for kind, words in KIND_RULES:
        if any(w in text for w in words):
            return kind
    return "note"


def auth_of(speaker):
    s = (speaker or "").strip()
    if s in AUTH_OK:
        return "A"
    if s in AUTH_FILE:
        return "B"
    if s in AUTH_BAN:
        return "D"
    return "C"


# ---------- 目录与基线 ----------

def paths(ev):
    return {
        "inbox": os.path.join(ev, "inbox.jsonl"),
        "evolved": os.path.join(ev, "evolved.jsonl"),
        "applied": os.path.join(ev, "applied-log.jsonl"),
        "candidates": os.path.join(ev, "candidates"),
        "reports": os.path.join(ev, "reports"),
        "snapshots": os.path.join(ev, "snapshots"),
    }


def ensure(ev):
    p = paths(ev)
    for k in ("candidates", "reports", "snapshots"):
        os.makedirs(p[k], exist_ok=True)
    for k in ("inbox", "evolved", "applied"):
        if not os.path.exists(p[k]):
            atomic_write(p[k], "")
    return p


def baseline_texts(ev, skills_dir=None):
    """去重基线 = 规则文件 + 技能正文 + 已捕获 + 已沉淀。

    技能正文必须纳入：否则"技能里已写明的规矩"会被重复捕获，
    后续 distill 又生成候选，造成技能库自我膨胀。
    """
    texts = []
    for name in ("SOUL.md", "USER.md", "MEMORY.md", "IDENTITY.md"):
        fp = os.path.join(PERSONAL_DEFAULT, name)
        if os.path.exists(fp):
            with open(fp, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if len(s) >= 8 and not s.startswith(("#", "---", "|")):
                        texts.append(s)
    sd = skills_dir or SKILLS_DEFAULT
    if os.path.isdir(sd):
        for name in os.listdir(sd):
            fp = os.path.join(sd, name, "SKILL.md")
            if not os.path.isfile(fp):
                continue
            with open(fp, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if len(s) >= 8 and not s.startswith(("#", "---", "|")):
                        texts.append(s)
    p = paths(ev)
    for item in load_jsonl(p["inbox"]) + load_jsonl(p["evolved"]):
        if item.get("text"):
            texts.append(item["text"])
    return texts


def find_duplicate(text, texts, threshold=0.82):
    """整句相似 或 子句覆盖 → 判重复。

    只用整句相似会漏报：同一规矩常分散写在规则/技能的多行里
    （如"合并/归档/改名/删除永远人工裁决" + "自动侧只做检测+建议清单累积"）。
    子句覆盖：输入按标点切分，多数子句能在基线找到高相似即判重复。
    """
    t = norm_text(text)
    if len(t) < 6:
        return None
    best = None
    for old in texts:
        r = similarity(t, old)
        if r >= threshold and (best is None or r > best[1]):
            best = (old, r)
    if best:
        return best

    clauses = [c.strip() for c in re.split(r"[，。；、：,;]", text) if len(norm_text(c)) >= 4]
    if len(clauses) < 2:
        return None
    hits, best_ref, best_r = 0, "", 0.0
    for c in clauses:
        found = None
        for old in texts:
            r = similarity(c, old)
            if r >= 0.72 and (found is None or r > found[1]):
                found = (old, r)
        if found:
            hits += 1
            if found[1] > best_r:
                best_r, best_ref = found[1], found[0]
    if hits / len(clauses) >= 0.7:
        return (best_ref, hits / len(clauses))
    return None


def next_id(ev):
    p = paths(ev)
    ids = [x.get("id", "") for x in load_jsonl(p["inbox"]) + load_jsonl(p["evolved"])]
    nums = [int(x[1:]) for x in ids if re.fullmatch(r"E\d+", x)]
    return "E%04d" % (max(nums) + 1 if nums else 1)


def snapshot_skills(ev, skills_dir):
    """给每个技能 SKILL.md 记 sha256/大小/时间，用于后续 diff。"""
    snap = {}
    if os.path.isdir(skills_dir):
        for name in sorted(os.listdir(skills_dir)):
            fp = os.path.join(skills_dir, name, "SKILL.md")
            if os.path.isfile(fp):
                st = os.stat(fp)
                snap[name] = {
                    "sha256": sha256(fp),
                    "size": st.st_size,
                    "mtime": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(),
                }
    p = paths(ev)
    out = os.path.join(p["snapshots"], "skills-%s.json" % today())
    atomic_write(out, json.dumps(snap, ensure_ascii=False, indent=2))
    return out, snap


# ---------- 命令 ----------

def cmd_init(args):
    ev, sd = args.evolve_dir, args.skills_dir
    p = ensure(ev)
    out, snap = snapshot_skills(ev, sd)
    print("INIT_OK evolve=%s" % ev)
    print("FILES: inbox.jsonl / evolved.jsonl / applied-log.jsonl")
    print("SNAPSHOT: %s (%d skills)" % (out, len(snap)))
    return 0


def cmd_capture(args):
    """捕获一条或多条陈述。中文输入走 JSON 文件，不从命令行传。"""
    ev = args.evolve_dir
    p = ensure(ev)
    items = []
    if args.input:
        with open(args.input, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data if isinstance(data, list) else [data]
    elif args.text:
        items = [{
            "text": args.text, "kind": args.kind, "source": args.source,
            "speaker": args.speaker, "note": args.note,
        }]
    else:
        print("ERROR: 需要 --input <json文件> 或 --text")
        return 1

    baseline = baseline_texts(ev, args.skills_dir)
    added, dups, banned = 0, 0, 0
    for it in items:
        text = (it.get("text") or "").strip()
        if not text:
            continue
        speaker = it.get("speaker") or args.speaker or "用户"
        authority = auth_of(speaker)
        dup = find_duplicate(text, baseline)
        if authority == "D":
            record = {
                "id": next_id(ev), "ts": now_iso(), "text": text,
                "kind": it.get("kind") or infer_kind(text),
                "speaker": speaker, "authority": authority,
                "source": it.get("source") or "会话", "note": it.get("note") or "",
                "status": "rejected", "target": "", "tier": "",
                "reason": "D级来源不可作为沉淀依据",
            }
            banned += 1
        elif dup:
            record = {
                "id": next_id(ev), "ts": now_iso(), "text": text,
                "kind": it.get("kind") or infer_kind(text),
                "speaker": speaker, "authority": authority,
                "source": it.get("source") or "会话", "note": it.get("note") or "",
                "status": "duplicate", "target": "", "tier": "",
                "reason": "已覆盖（相似度%.0f%%）: %s" % (dup[1] * 100, dup[0][:60]),
            }
            dups += 1
        else:
            record = {
                "id": next_id(ev), "ts": now_iso(), "text": text,
                "kind": it.get("kind") or infer_kind(text),
                "speaker": speaker, "authority": authority,
                "source": it.get("source") or "会话", "note": it.get("note") or "",
                "status": "captured", "target": "", "tier": "", "reason": "",
            }
            added += 1
            baseline.append(text)
        append_jsonl(p["inbox"], record)
        print("%s %s [%s] %s" % (record["id"], record["status"], record["kind"], text[:50]))

    print("CAPTURE_OK added=%d duplicate=%d rejected=%d" % (added, dups, banned))
    return 0 if added else (2 if banned and not dups else 0)


def decide_target(item, skills_dir):
    """按分层判据给建议落点（不自动改核心文件）。"""
    kind = item.get("kind", "note")
    text = item.get("text", "")
    if kind == "procedure":
        best, score = None, 0.0
        toks = set(re.findall(r"[A-Za-z0-9_-]{3,}|[\u4e00-\u9fa5]{2,4}", text))
        if os.path.isdir(skills_dir):
            for name in sorted(os.listdir(skills_dir)):
                fp = os.path.join(skills_dir, name, "SKILL.md")
                if not os.path.isfile(fp):
                    continue
                with open(fp, "r", encoding="utf-8") as f:
                    body = f.read(4000)
                s = sum(1 for t in toks if t and t in body)
                if s > score:
                    best, score = name, s
        if best and score >= 2:
            return "skill:" + best, "P0", "程序性细节，沉淀到该技能 references/evolve-log.md"
        # 无匹配技能时不绑定特定技能（否则换一套技能库就失效）；
        # 落回治理技能自身，它的 references 目录一定存在。
        return "skill:polaris-memory-guard", "P0", "程序性细节，暂存治理技能参考文件"
    if kind == "fact":
        return "truth", "P1", "事实性内容，交 polaris-memory-guard/truth.py 登记（先核权威）"
    if kind == "correction":
        return "soul", "P1", "纠正史/错误教训，人工裁决是否升铁律"
    if kind == "preference":
        return "user", "P1", "用户核心偏好，永不外置技能，人工裁决"
    if kind in ("rule", "habit"):
        return "soul", "P1", "固化行为/规则，人工裁决是否入 SOUL.md"
    return "memory", "P1", "环境事实/指针，人工裁决是否入 MEMORY.md"


def cmd_distill(args):
    ev, sd = args.evolve_dir, args.skills_dir
    p = ensure(ev)
    inbox = load_jsonl(p["inbox"])
    pending = [x for x in inbox if x.get("status") == "captured"]
    if not pending:
        print("DISTILL_EMPTY: 收件箱无待提炼条目")
        return 0

    groups = {"P0": [], "P1": []}
    lines = [
        "# 日常进化候选清单 · %s" % today(),
        "",
        "> 数据源：用户日常原话/本地文件；自动生成，未改任何核心记忆或技能正文。",
        "> P0 = 可自动沉淀到技能参考文件（可回滚）；P1 = 只累积，等人工裁决。",
        "",
    ]
    for it in pending:
        target, tier, why = decide_target(it, sd)
        it["target"], it["tier"], it["reason"] = target, tier, why
        it["status"] = "distilled"
        groups[tier].append(it)

    for tier in ("P0", "P1"):
        lines.append("## %s · %s" % (tier, "自动沉淀" if tier == "P0" else "待人工裁决"))
        lines.append("")
        if not groups[tier]:
            lines.append("（无）")
        for it in groups[tier]:
            lines.append("- **%s** [%s] %s" % (it["id"], it["kind"], it["text"]))
            lines.append("  - 建议落点：`%s` —— %s" % (it["target"], it["reason"]))
            lines.append("  - 来源：%s（%s，%s级）" % (it.get("source", ""), it.get("speaker", ""), it.get("authority", "")))
        lines.append("")

    # 回写状态（整文件重写，避免逐条 append 造成状态漂移）
    atomic_write(p["inbox"], "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in inbox))
    out = os.path.join(p["candidates"], "candidates-%s.md" % today())
    atomic_write(out, "\n".join(lines) + "\n")
    print("DISTILL_OK pending=%d P0=%d P1=%d" % (len(pending), len(groups["P0"]), len(groups["P1"])))
    print("CANDIDATES: " + out)
    return 0


def parse_frontmatter(text):
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    fm = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip()] = v.strip().strip('"\'')
    return fm


def body_keywords(text):
    text = re.sub(r"^---\s*\n.*?\n---", "", text, flags=re.S)
    toks = re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}|[\u4e00-\u9fa5]{2,4}", text)
    return set(toks)


def cmd_audit(args):
    ev, sd = args.evolve_dir, args.skills_dir
    p = ensure(ev)
    if not os.path.isdir(sd):
        print("ERROR: 技能目录不存在: " + sd)
        return 1
    skills = []
    for name in sorted(os.listdir(sd)):
        fp = os.path.join(sd, name, "SKILL.md")
        if not os.path.isfile(fp):
            continue
        with open(fp, "r", encoding="utf-8") as f:
            text = f.read()
        fm = parse_frontmatter(text)
        skills.append({
            "name": fm.get("name", name),
            "dir": name,
            "desc": fm.get("description", ""),
            "version": fm.get("version", ""),
            "size": os.stat(fp).st_size,
            "kw": body_keywords(text),
            "path": fp,
            "text": text,
        })

    issues = []
    # 1 同名双副本
    by_name = {}
    for s in skills:
        by_name.setdefault(s["name"], []).append(s["dir"])
    for n, dirs in by_name.items():
        if len(dirs) > 1:
            issues.append(("同名双副本", n, " / ".join(dirs)))
    # 2 description 高度相似
    for i in range(len(skills)):
        for j in range(i + 1, len(skills)):
            r = similarity(skills[i]["desc"], skills[j]["desc"])
            if r >= 0.62:
                issues.append(("description相似", "%.0f%%" % (r * 100),
                               "%s ↔ %s" % (skills[i]["dir"], skills[j]["dir"])))
    # 3 正文关键词重叠
    for i in range(len(skills)):
        for j in range(i + 1, len(skills)):
            a, b = skills[i]["kw"], skills[j]["kw"]
            if not a or not b:
                continue
            jac = len(a & b) / len(a | b)
            if jac >= 0.45:
                issues.append(("正文重叠", "%.0f%%" % (jac * 100),
                               "%s ↔ %s" % (skills[i]["dir"], skills[j]["dir"])))
    # 4 引用断链
    for s in skills:
        base = os.path.join(sd, s["dir"])
        for rel in re.findall(r"(scripts|references|assets)/[A-Za-z0-9_.-]+", s["text"]):
            if not os.path.exists(os.path.join(base, rel.replace("/", os.sep))):
                issues.append(("引用断链", s["dir"], rel))
    # 5 体量异常 / 缺 version
    for s in skills:
        if s["size"] > 20000:
            issues.append(("体量偏大", s["dir"], "%.1fKB，建议外置到 references" % (s["size"] / 1024)))
        if not s["version"]:
            issues.append(("缺版本号", s["dir"], "frontmatter 无 version"))
    # 6 与快照 diff
    snap_dir = p["snapshots"]
    snaps = sorted(f for f in os.listdir(snap_dir) if f.startswith("skills-") and f.endswith(".json"))
    if len(snaps) >= 2:
        with open(os.path.join(snap_dir, snaps[-2]), "r", encoding="utf-8") as f:
            old = json.load(f)
        with open(os.path.join(snap_dir, snaps[-1]), "r", encoding="utf-8") as f:
            new = json.load(f)
        for k in new:
            if k not in old:
                issues.append(("新增技能", k, "快照新增"))
            elif new[k]["sha256"] != old[k]["sha256"]:
                issues.append(("技能变更", k, "自 %s 起有改动，建议复核" % snaps[-2][7:17]))
        for k in old:
            if k not in new:
                issues.append(("技能消失", k, "快照中消失，确认是否归档"))
    snapshot_skills(ev, sd)

    lines = [
        "# 技能库冗余体检 · %s" % today(),
        "",
        "> 自动检测，只报告、不改动。合并/归档/改名/删除永远人工裁决。",
        "",
        "## 覆盖面",
        "",
        "- 扫描技能：%d 个（%s）" % (len(skills), "、".join(s["dir"] for s in skills)),
        "- 检测项：同名双副本 / description相似 / 正文重叠 / 引用断链 / 体量 / 版本 / 快照diff",
        "",
        "## 结果",
        "",
    ]
    if issues:
        lines.append("| 类型 | 对象 | 说明 |")
        lines.append("|---|---|---|")
        for t, o, d in issues:
            lines.append("| %s | %s | %s |" % (t, o, d))
    else:
        lines.append("**本周无冗余/断链问题。**")
    lines.append("")
    lines.append("## 待决（人工裁决）")
    lines.append("")
    lines.append("- 以上均为候选，自动侧不执行合并/归档/删除。")
    lines.append("- 人工裁决后，改技能前按 polaris-memory-guard「技能调整关联性铁律」四维排查引用。")
    lines.append("")

    out = os.path.join(p["reports"], "audit-%s.md" % today())
    atomic_write(out, "\n".join(lines) + "\n")
    print("AUDIT_OK skills=%d issues=%d" % (len(skills), len(issues)))
    print("REPORT: " + out)
    for t, o, d in issues[:12]:
        print("  - %s | %s | %s" % (t, o, d))
    return 0


def cmd_apply(args):
    """只自动沉淀 P0 到技能 references/evolve-log.md；P1 一律拒绝。"""
    ev, sd = args.evolve_dir, args.skills_dir
    p = ensure(ev)
    inbox = load_jsonl(p["inbox"])
    targets = []
    if args.all_safe:
        targets = [x for x in inbox if x.get("status") == "distilled" and x.get("tier") == "P0"]
    elif args.id:
        targets = [x for x in inbox if x.get("id") == args.id]
    if not targets:
        print("APPLY_EMPTY: 无可沉淀条目（P1 需人工裁决）")
        return 0

    applied, refused = 0, 0
    for it in targets:
        if it.get("tier") != "P0" or not str(it.get("target", "")).startswith("skill:"):
            print("%s REFUSED: 非P0或非技能落点，须人工裁决" % it["id"])
            refused += 1
            continue
        skill = it["target"].split(":", 1)[1]
        ref_dir = os.path.join(sd, skill, "references")
        if not os.path.isdir(ref_dir):
            print("%s REFUSED: 技能目录不存在 %s" % (it["id"], skill))
            refused += 1
            continue
        fp = os.path.join(ref_dir, "evolve-log.md")
        existed = os.path.exists(fp)
        if not existed:
            atomic_write(fp, "# 日常进化沉淀日志\n\n> 由 polaris-memory-guard/evolve.py 自动追加；核心 SKILL.md 不受影响。\n\n")
        bak = backup(fp)
        with open(fp, "r", encoding="utf-8") as f:
            old = f.read()
        block = "\n## %s · %s\n\n- 类型：%s\n- 内容：%s\n- 来源：%s（%s，%s级）\n- 建议：%s\n" % (
            it["ts"], it["id"], it["kind"], it["text"],
            it.get("source", ""), it.get("speaker", ""), it.get("authority", ""),
            it.get("reason", ""),
        )
        atomic_write(fp, old + block)
        with open(fp, "r", encoding="utf-8") as f:
            verify = f.read()
        if it["id"] not in verify:
            if bak:
                shutil.copy2(bak, fp)
            print("%s FAILED: 写入校验失败，已回滚" % it["id"])
            refused += 1
            continue
        it["status"] = "applied"
        append_jsonl(p["evolved"], it)
        append_jsonl(p["applied"], {
            "ts": now_iso(), "id": it["id"], "file": fp,
            "backup": bak or "", "action": "append-evolve-log",
        })
        print("%s APPLIED -> %s (backup=%s)" % (it["id"], fp, os.path.basename(bak) if bak else "新建"))
        applied += 1

    atomic_write(p["inbox"], "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in inbox))
    print("APPLY_OK applied=%d refused=%d" % (applied, refused))
    return 0


def cmd_status(args):
    ev = args.evolve_dir
    p = ensure(ev)
    inbox = load_jsonl(p["inbox"])
    evolved = load_jsonl(p["evolved"])
    counts = {}
    for x in inbox:
        counts[x.get("status", "?")] = counts.get(x.get("status", "?"), 0) + 1
    print("EVOLVE_STATUS dir=%s" % ev)
    print("inbox=%d evolved=%d status=%s" % (len(inbox), len(evolved), json.dumps(counts, ensure_ascii=False)))
    cand = sorted(os.listdir(p["candidates"]))
    rep = sorted(os.listdir(p["reports"]))
    print("candidates=%s" % (cand[-1] if cand else "(无)"))
    print("last_audit=%s" % (rep[-1] if rep else "(无)"))
    for x in inbox[-5:]:
        print("  %s [%s] %s -> %s" % (x["id"], x.get("status"), x.get("kind"), x.get("target", "-")))
    return 0


# ---------- 入口 ----------

def main():
    ap = argparse.ArgumentParser(description="Agent·日常进化引擎（捕获/提炼/体检/沉淀）")
    ap.add_argument("--evolve-dir", default=EVOLVE_DEFAULT, help="治理数据目录（测试可改）")
    ap.add_argument("--skills-dir", default=SKILLS_DEFAULT, help="技能库目录（测试可改）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="初始化治理目录 + 技能基线快照")

    c = sub.add_parser("capture", help="捕获日常陈述（去重+D级拒收）")
    c.add_argument("--input", help="JSON 文件（单条或数组），中文走文件避免引号问题")
    c.add_argument("--text", help="单条短语文本")
    c.add_argument("--kind", default="", help="habit/rule/preference/correction/fact/procedure/note")
    c.add_argument("--source", default="会话", help="来源说明")
    c.add_argument("--speaker", default="用户", help="说话人（判可信度）")
    c.add_argument("--note", default="", help="上下文备注")

    sub.add_parser("distill", help="提炼收件箱：归类+去重+生成候选清单")

    sub.add_parser("audit", help="技能库冗余体检（只报告不改动）")

    a = sub.add_parser("apply", help="自动沉淀 P0 到技能参考文件（P1 拒绝）")
    a.add_argument("--id", help="指定条目 ID")
    a.add_argument("--all-safe", action="store_true", help="应用全部 P0 安全项")

    sub.add_parser("status", help="查看收件箱/候选/体检状态")

    args = ap.parse_args()
    fn = {
        "init": cmd_init, "capture": cmd_capture, "distill": cmd_distill,
        "audit": cmd_audit, "apply": cmd_apply, "status": cmd_status,
    }[args.cmd]
    return fn(args)


if __name__ == "__main__":
    sys.exit(main())
