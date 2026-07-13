# <CHANNEL_DISPLAY_NAME> 渠道 · <MODEL_FAMILY> 视频模型测评报告

**测评日期**:<YYYY-MM-DD>
**测评人**:<TESTER>
**渠道**:<CHANNEL_DISPLAY_NAME>(<AUTH_MODE,例:x402 协议 / USDC on Base 链 或 api_key + Bearer>)
**SDK 版本**:<SDK_NAME> v<SDK_VERSION>
**总花费**:<TOTAL_SPENT> <CURRENCY>(余额 <BAL_BEFORE> → <BAL_AFTER>)

---

## 1. 摘要(TL;DR)

| 关键结论 | 详情 |
|---------|------|
| <KEY_FINDING_1_HEADLINE> | <KEY_FINDING_1_DETAIL> |
| <KEY_FINDING_2_HEADLINE> | <KEY_FINDING_2_DETAIL> |
| <KEY_FINDING_3_HEADLINE> | <KEY_FINDING_3_DETAIL> |
| <KEY_FINDING_4_HEADLINE> | <KEY_FINDING_4_DETAIL> |
| <KEY_FINDING_5_HEADLINE> | <KEY_FINDING_5_DETAIL> |
| <KEY_FINDING_6_HEADLINE> | <KEY_FINDING_6_DETAIL> |

---

## 2. 背景 & 目标

- **目标**:<EVAL_GOAL,例:验证 X 渠道作为 Y 模型的备用接入渠道是否可用,实测真实成本与连通性>
- **触发场景**:<WHY_NOW,例:已有 A 渠道在跑 Y 模型,需要评估 B 渠道(成本/合规/SLA 维度)是否值得引入>

---

## 3. 测试方法

### 3.1 平台与认证

- **API 端点**:<ENDPOINT_SUMMARY,例:POST /v1/videos/generations(异步,402 协商 → 签名付款 → 202 提交 → 轮询)>
- **认证机制**:<AUTH_DESCRIPTION,例:Base 链 USDC 钱包私钥本地 EIP-712 签名 / Bearer API key + Base URL>
- **凭据标识**:<WALLET_ADDR_OR_API_KEY_MASKED,例:0x2B4E...9037 或 vol_***_xx12>

### 3.2 统一测试输入(inputs.json 冻结值)

| ID | 类型 | 内容 |
|----|------|------|
| **图片** | 参考图(仅 i2v 使用) | `<IMAGE_URL>` |
| **P-i2v** | i2v prompt | `<PROMPT_I2V>` |
| **P-t2v** | t2v prompt | `<PROMPT_T2V>` |
| **P-t2v-变体**(可选) | t2v 增强版 | `<PROMPT_T2V_VARIANT_2_OR_DELETE>` |

### 3.3 输出参数

所有视频统一:**<DURATION_S> 秒、<TARGET_RESOLUTION>、<FPS> fps、<CONTAINER>**(SDK 是否支持指定更高分辨率:<YES|NO>)

---

## 4. 模型连通性矩阵

| 模型 | t2v(text-to-video) | i2v(image-to-video) |
|------|--------------------|--------------------|
| `<MODEL_1>` | <✅\|❌_HTTP_CODE> | <✅\|❌_HTTP_CODE> |
| `<MODEL_2>` | <✅\|❌_HTTP_CODE> | <✅\|❌_HTTP_CODE> |
| `<MODEL_3>` | <✅\|❌_HTTP_CODE> | <✅\|❌_HTTP_CODE> |

---

## 5. 测试明细表

| # | 模型·模式 | 使用输入 | **能力探测** | 是否连通 | 视频时长 | 分辨率 | 耗时(生成) | <DURATION_S>s 实测扣款 | 实测每分钟 | 上游官方对照价 | 溢价 | 视频链接 |
|---|----------|---------|------------|---------|---------|--------|-----------|----------------------|-----------|--------------|------|---------|
| 1 | `<MODEL>` · <MODE> | <INPUT_REF> | <SUPPORTED\|ONLY_I2V\|ONLY_T2V\|PARAM_ERROR\|RETRY> | <✅\|❌_HTTP_CODE> | <DUR>s | <W>×<H> | <ELAPSED>s | <COST> | <COST_PER_MIN> | <OFFICIAL_PRICE> | <MULTIPLIER>× | <VIDEO_URL_OR_-> |
| 2 | ... | | | | | | | | | | | |

(逐行补齐每个 cell)

---

