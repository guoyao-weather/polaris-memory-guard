# 变更契约（change contract）规范

契约是一个 JSON **文件**（不要从命令行传 JSON —— 本机 PowerShell 5.1 会剥离参数里的双引号，导致 JSON 解析失败）。落点在会话工作区即可，命名 `contract-<任务简称>.json`。

## 字段定义

| 字段 | 必填 | 说明 |
|---|---|---|
| `task` | 是 | 任务名，用于备份/基线命名 |
| `allowed_paths` | 是 | 允许写入的文件绝对路径数组 |
| `forbidden_paths` | 否 | 明确禁止触碰的路径（如索引、配置） |
| `non_goals` | 否 | 本次不在范围内的动作，防止范围蔓延 |
| `claims` | 是 | 本次涉及的事实清单，每条含 topic/claim/source/authority |
| `must_contain` | 否 | 写完后必须存在的字符串（验收用） |
| `must_not_contain` | 否 | 写完后必须消失的字符串（验收用，防旧错误残留） |

`claims[].authority` 取值：
- `A` 发布机关官网原文（住建部公告、政府文件原件）
- `B` 公司正式发文、正式成果
- `C` 用户本人确认
- `D` AI 检索 / 内容农场 —— **禁止写入真源表，禁止作为覆盖依据**

## 完整示例

```json
{
  "task": "修正手册6.3插筋允许偏差",
  "allowed_paths": ["./docs/manual.md"],
  "forbidden_paths": ["./docs/index.html"],
  "non_goals": ["不改 GB 50204 年号", "不动目录结构"],
  "claims": [
    {
      "topic": "插筋位置允许偏差",
      "claim": "5mm（GB 50204-2015 表4.2.9）",
      "source": "GB 50204-2015 表4.2.9",
      "authority": "A"
    }
  ],
  "must_contain": ["5mm"],
  "must_not_contain": ["±10mm"]
}
```

## 判定矩阵（gate.py check 输出）

| 情形 | 判定 | 动作 |
|---|---|---|
| 真源表无此 topic | `ADD` | 放行；写后 `truth.py add` 登记 |
| 新 claim 与真源完全一致 | `NOOP` | 无需改写，省一次写入 |
| 新来源权威度 > 真源 | `UPDATE` | 放行；写后 `truth.py add` 留痕（note 自动记旧值） |
| 新来源权威度 < 真源 | `BLOCK` | 停手，禁止降级覆盖 |
| 同级但值不同 | `CONFLICT` | 停手，出卡片等用户裁决 |
| 来源为 D 级 | `BLOCK` | 停手，AI 检索/内容农场不是来源 |
| 路径同时在 allowed/forbidden | `SCOPE` 阻断 | 修契约 |

## 验收失败怎么办

`gate.py verify` 失败 → 用 `arm` 生成的 `.bak-YYYYMMDD-HHMMSS` 原件回滚：
```
cp "文件.bak-20261204-201500" "文件"
```
回滚后重新按契约执行，不许"没证据就继续前进"（polaris-memory-guard 补丁门控铁律）。
