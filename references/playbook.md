# 常见场景标准操作

## 场景 A：改手册里的规范数值

1. 先 `truth.py scan --keyword GB50204`（或其他规范号）查真源。
2. 写契约 JSON：`claims` 列本次要写的事实 + 权威度；`must_contain` / `must_not_contain` 列验收串。
3. `gate.py check --contract contract.json` → `ALLOW` 才继续。
4. `gate.py arm --contract contract.json` → 记基线 + 备份。
5. 写入文件 → `gate.py verify --contract contract.json --baseline <基线>`。
6. `truth.py add` 同步真源 → `review.py aar` 留痕。

## 场景 B：发现新文件推翻旧结论

1. 不直接改。先 `gate.py check`，看是不是 CONFLICT/BLOCK。
2. `gate.py card --contract ... --topic ... --old ... --new ... --source ...` 生成冲突卡片。
3. 人工裁决：采用新值 / 维持旧值 / 两者并存（写清适用条件）。
4. 裁决后用 `truth.py add` 更新真源（权威度升级才允许覆盖），`review.py close` 留痕。

## 场景 C：AI 搜来的"新版本"要写入

1. 判来源级别：官网公告原文=A；正式发文=B；本人确认=C；AI检索/内容农场=D。
2. **D 级直接拒收**——`gate.py` 判 BLOCK，`truth.py add` 拒绝 D 级。
3. 规范版本只信发布机关官网公告原文；查不到就明说"查不到"，不猜。

## 场景 D：用户指出矛盾（"这跟之前的不一样"）

1. 先确认两份文件说的是不是同一件事的同一条路径（防误报：区分"本人依法办理" vs "委托第三方代办"这类不同对象）。
2. 确认是真冲突 → 查冲突台账 → 出卡片 → 人工裁决。
3. 若新说法确由用户口头确认 → C 级以上 → `truth.py add --authority C` 更新，note 自动留旧值。

## 场景 E：用户讲了一条新习惯

1. 当场 `evolve.py capture --text "原话" --speaker 用户 --source 会话`。
2. 系统自动去重（比对规则文件 + 全部 SKILL.md + 收件箱）、判来源级别。
3. 周检 `evolve.py distill` → P1 候选进清单 → 人工裁决是否入规则文件。
4. 程序性细节（命令/路径/步骤）走 P0 → `apply --all-safe` 自动沉淀到技能 references，带备份。

## 场景 F：技能库体检

1. `evolve.py audit` 扫全部 SKILL.md：同名双副本 / description 相似 / 正文重叠 / 引用断链 / 体量偏大 / 缺版本 / 快照 diff。
2. 报告只进 `reports/`，不自动改技能。
3. 合并/归档/改名/删除永远人工；改技能前按"技能调整关联性铁律"四维排查引用（记忆层 / 技能层 / 任务层 / 文档层）。

## 验收清单

- [ ] 写前跑过 `gate.py check`，判定 ALLOW
- [ ] arm 建了基线与备份
- [ ] verify 通过（文件确变 + 关键串齐全）
- [ ] 真源表已同步（UPDATE/ADD 的 claim 入库）
- [ ] 冲突已出卡片并裁决留痕
- [ ] 收工 AAR 已记
