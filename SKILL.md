---
name: agent-memory-guard
description: "写入前门禁与日常工作闭环。当要生成或改写任何成果文件（报告/手册/清单/索引/台账）、引用规范版本或事实性数据、接手新任务、收工、或发现新文件推翻旧结论时使用。写入前查事实真源表做 CRUD 判定，拦截 D 级来源与冲突，不静默覆盖；自动捕获日常讲的习惯与规则，提炼并体检技能冗余；配 WIP≤3 看板与 AAR 复盘。触发词：写报告、改手册、更新台账、规范版本、冲突、矛盾、开工、收工、记忆、习惯、技能体检、冗余。"
display_name: Agent Memory Guard
version: 1.0.0
license: MIT
metadata:
  tags: [write-gate, conflict-detection, single-source-of-truth, memory, evolution, kanban, AAR]
---

# Agent Memory Guard

**Stop AI from silently overwriting your old conclusions. Capture your habits automatically. Audit your skills.**

把 AI 的"生成/改写文件"变成受控变更事务：写入前先读、先判、先留痕。
同时把日常对话里的习惯/规矩自动收集、分级沉淀，并定期体检技能库冗余。

## Why

三种常见的 AI 协作痛点：

1. **新文件推翻旧结论** —— AI 重新生成文件时用网上搜来的说法覆盖你已核实的旧结论，只有人自己发现才会改。
2. **规矩讲一遍记不住** —— 习惯和偏好要反复交代，AI 每次都从头来。
3. **技能库越用越乱** —— 重复技能、断链引用、体量膨胀，没人定期体检。

本技能用**可执行脚本**强制门禁（而非只靠 prompt 建议），把三件事做成闭环。

## 三条铁律

1. **先读再写**：任何改写先读目标文件 + 查真源表，禁止凭记忆直接覆盖。
2. **冲突不静默改**：判定 CONFLICT/BLOCK 立即停手，出冲突卡片等人工裁决；只有权威度升级才允许 UPDATE 并留痕。
3. **来源分级**：A=发布机关官网原文 / B=正式发文或正式成果 / C=用户本人确认 / D=AI检索或内容农场（**永禁作依据**）。

## 五步工作流

```bash
# 0 接单进看板（WIP≤3）
python scripts/board.py add --title "任务名" --next "下一步" --priority high
python scripts/board.py start --id 001

# 1 写变更契约 JSON（放文件里，不从命令行传 JSON）
#    格式见 references/contract-schema.md

# 2 写前门禁
python scripts/gate.py check --contract contract.json
python scripts/gate.py arm --contract contract.json      # 通过后建基线+备份

# 3 写入 + 验收
python scripts/gate.py verify --contract contract.json --baseline <基线.json>

# 4 同步真源 + 收工复盘
python scripts/truth.py add --topic "..." --claim "..." --source "..." --authority A
python scripts/review.py aar --task "..." --expected "..." --actual "..." --why "..." --next "..."
python scripts/board.py done --id 001
```

## 日常进化（自动收集习惯/规则）

```bash
python scripts/evolve.py init
python scripts/evolve.py capture --text "习惯或规矩的原话" --speaker 用户 --source 会话
python scripts/evolve.py distill          # 分 P0 程序细节 / P1 规矩偏好
python scripts/evolve.py apply --all-safe # 只自动沉淀 P0 到技能 references，带备份
python scripts/evolve.py audit            # 技能库冗余体检（只报告）
python scripts/evolve.py status
```

**安全边界**：
- 只自动沉淀程序性细节（命令/路径/步骤），追加到技能 `references/evolve-log.md`，不改 SKILL.md 正文。
- 习惯/规矩/偏好/纠正/事实一律 P1，**只进候选等人裁决**，绝不自动改核心记忆文件。
- 技能合并/归档/改名/删除永远人工。
- D 级来源直接拒收。

数据默认落 `.workguard/`（相对当前工作目录），不入成果库索引。所有脚本支持 `--truth` / `--guard-dir` / `--board` / `--review-dir` / `--evolve-dir` / `--skills-dir` 覆盖，便于测试隔离。

## 与 Agent 规则的配合

在 Agent 的规则文件（如 SOUL.md / CLAUDE.md / AGENTS.md）里加一条：

> 用户讲到习惯、规矩、偏好、操作细节、纠正时，当场主动跑 `evolve.py capture`，
> 不等他说"记住"、不要求重复第二遍；每周跑一次 `evolve.py audit`。

## 文件结构

```
agent-memory-guard/
├── SKILL.md
├── scripts/
│   ├── gate.py       写入前门禁（check/arm/verify/card）
│   ├── truth.py      事实真源表（init/add/get/scan/stale/retire/check）
│   ├── board.py      看板（WIP≤3）
│   ├── review.py     收工复盘（AAR/PDCA）
│   └── evolve.py     日常捕获/提炼/技能体检/沉淀
├── references/
│   ├── contract-schema.md
│   ├── method.md
│   ├── playbook.md
│   └── evolve-playbook.md
├── examples/         脱敏契约样例
└── tests/            回归测试
```

## Requirement

- Python 3.8+，标准库即可，无第三方依赖。
- Windows / macOS / Linux 均可（默认路径为相对路径）。

## License

MIT