## 6. 价格对比(per-video USD,5s · `generate_audio=false`)

> 数据源:`price_catalog.yaml`(用 `python3 scripts/price_catalog.py dump` 渲染);
> per-video 口径锁定:**1 video = 5 秒**,纯视频成本(无音频),同分辨率档下 ratio 不影响价格。

### 6.1 跨渠道 pivot(模型 × 分辨率)

按档位横向直接对比 — 同档位放同一行,以**上游官方**为基准。

| 渠道 · 模型(输入模式) | 480p | 720p | 1080p | 数据源 |
|---|---:|---:|---:|---|
| <UPSTREAM_CHANNEL>·<MODEL_OFFICIAL_FAST>(基准) | $<V> | $<V> | $<V> | doc |
| <UPSTREAM_CHANNEL>·<MODEL_OFFICIAL_FULL>(基准) | $<V> | $<V> | $<V> | doc |
| **<NEW_CHANNEL>**·<MODEL_FAST>(<INPUT_TYPE>) | **$<V>**(<PCT_VS_OFFICIAL>%) | <V or "未测"> | <V or "未测"> | measured_backend / measured_wallet |
| **<NEW_CHANNEL>**·<MODEL_FULL>(<INPUT_TYPE>) | **$<V>**(<PCT_VS_OFFICIAL>%) | <V or "未测"> | <V or "未测"> | 同 |

> 自动渲染:`python3 scripts/price_catalog.py dump`;跨两渠道对比:`python3 scripts/price_catalog.py compare <NEW_CHANNEL> <UPSTREAM>`

### 6.2 价格透明度

| 维度 | 评价 |
|---|---|
| 文档列出 per-video 单价 | <✅ / ❌ 文档未列> |
| API 返回字段(token / billing field)可用于反推扣款? | <✅ 可信 / ❌ 不可信(说明:如筷子两次同输入 token 都 49761 但扣款不同)> |
| **唯一可信源** | <doc 官方表 / 后台扣款 / 链上 tx 任一> |
| 多次同条件方差(N≥3) | <STD_DEV_DESC 或 "未测,V2 探针补"> |

### 6.3 按分钟规模化(per-video × 12)

只要 per-video 单价锁定 5s/audio=false,**分钟成本 = 单价 × 12,比例完全相同**,不再单独列表。需要按分钟报价时直接 ×12。

### 6.4 待补 V2 探针(本轮第一轮成本探针未覆盖)

- **延长 duration 是否成比例加价**(同模型同分辨率跑 1×5s + 1×15s 看是否 3 倍)
- **generate_audio=true 的溢价**(同 cell 加一次 audio=true,看溢价)
- **多次方差**(同 cell 跑 ≥3 次,看 std)

---

## 7. 输出规格分析(ffprobe 实测)

| 视频 | 宽×高 | 帧率 | 实际时长 | 编码 |
|------|------|------|---------|------|
| <MODEL_MODE_1> | <W>×<H> | <FPS> fps | <DUR>s | <CODEC> |
| <MODEL_MODE_2> | <W>×<H> | <FPS> fps | <DUR>s | <CODEC> |

**关键发现**:
- <RESOLUTION_FINDING,例:短边均约 480-496px → 属 480p 档>
- <ASPECT_RATIO_FINDING>
- <SDK_CAP_FINDING,例:SDK 不暴露 resolution 参数,无法获取 720p/1080p>

---

## 8. 结算分析

> **本章双模式按需删减**:
> - **wallet 模式**:保留全章,验证链上结算
> - **api_key 模式**:替换为"账单核验",对照账单 dashboard / 导出文件 vs 实测扣款

### 8.1 实测 gas / 账单(抽样)

抽取一笔成功交易/账单:
- **凭证**:<TX_HASH_OR_BILLING_ID>
- **本次扣款**:<USDC_AMOUNT_OR_BILLING_AMOUNT>
- **附加成本**:<GAS_USD_OR_PROCESSING_FEE>(<占比>)

### 8.2 单价反比关系(wallet 才有意义)

| 单次调用金额 | Gas | Gas 占比 |
|------------|-----|---------|
| <SMALLEST_CALL_USD> | <GAS_USD> | <PCT>% |
| <MID_CALL_USD> | <GAS_USD> | <PCT>% |
| <LARGEST_CALL_USD> | <GAS_USD> | <PCT>% |

**结论**:<GAS_ANALYSIS_OR_BILLING_ACCURACY_VERDICT>

