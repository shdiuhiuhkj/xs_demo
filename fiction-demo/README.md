# 短篇小说生成 Demo

输入你挑选的问题，运行 **故事设计必审 → 短样稿必审 → 分场景全文 → 模型预检 → 终稿可审**。不检索高价值问题，不发布、不投稿、不安装推广工具。

Python 3.9+，仅标准库；适合当前 macOS/Linux（文件锁使用 `fcntl`，暂不支持原生 Windows）。无数据库、无网页、无 LangGraph 依赖。

## 1. 最快体验：离线演示

在本目录执行：

```bash
python3 demo_walkthrough.py --output ./runs/walkthrough-new
```

输出目录必须不存在，绝不覆盖旧任务。脚本用固定响应跑通设计、两次模拟批准、样稿、两场正文、审查、跳过终稿人工审核的导出。**这是流程演示，不是真实模型调用或文学质量验证。** 只有这个明确标识的演示脚本会模拟批准，主程序不会自动批准。

本次已生成的演示位于 `runs/walkthrough-verified/`：查看 `walkthrough.json`、`SIMULATED.txt`、导出的测试正文及 `simulated-run/artifacts/`。

## 2. 推荐实际使用：当前会话协作，不需要另配 API

把你挑选的问题发给当前助手，并要求使用本 Demo。由助手执行文件交接，不必让你手工编辑 JSON。流程是：

1. 新建 manual 任务，`advance` 导出当前任务提示词和响应结构。
2. 助手实际读取 `requests/<id>.md`，生成匹配结构的 JSON，写入一个新文件，然后 `submit`。
3. 展示完整故事设计（人物动机、因果大纲、关键场面、结尾）给你，停下等待你的明确反馈。
4. 你明确通过后，助手才能运行对应版本的 `approve`，再生成样稿。
5. 展示样稿，第二次停下等待明确批准。不能从“继续讨论”“换个例子”推断批准。
6. 样稿批准后，按场景完成正文，执行模型预检，交付终稿和检查问题。你可选择再审或直接导出。

**manual 不是自动调用当前会话模型的隐藏接口**：提示词生成、模型输出、导入是可检查的文件交接。真实模型由当前助手承担；宿主会话的实际计费无法由此脚本读取或硬限制。对话中任何 Agent 使用本 Demo 时，都应遵循上述两次停顿，不可自我批准。

### 创建任务

```bash
python3 -m fiction_demo init --run ./runs/my-story --question '在这里填入你选好的完整问题' --target-chars 4000 --scenes 4
python3 -m fiction_demo advance --run ./runs/my-story
```

这两条命令必须在 `fiction-demo` 目录下执行。`init` **不覆盖已有目录**：如果 `runs/my-story` 已存在，会直接报错退出（不会损坏旧任务）。复用同名路径前先改路径名或手动删除旧目录。

`init` 会把当时的 `knowledge.md` 复制一份到任务的 `knowledge-snapshot.md` 并记录哈希，之后修改全局规则**不会**影响已在跑的任务。想让旧任务用上新文风规则，需要新建任务，或用 `revise` 显式重做当前阶段。

`status`/`advance` 会返回真实 `request_id`、`prompt_file`、`schema_file`。读取它们后生成 JSON，再用输出中的 ID 导入（下面尖括号为说明，需替换）：

```bash
python3 -m fiction_demo submit --run ./runs/my-story --response ./my-response.json --request-id '<status返回的request_id>'
```

生成设计后，阅读 `artifacts/design-v001.md`。**只有用户批准后**执行：

```bash
python3 -m fiction_demo approve --run ./runs/my-story --stage design --version design-v001 --note '用户明确认可故事设计'
python3 -m fiction_demo advance --run ./runs/my-story
```

同样导入样稿，阅读并得到用户批准后：

```bash
python3 -m fiction_demo approve --run ./runs/my-story --stage sample --version sample-v001 --note '用户明确认可正文写法'
python3 -m fiction_demo advance --run ./runs/my-story
```

