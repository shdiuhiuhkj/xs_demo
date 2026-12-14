# xs_demo

用「知乎高赞短篇」的讲法写爽文的实验仓库。三部分：

| 目录 | 是什么 |
|---|---|
| `fiction-generation-handbook/` | 两份写作经验手册：通用创作流程，以及基于 4 篇高赞回答（约 9.7 万汉字）统计出来的文风与造句规则 |
| `style-corpus/` | 文风统计脚本和统计结果。**原文不随仓库分发**，见该目录 README |
| `fiction-demo/` | 可运行的短篇生成流水线：设计 → 样稿 → 正文 → 审稿，两处人工关口 + 一处可选终审 |

## 这个 demo 想解决的事

常见的 AI 写作工具把「一次生成」当交付。这里反过来：**先卡方向，再卡语感，最后才放全文**。

- 设计关：给出 2—3 个方向、推荐一个，等人确认。方向错了，后面一个字都不用写。
- 样稿关：只写一场 500—900 字，等人确认讲法。
- 正文关：逐场写，每场结束留在压力或新麻烦上。
- 终审可选。

三处关口都不会自动通过。仓库里的 walkthrough 用的是**模拟审批**，只验链路，不代表任何真人认可。

## 快速开始

```bash
cd fiction-demo

python3 -m fiction_demo init --run ./runs/my-story \
  --question '在这里填入你选好的完整问题' \
  --target-chars 4000 --scenes 4

python3 -m fiction_demo advance --run ./runs/my-story
```

`init` 之后 `advance` 会生成 `requests/*.md`（提示词）和 `requests/*.json`（响应字段）。把模型输出的 JSON 写到文件，再：

```bash
python3 -m fiction_demo submit --run ./runs/my-story \
  --response ./runs/my-story/design-response.json \
  --request-id <上一条命令返回的 id>
```

或者直接用 API 模式，让程序自己调模型：

```bash
export FICTION_API_BASE='https://<服务>/v1'   # 必须 HTTPS，HTTP 仅允许 localhost
export FICTION_API_KEY='...'

python3 -m fiction_demo init --run ./runs/api-run \
  --provider api --model '<模型名>' --question '...' --target-chars 4000 --scenes 4
```

其余命令：`status` `approve` `revise` `retry` `cancel` `export`。完整契约见 [CONTRACT.md](fiction-demo/CONTRACT.md)。

## 设计上几个刻意的选择

- **knowledge 快照**：`init` 时把规则文件复制一份并记下 SHA-256。改全局规则不会影响已在跑的任务。
- **版本化产物**：每次产出是 `artifacts/<stage>-vNNN.{json,md}`，不可覆盖。审批绑定到具体版本号。
- **上游改动会作废下游**：改设计会清掉样稿、正文和对应审批，历史文件保留。
- **不自动重试**：API 超时时远端可能已经执行过，自动重放等于重复计费，必须显式 `retry`。
- **文风是可测的**：`style_check.py` 给出段落、句长、对白占比、比喻词密度等指标，并用真实语料校准过——同一批语料不应产生误报。

## 验证

```bash
cd fiction-demo
python3 -B -m unittest discover -s tests   # 39 个用例
python3 demo_walkthrough.py --output ./runs/walkthrough-verified
python3 verify_demo.py
```

## 边界

- 文风参数来自**单一作者 4 篇古言/仙侠**，不保证搬到现代题材仍然成立，也不是爆款公式。
- `style_check` 是预检，不是读者反馈，更不能替代人工审稿。
- 不优化 AI 检测分数，不伪造作者亲历，不把虚构内容写成真人经历。
- 没有对真实远端模型做过质量评测；仓库里只测过协议链路。
