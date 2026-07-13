---
name: video-channel-eval
description: |
  视频模型渠道评测(连通性 + 真实成本 + 输出规格 + 四维采购决策)。
  触发词:评测视频模型渠道、测一下 X 渠道的视频模型、video channel eval、evaluate video API channel。
  支持两种认证:wallet(x402,如 BlockRun)和 api_key(如火山/BytePlus/Replicate/fal)。
  v0.1 实现 wallet adapter;api_key 渠道请按 scripts/adapters/base.py 基类现场实现。
argument-hint: "<reports-dir-or-channel-id> [--dry-run|--resume|--matrix-only|--report-only]"
user-invocable: true
allowed-tools:
  - Bash(python3:*)
  - Bash(ffprobe:*)
  - Bash(ls:*)
  - Bash(cat:*)
  - Bash(mkdir:*)
  - Bash(cp:*)
  - Bash(chmod:*)
  - Read
  - Write
  - Glob
  - Grep
---

# Video Channel Eval

把一个新的视频生成 API 渠道按 SOP 的五步法跑一遍,产出可用于采购决策的报告。

## Use When

- 评估一个**新视频生成渠道**(BlockRun / 火山引擎 / Replicate / fal.ai 等)是否值得引入
- 验证渠道宣称的**连通性、价格、输出规格**是否属实(SOP §5.2:永远不要信渠道文档)
- 在已有渠道与候选渠道之间做**横向对比**,产出四维采购决策表(SOP §4.3)
- 探测某个模型在某渠道上**真实支持哪些模式**(i2v/t2v),不依赖文档声明

## Workflow

对应 SOP 五步;详细方法论见 [`SOP.md`](./SOP.md)。

1. **确认输入**(SOP §1):跟用户确认目标渠道 + 模型清单。从 `templates/inputs.json` 复制一份到 `reports/<channel>_<YYYY-MM-DD>/inputs.json`,填入图片直链、`prompt_i2v`(依赖图)、`prompt_t2v`(语义等价但独立)、`duration_s`。**inputs 一旦冻结不许改**。
2. **写 channel.yaml + 准备凭据**(SOP §1.5 / §1.4):复制 `templates/channel.yaml`,填渠道 ID、认证模式(wallet 或 api_key)、SDK 包名、模型清单、计费追踪方式。凭据写入 `reports/<…>/.env` 并 `chmod 600`(`.env` 已被 .gitignore)。**api_key 渠道发布前先用一次非法请求测失败是否扣款**(SOP §3.1.2)。
3. **跑矩阵 + 能力探测**(SOP §3.1.4):

   **3.1 第一轮 = 成本探针(锁定计费基本单元)**

   🔴 红线:第一轮目的是**反推单位成本**,所以必须锁定计费基本单元才能干净对比:

   | 维度 | 锁定值 | 理由 |
   |---|---|---|
   | 时长 | **5 秒**(不可变) | 视频生成的计费基本单位 = `per video`,各家定义 1 video = 5 秒。变了就不能反推单价 |
   | `generate_audio` | **false** | 排除非视频成本(音频是可选项,混进来污染价格) |
   | 输入模式 | **i2v + t2v 必跑全**(SOP §1.2.1) | 见红线 3.2 |

   **唯一变化的维度**:`模型/模式` × `分辨率`(共两轴)

   **分辨率优先级**:**480p 全 cell 跑完 → 720p 全 cell 跑完 → 1080p 全 cell 跑完**。先拿最低档基线,逐级抬。某档不支持/失败不要强行往上推。

   **3.2 i2v / t2v 输入模式红线**

   🔴 `i2v` / `t2v` 是评测时的"输入模式"维度,**不是渠道侧的模型/模式命名**。

   渠道可能用任何方式给模型/模式命名(`fast/pro`、`turbo/hd`、`image2video/text2video`、`v1/v2`、`model-A/B`...)。**这些名字不能作为测试依据**。无论候选模型/模式叫什么、文档怎么说支持谁,**每一个都必须打两枪**:
   - **i2v 那一枪**:传图 + `prompt_i2v` → 看返不返视频
   - **t2v 那一枪**:不传图 + `prompt_t2v` → 看返不返视频

   从**两次响应反推真实能力**(SOP §1.2.2),不要听渠道说支持谁。哪怕模型叫 `image2video` 看起来"明显只是 i2v",也要打 t2v 那一枪 — 也许它其实也能 t2v、也许它会拒绝(进一步证明只支持 i2v)。

   **Smoke 也不豁免** — 失败 0 扣款的渠道(x402 / 多数 api_key 渠道)跑两枪几乎无额外风险;真的预算紧也至少跑同模型的 i2v + t2v 各 1 次,**不能跳 mode**。

   如果用户主动要求"只测 i2v 单 cell"或"只测 t2v 单 cell",必须先用一句话提示"这违反 SOP §1.2.1/§1.2.2 红线,会让连通性矩阵不完整"再确认。

   **3.3 执行**

   ```bash
   # dry-run 先把计划摆给用户,得到 ack 再真跑
   python3 scripts/run_matrix.py reports/<channel>_<YYYY-MM-DD> --dry-run

   # 真跑(失败响应按 SOP §1.2.2 关键词分类为 SUPPORTED / ONLY_I2V / ONLY_T2V / PARAM_ERROR / RETRY)
   python3 scripts/run_matrix.py reports/<channel>_<YYYY-MM-DD>

   # 中断后续跑
   python3 scripts/run_matrix.py reports/<channel>_<YYYY-MM-DD> --resume
   ```
