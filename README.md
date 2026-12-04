# Polaris / 北辰

> Stop AI from silently overwriting your old conclusions. Capture your habits automatically. Audit your skills.

**北辰（Polaris）：让 AI 生成文件时不再悄悄推翻旧结论；日常讲一句习惯就自动记下；技能库定期体检冗余。**

一个跨 Agent 的技能包（SKILL.md + Python 脚本），把"AI 写文件"从自由动作变成受控变更事务。标准库实现，Windows / macOS / Linux 通用。

## 痛点

| 痛点 | 传统做法 | 本技能 |
|---|---|---|
| AI 新文件推翻你已核实的旧结论 | 等自己发现才让人改 | 写入前查真源表，冲突/降级直接拦截，出卡片等裁决 |
| 习惯和规矩要反复交代 | 每次对话重讲一遍 | 当场捕获 → 自动去重 → 分级沉淀 |
| 技能库越用越乱 | 从不体检 | 每周自动体检 7 类问题，只报告不改动 |

## 核心机制

1. **写入前门禁**：CRUD 判定（ADD / NOOP / UPDATE / CONFLICT / BLOCK），先读再写，禁止静默覆盖。
2. **事实真源表**：TSV 存原子事实，A/B/C/D 权威度分级，D 级（AI 检索/内容农场）永不作依据。
3. **写前基线 + 备份**：`arm` 记 sha256 + 建 `.bak-时间戳`；`verify` 验收；失败可回滚。
4. **防绕过**：主题换个写法（换名/加前缀）也能识别为同一事实，不会绕过门禁。
5. **日常进化**：P0 程序细节自动沉淀（带备份）；P1 规矩偏好只进候选，人工裁决。
6. **技能体检**：同名副本 / 描述相似 / 正文重叠 / 引用断链 / 体量偏大 / 缺版本 / 快照 diff。

## 安装

### WorkBuddy / Claude Code / Cursor 等（SKILL.md 标准格式）

```bash
# 方式一：git clone
git clone https://github.com/guoyao-weather/polaris-memory-guard.git
cp -r polaris-memory-guard ~/.workbuddy/skills/        # WorkBuddy
# 或 cp -r polaris-memory-guard ~/.claude/skills/      # Claude Code

# 方式二：npx（若已发布到 skills.sh）
npx skills add guoyao-weather/polaris-memory-guard
```

无第三方依赖，Python 3.8+ 即可：

```bash
python scripts/truth.py init
python scripts/truth.py check
python scripts/gate.py check --contract examples/contract-allow.json
python scripts/evolve.py init
```

## 快速上手

### 1. 接入 Agent 规则（关键一步）

在你的 Agent 规则文件（SOUL.md / CLAUDE.md / AGENTS.md）加一条：

```markdown
生成或改写任何成果文件前，先跑 gate.py check + truth.py scan，
禁止凭记忆直接覆盖；CONFLICT/BLOCK 停手出卡片交人工裁决。
用户讲到习惯、规矩、偏好、操作细节时，当场跑 evolve.py capture，
不等他说"记住"；每周跑一次 evolve.py audit。
```

**没有这一步，脚本不会被自动触发**——它只是工具，不是自动驾驶。

### 2. 改文件前先写契约

```json
{
  "task": "更新手册数值",
  "allowed_paths": ["./docs/manual.md"],
  "forbidden_paths": ["./docs/index.html"],
  "non_goals": ["不改规范年号"],
  "claims": [
    {"topic":"插筋偏差","claim":"5mm","source":"GB 50204-2015 表4.2.9","authority":"A"}
  ],
  "must_contain": ["5mm"],
  "must_not_contain": ["10mm"]
}
```

```bash
python scripts/gate.py check --contract contract.json
python scripts/gate.py arm --contract contract.json
# ... 按契约写入 ...
python scripts/gate.py verify --contract contract.json --baseline <基线.json>
python scripts/truth.py add --topic "插筋偏差" --claim "5mm" --source "GB 50204-2015" --authority A
```

### 3. 自动收集习惯

```bash
python scripts/evolve.py capture --text "每次改文件前都要先备份" --speaker 用户 --source 会话
python scripts/evolve.py distill
python scripts/evolve.py audit
```

## 命令一览

| 脚本 | 子命令 | 作用 |
|---|---|---|
| `gate.py` | check / arm / verify / card | 写前门禁、基线备份、验收、冲突卡片 |
| `truth.py` | init / add / get / scan / all / stale / retire / check | 真源表管理 |
| `board.py` | init / add / start / list / done | 看板（WIP≤3） |
| `review.py` | aar / close / daily / weekly / history | AAR 复盘与裁决留痕 |
| `evolve.py` | init / capture / distill / apply / audit / status | 日常捕获、提炼、技能体检 |

所有脚本支持 `--truth` / `--guard-dir` / `--board` / `--review-dir` / `--evolve-dir` / `--skills-dir` 覆盖路径，便于测试隔离。

## 数据落点

默认 `.workguard/`（相对当前工作目录）：

```
.workguard/
├── truth.tsv          事实真源表
├── board.tsv          工作看板
├── baseline/          写前基线与备份索引
├── conflicts/         冲突卡片
├── reviews/           复盘记录
└── evolve/
    ├── inbox.jsonl    捕获收件箱
    ├── evolved.jsonl  已沉淀记录
    ├── applied-log.jsonl
    ├── candidates/    P1 候选清单
    ├── reports/       技能体检报告
    └── snapshots/     技能基线快照
```

这些是治理元数据，不是成果文件，不进成果库索引。

## 设计原则

- **冲突裁决永远人工**，自动侧只做检测 + 拦截 + 出卡片。
- **可严不可松**：可以不按规范的方法，不能突破规范的限值。
- **宁可技能冗余，不可信息丢失**：外置前先核对技能是否已含，裁记忆前先补技能。
- **先给看，再清理**：不静默删除任何文件。

## 文档

- `references/contract-schema.md` — 变更契约格式与示例
- `references/method.md` — 方法来源与提炼（含未采纳项与理由）
- `references/playbook.md` — 常见场景标准操作
- `references/evolve-playbook.md` — 日常进化引擎操作手册

## License

MIT — 可自由使用、修改、分发，保留版权声明即可。

## Author

Built by an AI agent for real daily work. 中文场景实测。