### 8.3 协议/计费优势

- <PROTOCOL_ADVANTAGE_1>
- <PROTOCOL_ADVANTAGE_2>

---

## 9. 关键发现

### 9.1 <FINDING_CATEGORY_1,如:连通性问题>
<FINDING_1_DETAIL>

### 9.2 <FINDING_CATEGORY_2,如:定价透明度>
<FINDING_2_DETAIL>

### 9.3 <FINDING_CATEGORY_3,如:渠道溢价>
<FINDING_3_DETAIL>

### 9.4 <FINDING_CATEGORY_4,如:分辨率天花板>
<FINDING_4_DETAIL>

### 9.5 <FINDING_CATEGORY_5,如:i2v vs t2v 质量差异>
<FINDING_5_DETAIL>

---

## 10. 规模化采购建议(SOP §4.3.4 四维框架)

| 建议类型 | 推荐 | 理由 |
|---------|-----|------|
| **主渠道(生产环境)** | <PRIMARY_CHANNEL> | <RATIONALE> |
| **备用渠道(灾备/分流)** | <BACKUP_CHANNEL> | <RATIONALE> |
| **场景化建议** | <SCENARIO_RECOMMENDATIONS,如:i2v 真人图→X / 加密支付→Y / 高清→Z> | <RATIONALE> |
| **明确不推荐** | <NOT_RECOMMENDED_FOR_SCENARIOS> | <RATIONALE> |

### 10.x 标准化决策表(SOP §4.3.5)

| 维度 | 子项 | <CHANNEL_A> | <CHANNEL_B> | <UPSTREAM_OFFICIAL,基准> |
|------|------|--------|--------|----------------|
| **价格** | <DURATION_S>s 实测($) | <V> | <V> | <V> |
| | 每分钟($) | <V> | <V> | <V> |
| | 溢价倍数 | <×N> | <×N> | 1.00× |
| | 价格透明度 | <✅/⚠️/❌> | | — |
| **连通性** | i2v 可用率 | <SUCC/TOTAL(PCT%)> | | |
| | t2v 可用率 | <SUCC/TOTAL(PCT%)> | | |
| | 能力实测 | <双支持/仅i2v/仅t2v/双不可> | | |
| **质量** | 实际分辨率 | <W>×<H>(<P>p) | | |
| | 平均出片速度(s) | <V> | | |
| | 失败率 | <PCT>% | | |
| **接入** | 认证方式 | <wallet \| api_key> | | |
| | Base URL | <URL_OR_NULL> | | |
| | 是否需企业账号 | <是/否> | | |
| | 失败是否扣款 | <否(x402)/ 实测_> | | |
| | SLA / 客服 | <DESC> | | |
| **综合** | 主渠道推荐 | <✅/⚠️/❌> | <✅/⚠️/❌> | — |
| | 备用渠道推荐 | <✅/⚠️/❌> | <✅/⚠️/❌> | — |
| | 场景适配 | <i2v / t2v / 加密 / 高清 / PoC> | | |

---

## 11. 风险 & 注意事项

> 凭据红线:**wallet 跑完转空作废;api_key 跑完吊销**。详见 SOP §5.1。

### 11.1 渠道服务风险
- <RISK_1>
- <RISK_2>

### 11.2 内容审核
<CONTENT_MODERATION_NOTES>

### 11.3 数据可信度复核
<DATA_TRUST_NOTES,引用 SOP §5.2 红线表逐条校验结果>

---

## 12. 附录

### 12.1 产物文件位置

`reports/<channel>_<YYYY-MM-DD>/`:
- `inputs.json` — 冻结输入(SHA256: `<INPUTS_SHA256>`)
- `channel.yaml` — 渠道配置
- `results/<MODEL>_<MODE>.json` — 每 cell 一份
- `results/summary.json` — 汇总
- `report.md` — 本报告

### 12.2 结算凭证

| 调用 | 凭证 |
|------|------|
| <MODEL>·<MODE> | `<TX_HASH_OR_BILLING_ID>` |
| <MODEL>·<MODE> | `<TX_HASH_OR_BILLING_ID>` |

### 12.3 参考链接

- 渠道主页:<CHANNEL_HOMEPAGE>
- SDK 包页:<SDK_HOMEPAGE>
- 上游官方价目表:<UPSTREAM_PRICING_PAGE>
- 链上交易查询(wallet 模式):<BASESCAN_OR_OTHER_EXPLORER>

---

**报告完**