随后按当前请求逐场生成并导入；全部场景结束后还有一个 `review` 请求。审核版本以 `status` 返回为准，不固定使用 `v001`。

## 3. 可选：接入 OpenAI 兼容 API

需要你已有且有权使用的模型服务；不会自动寻找或提取其他产品凭证。任务内容会发送至所配置服务，请确认素材可用于该服务。配置只从环境读取，不把 key 写入 state 或日志。

```bash
export FICTION_API_BASE='https://你的服务地址/v1'
export FICTION_API_KEY='你的密钥'
export FICTION_MODEL='实际可用的模型名'
python3 -m fiction_demo init --run ./runs/api-story --provider api --question '你的问题'
python3 -m fiction_demo run --run ./runs/api-story
```

接口为 `POST /chat/completions`，发送 `model/messages/max_tokens/temperature`；要求模型返回 JSON 字符串正文。不是所有推理模型或 Responses API 都兼容这些参数，本版不自动猜测协议或降级。

`run` 自动执行到下一个人工关口。设计、样稿分别用 `approve` 后，再运行 `run`。两次审核都通过后，自动完成分场景正文和预检，停在终稿可审状态。`advance` 每次只处理一个模型任务。

远端仅接受 HTTPS，本机测试可用 HTTP。拒绝重定向以避免认证头被转发。无自动网络重试，无失败时切换到假数据的兜底。

## 4. 修改、恢复与导出

### 反馈驱动修改

```bash
python3 -m fiction_demo revise --run ./runs/my-story --stage design --feedback '主角不能靠临时秘密解决问题，保留现有结尾，重做第二场的因果'
python3 -m fiction_demo advance --run ./runs/my-story
```

- 改设计：保留历史文件，撤销设计批准并使样稿、正文、终稿失效。
- 改样稿：保留已批准设计，撤销样稿批准并使后续正文、终稿失效。
- 改终稿：只在全文已就绪时执行，保留旧稿与设计/样稿批准，输出新全文及修改记录。**本版是整稿 JSON 返回，不是逐段补丁编辑；提示词要求只改相关范围，但仍可能有模型漂移，需复核。**
- 每阶段最多3轮显式修订。无自动无限润色，也不自动把所有审查建议应用到全文。
- 场景报告重大设计偏离时不接收；先取消待处理请求，再由用户明确反馈发起设计修订。不得为了通过校验直接删掉偏离报告。

### API 失败或结果不明

```bash
python3 -m fiction_demo status --run ./runs/api-story
python3 -m fiction_demo retry --run ./runs/api-story
```

`retry` 是新的显式请求，会再次预留预算，远端可能再次收费。网络超时或进程中断后不会自动重放。也可 `cancel` 取消待处理任务，不退预算；之后 `advance` 新建请求。cancel 不等于停止一个仍在运行的进程；同一任务运行中受文件锁保护，必要时先停止当前终端进程。

manual 模式 JSON 校验失败：保留 pending 和失败证据，修正结构后用同一个 request_id 导入；如果实际重新调用模型，当前宿主的消耗不受本地提交次数控制，不能把它当免费重试。

### 终稿可审，也可直接导出

```bash
python3 -m fiction_demo export --run ./runs/my-story --output ./exports/my-story.md
```

导出不需要终稿人工批准，但返回 `human_final_review: false`，不谎称已经验收。若明确认可终稿，可先 `approve --stage final --version <当前版本>`。导出仅写本地文件，不是发布或投稿授权。输出存在则拒绝覆盖。

## 5. 质量与预算边界

