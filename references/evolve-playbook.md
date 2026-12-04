# 日常进化引擎操作手册（evolve.py）

> 目标：用户日常讲一句习惯/规矩，**当场自动收下**，不等他重复第二遍；
> 技能库定期自动体检冗余。数据源是**日常原话与本地文件，不追网上更新**。

## 铁律

1. **主动捕获**：听到习惯、规矩、偏好、操作细节、纠正 → 我当场跑 `capture`，不问他"要不要记"。
2. **分级沉淀**：
   - **P0 程序性细节**（命令/路径/步骤）→ 自动沉淀到技能 `references/evolve-log.md`，带备份，不改 SKILL.md 正文。
   - **P1 习惯/规矩/偏好/事实/纠正** → 只进候选清单，**等用户裁决**，绝不自动改 SOUL/USER/MEMORY。
   - **D 级来源**（AI检索/内容农场/网络）→ 直接拒收，不进任何层。
3. **先去重**：捕获时自动比对 SOUL/USER/MEMORY/IDENTITY + 全部 SKILL.md + 收件箱，高相似或子句覆盖命中即标 `duplicate`，不重复记。
4. **留痕可回滚**：每次沉淀写 `applied-log.jsonl`，记录目标文件与 `.bak-时间戳` 备份路径。
5. **技能合并/归档/改名/删除永远人工**——体检只出候选，自动侧不执行。

## 命令速查

脚本：`~/.workbuddy/skills/polaris-memory-guard/scripts/evolve.py`
数据：`.workguard/evolve/`（治理元数据，不入成果库索引）

```bash
PY=~/.workbuddy/skills/polaris-memory-guard/scripts/evolve.py

# 初始化（首次；重复跑只补快照，不覆盖数据）
python "$PY" init

# 捕获一句（短语；长文本用 JSON 文件）
python "$PY" capture --text "习惯或规矩的原话" --speaker 用户 --source 本次会话
python "$PY" capture --input /path/to/capture.json   # 数组批量，中文走文件

# 提炼收件箱 → 生成候选清单（P0/P1 分组）
python "$PY" distill

# 自动沉淀 P0（P1 一律拒绝）
python "$PY" apply --all-safe
python "$PY" apply --id E0003      # 指定单条

# 技能库冗余体检（只报告，不改文件）
python "$PY" audit

# 看状态
python "$PY" status
```

`capture.json` 格式（单条或数组）：
```json
{"text":"原话","kind":"rule","speaker":"用户","source":"本次会话","note":"上下文"}
```
`kind` 可省略，脚本按关键词自动判：habit / rule / preference / correction / fact / procedure / note。

## 类型与落点对照

| kind | 典型说法 | 落点 | 自动？ |
|---|---|---|---|
| procedure | "先备份再跑 rebuild"、"命令是 xxx" | 匹配到的技能 references | ✅ P0 自动 |
| rule / habit | "每次都要…"、"不许…" | SOUL.md | ❌ P1 待裁决 |
| preference | "我喜欢/宁可…" | USER.md | ❌ P1 待裁决 |
| correction | "你搞错了，应该是…" | SOUL.md（错误教训） | ❌ P1 待裁决 |
| fact | "证号是…"、"2024版现行" | truth.tsv（先核权威） | ❌ P1 待裁决 |
| note | 其他 | MEMORY.md | ❌ P1 待裁决 |

`kind` 判错的兜底：捕获后看 `status` 输出的 `[kind]`，不对就重新捕获时显式给 `--kind`。

## 体检项（audit）

| 检测 | 阈值 | 输出 |
|---|---|---|
| 同名双副本 | name 相同 | 冲突清单 |
| description 相似 | ≥62% | 候选合并清单 |
| 正文关键词重叠 | Jaccard ≥45% | 候选合并清单 |
| 引用断链 | scripts/references/assets 路径不存在 | 断链清单 |
| 体量偏大 | SKILL.md >20KB | 外置到 references 建议 |
| 缺版本号 | frontmatter 无 version | 补全建议 |
| 快照 diff | 与上次快照 sha256 不同 | 变更复核提示 |

**体检结果只进报告，不自动改技能。** 本次实测发现 6 项：4 个技能缺 `version`、2 个体量偏大（28KB/26KB）——已列候选，等用户定。

## 测试隔离

改脚本时**必须**用隔离目录，禁止污染真实技能库：
```bash
python "$PY" --evolve-dir /tmp/evolve-test --skills-dir /tmp/skills-mock init
python "$PY" --evolve-dir /tmp/evolve-test --skills-dir /tmp/skills-mock capture --input ...
```
工作区已有测试集 `测试_evolve_20261204/`（含真实对话捕获样例、mock 技能库、多轮数据）。

## 与现有机制的关系

- **不替代** 写入门禁（`gate.py`）：那个管"写成果文件前拦冲突"；本引擎管"日常话→记忆/技能进化"。
- **不替代** 定期回顾：回顾是事后对账；本引擎是日常捕获 + 技能体检，体检结果交回顾统一销项。
- **不替代** 治理方法论：本引擎是可执行层，判据仍以 SKILL.md 为准。
- **触发方式**：在 Agent 规则文件里写一条"用户讲习惯时当场 capture"（对话中主动捕获）+ 每周定时跑 audit。

## 已知边界（诚实说明）

- 去重是**字符级高相似 + 子句覆盖**，对"同义改写"（如"合并/归档必须人工" vs "技能变更要人裁决"）无能为力——实测相似度仅 0.35。这类语义判重由我在捕获前读规则文件完成，脚本不假装能做。
- P1 候选需要用户裁决才落地——这是**刻意的安全边界**，不是缺陷：技能/身份是最高风险的程序记忆，不因一次对话自动改口径。
- 自动沉淀只追加到技能 `references/evolve-log.md`，**不修改 SKILL.md 正文**；要让沉淀内容真正生效为技能行为，仍需用户裁决后按「技能调整关联性铁律」改正文。
