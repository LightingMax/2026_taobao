# invoicebot (MVP)

这个项目是一个“验证型发票智能体”最小版本，用来验证：

- 能否扫描历史订单
- 能否识别“申请开票/发票”入口
- 能否在安全模式下（`dry-run`）稳定命中入口

---

## 它到底是怎么工作的

### 一句话版

`invoicebot` 本质是一个 **确定性 Python 脚本**，通过淘宝桌面版 CLI（`taobao-runner`）调用页面操作工具，不是自由发挥的聊天机器人。

### 调用链路

1. 你运行命令：`python3 -m invoicebot.cli ...`
2. `invoicebot` 生成工具请求 JSON（`--request` 文件）
3. 调用 `~/Library/Application Support/taobao/cli/taobao-runner`
4. runner 操作淘宝桌面版（已登录会话）
5. runner 把完整结果写入 `-o result.json`
6. `invoicebot` 读取结果，做规则判断，落库和保存证据

---

## 这个脚本调用了什么模型

当前这版 `invoicebot` 自身：

- 不调用任何云端 LLM API
- 不使用你提供的阿里 Key
- 没有“自动思考生成动作”能力，只有固定流程

它做的是规则判断，比如：

- 从订单页内容提取订单号
- 在 `scan_page_elements` 返回里匹配“开票/发票”关键词
- 命中后判断为 success（`dry-run` 下不点，`live-click` 下才点击）

说明：`taobao-runner` 内部是否使用模型是淘宝工具实现细节，不在本项目代码控制范围内；但从 `invoicebot` 角度，它把底层当成“确定性工具调用”。

---

## `skill.md` 是什么

`taobao-native/SKILL.md` 不是 Python 代码，它是“工具使用说明书/约束文档”，主要用于告诉 Agent：

- 有哪些工具可用
- 每个工具参数怎么传
- 哪些操作必须/禁止
- 常见错误怎么处理

你现在的 `invoicebot` 直接调用的是 runner（CLI），不是直接“执行 skill.md”。  
可以把 `SKILL.md` 理解为人类和 Agent 的“操作手册”。

---

## 快速开始

## 0. 安全提醒

你在聊天里贴过云服务 Key。建议立刻在阿里侧旋转（重置）这个 Key，并改用环境变量，不要再明文放进对话或代码库。

## 1. 初始化

```bash
python3 -m invoicebot.cli init
python3 -m invoicebot.cli doctor --config config.example.json
```

`doctor` 返回 `runner_exists=true` 说明 runner 路径可用。

## 2. 获取最近订单号

```bash
python3 -m invoicebot.cli list-orders --config config.example.json --limit 10
```

## 3. 单次验证（推荐先 dry-run）

```bash
python3 -m invoicebot.cli run-once --config config.example.json --order-id 123456789012345 --dry-run
```

## 4. 定时运行

```bash
python3 -m invoicebot.cli watch --config config.example.json --minutes 15 --dry-run
```

## 5. 尝试真实点击（慎用）

```bash
python3 -m invoicebot.cli run-once --config config.example.json --order-id 123456789012345 --live-click
```

---

## 输出怎么解读

`run-once` 的 JSON 重点看：

- `scanned_count`: 扫描了多少订单
- `click_success_count`: 命中（或点击）开票入口的数量
- `errors_count`: 连接/导航/扫描等错误数
- `dry_run`: 是否只检测不点击

示例：

```json
{
  "run_id": "20260413_161054_33eac354",
  "scanned_count": 1,
  "click_success_count": 1,
  "errors_count": 0,
  "dry_run": true
}
```

这表示：该订单成功识别到开票入口，且无错误。

---

## 证据与台账

- `runtime/ledger.db`: 运行台账（runs/attempts）
- `runtime/evidence/<run_id>/requests/*.json`: 每次工具调用请求
- `runtime/evidence/<run_id>/results/*.json`: 每次工具调用完整结果

这让每次动作可追溯，可审计。

---

## 当前边界（MVP）

这版聚焦 Phase 1A 的“入口识别验证”，尚未包含：

- 完整状态机（request/document/validation/archive）
- 幂等键与补偿事务
- 聊天模板催办与审批
- 发票文件收集、解析、归档