- 初始设计先生成2—3个不同人物选择与代价的方向，内部比较后展开一个推荐方案；不增加选题人工关口。
- 规则快照来自生文手册，并加入基于 4 篇知乎高赞短篇（约 9.7 万汉字）统计的"文风与造句"硬约束：段落中位数 15—28 字、句长中位数 15—25 字、对白每句推进事件、禁用"她终于明白/眼中闪过一丝复杂/空气凝固"等句式、比喻词每千字≤3 次。完整推导与改写对照见 `../fiction-generation-handbook/知乎高赞短篇文风与造句经验.md`。
- 这些参数是**降低模板感**的写作约束，不是"通过 AI 检测"的技巧，也不保证过稿或爆款；不随机造错字、不故意破坏逻辑。
- 使用已有生文手册的任务相关规则快照，不把全部评论塞入每次请求，也没有另建庞大知识库。
- 每场输入已批准设计、样稿、当前场景和已有正文。适合2—8场短篇；长篇会使上下文累积，本 Demo 不支持长篇高效记忆。
- 结构化校验保证字段、人物/场景引用、任务版本、审核状态；**不能证明文学质量或自动识别所有人物动机漂移**。重大偏离字段依赖模型诚实报告，模型预检也可能漏检。
- 全文程序检查汉字数偏差、完全重复长段落；模型审查结构/场景/语言，审查与人工验收分开。
- 默认约4000汉字、4场景、24次任务/调用、200000预留token、单次输出上限6000。预留采用提示词UTF-8字节数+固定开销+输出上限，是保守本地估计，**不是提供商账单，也不保证所有模型内部推理开销**。
- `reported_tokens` 只累计服务明确报告的 total_tokens；`usage_unknown_calls` 标记未知用量。失败、取消不返还预留；manual 的费用由宿主另计。
- 生成设计、样稿各一次，N场正文，模型审查一次，正常流程共 N+3 次模型任务（4场为7次），不含修改。
- 不执行全网查重、版权确认、AI检测规避或真实读者评测，不保证爆款或过稿。

## 6. 目录与经验复用

```text
fiction_demo/          状态机、提示词、API接入、命令行
  knowledge.md        来自现有生文手册与知乎高赞短篇统计的规则快照
style_check.py          正文句段与用语体检，只提示不改写
examples/fixtures.json 仅用于离线链路演示的固定输入输出
tests/                临时目录下的状态机与本机HTTP测试
runs/<任务>/
  state.json          当前进度、审批、预算、反馈与审计记录
  knowledge-snapshot.md 该任务采用的规则快照
  requests/           不可覆盖的模型任务与响应结构
  responses/          原始响应（含失败证据）
  artifacts/          带版本号的JSON及供人阅读的Markdown
  novel.md            方便阅读的合并稿；权威版本以artifacts为准
```

审核同时校验展示 Markdown 与原始 JSON 一致，防止批准的内容与实际生成输入不同。不要直接改产物冒充新版本，应使用 `revise`。

用户的每次批准与修改意见保存在 `state.json.audit`，能按作品复盘；**本版不自动把一次认可升级为长期通用经验，也尚未实现跨作品语义检索或向量库。**

## 7. 验证

```bash
python3 -B -m unittest discover -s tests -v
python3 -B verify_demo.py
```

本次39项测试全部通过。`verify_demo.py` 还会核对已保存演示的审批阻断与导出正文，并用 `style-corpus/` 的 4 篇语料回归体检脚本（要求零硬性误报），生成 `test-results.log` 和 `verification.json`。

正文写完后可以单独体检：

```bash
python3 style_check.py runs/my-story/novel.md
python3 style_check.py runs/my-story/novel.md --strict
```

报告包含汉字数、段落中位数、≤20字段落占比、句长中位数、对白字数占比、比喻词与"的"的千字密度，以及高精度陈词命中。硬性问题（陈词、超长段、抽象情绪词）可用 `--strict` 变成退出码 1；段落/句长/对白等统计越界只作提示，因为它们是风格区间，不是对错。阈值用同一批语料自身校准过，正常作者也会用"原来""突然"这类词，所以低精度词只按密度预警。

测试使用临时任务及本机 OpenAI 兼容桩，不向外部服务发送内容。覆盖完整链路、两次审核阻断、版本/展示文件篡改、旧响应拒绝、上下游失效、预算、修订上限、取消、API失败/中断/截断、未知用量、跳过终稿人工审核的导出，以及文风体检的叙述/台词分层。

真实外部模型服务需要单独配置后验证。固定示例只证明程序能运行，不是对真实模型遵循提示词、小说可读性或商业效果的验证。