4. **验证 + 报告**(SOP §3.1.5 / §4):
   ```bash
   # 验证视频规格 + 计费源对照
   python3 scripts/verify.py reports/<channel>_<YYYY-MM-DD>

   # 把本次价格写入跨渠道价格目录 price_catalog.yaml
   python3 scripts/price_catalog.py add reports/<channel>_<YYYY-MM-DD>

   # 渲染价格对比表(给报告 §6 用)
   python3 scripts/price_catalog.py dump
   python3 scripts/price_catalog.py compare <new_channel> volcengine
   ```
   对所有成功视频跑 ffprobe(SOP §2.3),wallet 模式还会查 Basescan 拿 USDC 转账 + gas。然后复制 `templates/report.md` 到 `reports/<…>/report.md`,按测试明细 + 四维采购决策表(SOP §4.3.5)填写。

   **计费源以渠道后台为准,不信 API 返回的 token 字段**(筷子那次就被坑过 — 同输入两次 token 都是 49761 但实际扣款不同)。需要用户从后台告诉实际扣款,再回填到 `result.json.backend_charge` 字段。
5. **红线复盘**(SOP §5):wallet 钱包余额转出作废,api_key 跑完吊销。归档 reports 目录,**不发布**(reports 已被 .gitignore)。

## Output

每次评测产物落 `reports/<channel>_<YYYY-MM-DD>/`(本地,不入库):
- `channel.yaml` — 本次渠道配置
- `inputs.json` — 冻结的输入(图 + prompt_i2v + prompt_t2v + duration)
- `.env` — 凭据,chmod 600
- `results/<safe(model)>_<mode>.json` — 每个 cell 一份,含 status/elapsed/cost_delta/capability/raw_response
- `results/summary.json` — 矩阵汇总(inputs_sha256, capabilities, total_spent)
- `report.md` — 给采购/老板看的最终报告,含四维决策表

参考样本:[`cases/blockrun_2026-05-20/`](./cases/blockrun_2026-05-20/) 是 BlockRun · 字节 Seedance 的实测归档,可对照学习字段结构和报告写法。

## 目录约定

| 目录 | 用途 | 入库? |
|---|---|---|
| `reports/` | 运行时评测产物落点 | **否**(.gitignore;仅保 `.gitkeep`,符合 AGENTS.md Safety:do not publish generated reports) |
| `cases/` | 发布的参考样本(如 blockrun_2026-05-20) | 是 |
| `templates/` | 空白模板(inputs.json / channel.yaml / report.md) | 是 |
| `price_catalog.yaml` | 跨渠道 per-video 价格目录(USD 口径统一);用 `scripts/price_catalog.py` 维护 | 是 |
| `scripts/` | run_matrix.py / verify.py / adapters/ | 是 |

## api_key 渠道扩展指南

v0.1 只实现了 `adapters/wallet_x402.py`(x402 钱包模式)。接入 api_key 渠道时:

1. 在 `scripts/adapters/` 下新建 `<channel>.py`,继承 `ChannelAdapter`,实现:
   - `call(model, mode, inputs) -> CallResult` — 提交请求 + 轮询出视频 URL;失败抛 `AdapterError`
   - `get_cost_baseline() -> CostBaseline` — 调渠道的账单 API,**禁止用 SDK 缓存值**(SOP §5.1)
2. 在 `scripts/adapters/base.py` 的 `adapter_from_channel_yaml` 工厂里把 `auth_mode == "api_key"` 分支改成派发到你的新 adapter
3. **关键红线**(SOP §1.4.2 + §3.1.2):接入前一定要先发一次非法请求,实测渠道**失败是否扣款**(不像 x402 协议有 0 扣款保证)。结果写回 `channel.yaml.cost_tracking.fail_charges`
4. 参考 `wallet_x402.py` 的 lazy import + 错误分类模式

## 凭据红线(SOP §5.1 摘要)

- **专用凭据**:wallet 用一次性专用钱包,api_key 申请独立 key(都不能复用生产凭据)
- **`.env` 权限**:`chmod 600 reports/<…>/.env`;`.gitignore` 已排除
- **跑完作废**:wallet 余额转出钱包,api_key 在控制台吊销
- **凭据不进对话历史**:避免 cat .env、把私钥贴对话
- **失败扣款行为**:wallet 模式 x402 协议保证失败 0 扣款;api_key 模式必须先实测

完整方法论见 [`SOP.md`](./SOP.md)。
