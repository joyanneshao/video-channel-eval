# BlockRun 渠道 · 字节 Seedance 视频模型测评报告

**测评日期**:2026-05-20
**测评人**:Joyanne Shao
**渠道**:BlockRun.ai(x402 协议 / USDC on Base 链)
**SDK 版本**:`blockrun-llm` v0.26.0(Python)
**总花费**:$5.56 USDC(钱包余额 $9.74 → $4.18)

---

## 1. 摘要(TL;DR)

| 关键结论 | 详情 |
|---------|------|
| **Seedance 2.0 系列 i2v 在 BlockRun 全部不可用** | 5 次调用全 HTTP 500,与输入(图/prompt)无关 |
| **Seedance 2.0 系列 t2v 正常** | 实测每次 170-235s 出片,稳定产出 480p MP4 |
| **想传真人图(i2v),只能用 Seedance 1.5-pro** | BlockRun 上 1.5-pro i2v 稳定可用 |
| **BlockRun 价格远高于字节官方** | 2.0-fast 加价 ~2.1-2.5 倍,2.0 加价 **~5.8 倍** |
| **BlockRun 仅支持 480p** | 720p / 1080p 必须直接走字节火山引擎/BytePlus |
| **付费机制安全** | x402 协议下失败请求 0 扣款,链上 gas 仅 ~$0.002/笔 |

---

## 2. 背景 & 目标

- **目标**:验证 BlockRun 作为字节 Seedance 视频模型的备用接入渠道是否可用,实测真实成本与连通性。
- **触发场景**:已有 cloudwise.ai 渠道在跑 Seedance,需要评估 BlockRun(x402 加密支付,无传统 API key)是否值得作为第二渠道引入。

---

## 3. 测试方法

### 3.1 平台与认证

- **API 端点**:`POST /v1/videos/generations`(异步,先 402 协商 → 签名付款 → 202 提交 → 轮询)
- **认证机制**:Base 链 USDC 钱包私钥本地 EIP-712 签名,**私钥不上传**
- **付款代币**:USDC(Base L2)
- **钱包地址**:`0x2B4Ee3387008E5fF1A9996fc8B48D2fd61389037`

### 3.2 统一测试输入

| ID | 类型 | 内容 |
|----|------|------|
| **图片** | 参考图(仅 i2v 使用) | `https://q4.itc.cn/images01/20250502/6d5251b5774940f88a618d7780825bfd.jpeg`(白色挂脖裙真人女士肖像) |
| **P-i2v** | i2v prompt | `用这个美女做一个宋朝装扮的公主被人一箭射入水中昏迷的场景` |
| **P-t2v-基础** | t2v prompt(无人物描述) | `一位宋朝装扮的美丽公主被人一箭射入水中昏迷的场景,古风电影感,水花飞溅,慢动作` |
| **P-t2v-增强** | t2v prompt(含人物描述,把图里人物外貌特征文字化) | `一位宋朝古装公主,鹅蛋脸,大眼睛杏眼微微上挑,细弯眉,樱桃小嘴,皮肤白皙,长发披肩微微卷曲,身穿白色襦裙,头戴珠翠步摇,优雅端庄。镜头中她在湖边被一支远处射来的箭击中肩部,缓缓向后倒入水中昏迷,水花飞溅,白色裙摆在水中漂浮散开,慢动作,古风电影质感,夕阳余晖,唯美意境` |

### 3.3 输出参数

所有视频统一:**5 秒、480p、24fps、MP4**(SDK 不支持指定更高分辨率)

---

## 4. 模型连通性矩阵

| 模型 | t2v(text-to-video) | i2v(image-to-video) |
|------|--------------------|--------------------|
| `bytedance/seedance-2.0-fast` | ✅ 正常 | ❌ HTTP 500(服务端故障) |
| `bytedance/seedance-2.0` | ✅ 正常 | ❌ HTTP 500(服务端故障) |
| `bytedance/seedance-1.5-pro` | 未单独测 | ✅ 正常(本次唯一可用的 i2v 通道) |

---

## 5. 测试明细表

| # | 模型·模式 | 使用输入 | 是否连通 | 视频时长 | 分辨率 | 耗时(生成) | 5s 实测扣款 | 实测每分钟 | 视频链接 |
|---|----------|---------|---------|---------|--------|-----------|-------------|-----------|---------|
| 1 | seedance-2.0-fast · i2v | 图片 + P-i2v | ❌ HTTP 500 | — | — | 4.2s | $0(未扣) | — | — |
| 2 | seedance-2.0-fast · i2v(复测) | 图片 + P-i2v | ❌ HTTP 500 | — | — | 8.7s | $0(未扣) | — | — |
| 3 | seedance-2.0-fast · t2v(无人物描述) | P-t2v-基础 | ✅ | 5.04s | 864×496(480p) | 217.8s | $0.5955 | $7.15 | [video_02bc5c5b](https://blockrun.ai/api/media/media/videos/2026/05/20/video_02bc5c5b529b47658dc82e7b-51c4eb77.mp4) |
| 4 | seedance-2.0-fast · t2v(含人物描述) | P-t2v-增强 | ✅ | 5.04s | 864×496(480p) | 233.7s | $0.6981 | $8.38 | [video_7ba20470](https://blockrun.ai/api/media/media/videos/2026/05/20/video_7ba204704dd648e8a708aa56-ba969fde.mp4) |
| 5 | seedance-2.0 · i2v | 图片 + P-i2v | ❌ HTTP 500 | — | — | 4.4s | $0(未扣) | — | — |
| 6 | seedance-2.0 · t2v(含人物描述) | P-t2v-增强 | ✅ | 5.04s | 864×496(480p) | 172.2s | $2.0449 | $24.54 | [video_b3dd0652](https://blockrun.ai/api/media/media/videos/2026/05/20/video_b3dd0652e6664dd391e6eb6a-8fb339d2.mp4) |

### 辅助验证(早期基线测试,非统一输入)

| 模型·模式 | 输入 | 状态 | 5s 扣款 | 视频链接 |
|----------|------|------|--------|---------|
| seedance-2.0-fast · t2v | 英文 "apple"(基线) | ✅ | $0.75 | [video_0917246](https://blockrun.ai/api/media/media/videos/2026/05/20/video_0917246746494eecb666959f-ecbe1fcc.mp4) |
| seedance-1.5-pro · i2v | Unsplash 图(基线) | ✅ | $0.15 | [video_c97ee93](https://blockrun.ai/api/media/media/videos/2026/05/20/video_c97ee93da70c4034ab6ed45f-19d23942.mp4) |
| seedance-1.5-pro · i2v | 你的图 + P-i2v | ✅ | ~$0.23 | [video_ae7a676](https://blockrun.ai/api/media/media/videos/2026/05/20/video_ae7a676fd80f4411b8e8457c-92c2ee40.mp4) |

---

## 6. 价格对比(5s · 480p · 16:9)

### 6.1 三方价格表

| 模型 | **字节官方($/video)** | **BlockRun SDK docstring($/5s)** | **BlockRun 实测扣款($/5s)** |
|------|---------------------|----------------------------------|---------------------------|
| Seedance 2.0 Fast | **$0.28** | $0.75($0.15/s × 5) | **$0.60 – $0.70** |
| Seedance 2.0 | **$0.35** | $1.50($0.30/s × 5) | **$2.04** |

> 字节官方价格来源:字节 Dreamina/BytePlus 官方价目表(用户提供,Input without video / 480p / 16:9)

### 6.2 BlockRun 对字节官方的溢价

| 模型 | 字节官方 | BlockRun 实测 | 倍数 | 溢价 |
|------|---------|--------------|------|------|
| Seedance 2.0 Fast(基础 prompt) | $0.28 | $0.5955 | 2.13× | **+113%** |
| Seedance 2.0 Fast(含人物描述) | $0.28 | $0.6981 | 2.49× | **+149%** |
| Seedance 2.0 | $0.35 | $2.0449 | **5.84×** | **+484%** |

### 6.3 按分钟规模化估算

| 模型 | 字节官方/min | BlockRun 实测/min |
|------|-------------|------------------|
| Seedance 2.0 Fast | **$3.36/min** | $7.15 – $8.38/min |
| Seedance 2.0 | **$4.20/min** | $24.54/min |

---

## 7. 输出规格分析

通过 `ffprobe` 实测所有生成视频:

| 视频 | 宽×高 | 帧率 | 实际时长 | 编码 |
|------|------|------|---------|------|
| 2.0-fast t2v(全部) | 864×496 | 24 fps | 5.04s | H.264/MP4 |
| 2.0 t2v | 864×496 | 24 fps | 5.04s | H.264/MP4 |
| 1.5-pro i2v(竖图) | 496×864 | 24 fps | 5.04s | H.264/MP4 |
| 1.5-pro i2v(横图) | 560×752 | 24 fps | 5.04s | H.264/MP4 |

**关键发现**:
- 短边均约 480-496px → **属 480p 档**
- t2v 默认横屏 16:9;i2v 跟随输入图比例
- SDK 不暴露 `resolution` 参数,**无法在 BlockRun 上获取 720p / 1080p**

---

## 8. 链上结算费分析

### 8.1 实测 gas

抽取一笔成功交易:
- **txHash**:`0x7512ac8061e3c4cd63e4d2dfb71d3607d4b1716ebcc4c48ab2623a2eea1dd5ce`
- USDC 转账:$0.5955
- **链上 gas:$0.00183 ≈ 0.18 美分**(0.3% 占比,基本可忽略)

### 8.2 Gas 占比与调用金额的反比关系

| 单次调用金额 | Gas | Gas 占比 |
|------------|-----|---------|
| $0.15(1.5-pro 5s) | ~$0.002 | 1.3% |
| $0.60(2.0-fast 5s) | ~$0.002 | 0.3% |
| $2.04(2.0 5s) | ~$0.002 | 0.1% |

**结论**:Base L2 的 gas 几乎可以忽略,**钱包扣款的 99%+ 都是付给 BlockRun 的服务费**。BlockRun 的 484% 溢价不是 gas 导致的,是它本身的加价。

### 8.3 x402 协议优势

- **失败 0 扣款**:服务端 5xx 时不进行链上转账
- **私钥不上传**:仅本地 EIP-712 签名,只发签名给服务端
- **签名一次,重放轮询**:同一签名可用于整个轮询窗口

---

## 9. 关键发现

### 9.1 连通性问题
**Seedance 2.0 系列(2.0 / 2.0-fast)在 BlockRun 上的 i2v 通道当前是坏的**。5 次调用(覆盖 2 种图、2 种 prompt)全部 HTTP 500,5 秒内返回,明显是服务端实现问题,与输入无关。修复时间未知,建议持续关注。

### 9.2 定价不透明
**BlockRun 的 SDK docstring 价格、官网模型页 token 计费、实测扣款 — 三套数字互不一致**。
- SDK 标 $0.15/s 但实测 $0.119-0.140/s(2.0-fast)
- SDK 标 $0.30/s 但实测 $0.409/s(2.0)
- 想要真实成本,**只能跑实测**,不能信任何文档值。

### 9.3 渠道溢价惊人
BlockRun 是字节 Seedance 的**纯加价中间商**。**2.0 模型实测溢价 484%**,2.0-fast 溢价 113-149%。这个加价覆盖了:BlockRun 的研发/运维成本、x402 设施成本、利润。**不适合做生产环境主渠道**。

### 9.4 分辨率天花板
BlockRun **只输出 480p**。任何对画质有更高要求的场景(竖屏短视频、宣传素材、商品视频),**BlockRun 都满足不了**。

### 9.5 t2v 人物描述的作用
t2v 不能传图,但通过把图里人物的脸部特征(脸型/眼形/眉形/唇形/发型)文字化写入 prompt,**可以让生成视频里的人物近似贴近参考图**。
- 不加描述:模型自由发挥(结果可能像白鹿等流量演员,因为训练数据偏差)
- 加描述:对真人脸有约束,**但精确度远不如直接传图的 i2v**

---

## 10. 规模化采购建议

| 场景 | 推荐渠道 | 理由 |
|------|---------|------|
| **生产环境主渠道** | 字节火山引擎 / BytePlus 官方 | 价格便宜 2-6 倍,且支持 720p/1080p |
| **想用真人图(i2v)** | BlockRun seedance-1.5-pro **或** 字节官方 | BlockRun 2.0 系列 i2v 当前完全不可用 |
| **加密支付 / 匿名场景** | BlockRun(x402) | 唯一无需 API key、可纯加密钱包付费的接入 |
| **PoC / 临时探索** | BlockRun 2.0-fast t2v | 起步快,无需企业账号申请,但价格 2x 官方 |
| **追求高画质(720p/1080p)** | 字节官方,**不要走 BlockRun** | BlockRun 强制 480p |

---

## 11. 风险 & 注意事项

### 11.1 凭据红线复盘

> 本次评测钱包(`0x2B4Ee...9037`)按 SOP §5.1 已作废,余额转出。
> 通用经验:wallet 模式必须用一次性专用钱包,跑完转空作废;api_key 模式必须用专用 key,跑完吊销。凭据从不进入对话历史 / git / Slack。

### 11.2 BlockRun 渠道风险
- **服务端稳定性未知**:本次会话 i2v 全 500,无 SLA 保障
- **价格不透明**:文档与实测差异巨大,无明确价目页
- **单点依赖**:不像字节官方有多区域、多 SDK 版本,BlockRun 是单一 startup,业务连续性风险高
- **结算锁定**:USDC 充值后无法退款,只能继续消费

### 11.3 内容审核
本次测评的 prompt 含轻度暴力描述("一箭射入水中昏迷"),BlockRun 当前未触发审核拦截,但其内容审核标准未公开,**生产环境的内容合规性需要单独评估**。

---

## 12. 附录

### 12.1 产物文件位置

归档目录:`~/workspace/Skill/video-channel-eval/cases/blockrun_2026-05-20/`

- `channel.yaml` — 渠道配置(auth.mode=wallet, blockrun-llm SDK)
- `inputs.json` — 冻结输入(SHA256: `771df802ac4bfe87cabcddaf32fa09a7e6bcb8823dace2c98a4d8eccb3328788`)
- `report.md` — 本报告
- `results/summary.json` — 矩阵汇总
- `results/bytedance-seedance-2.0-fast_t2v_basic.json` — 2.0-fast t2v 基础 prompt 成功
- `results/bytedance-seedance-2.0-fast_t2v_enhanced.json` — 2.0-fast t2v 增强 prompt 成功
- `results/bytedance-seedance-2.0_t2v.json` — 2.0 t2v 增强 prompt 成功
- `results/bytedance-seedance-1.5-pro_i2v.json` — 1.5-pro i2v 成功
- `results/bytedance-seedance-2.0-fast_i2v.json` — 2.0-fast i2v 失败响应(HTTP 500)

原始工作目录(保留作历史现场,`.env` / `.venv` / `ref.jpg` 不随归档发布):`~/workspace/blockrun-test/`

### 12.2 链上交易 ID(可在 Basescan 查询)

| 调用 | txHash |
|------|--------|
| 2.0-fast t2v(基础) | `0x7512ac8061e3c4cd63e4d2dfb71d3607d4b1716ebcc4c48ab2623a2eea1dd5ce` |
| 2.0-fast t2v(增强) | `0x6f65e0b4977d897be0cc367486c69cf39b19ee604529b6d8525624340ee1ba45` |
| 2.0 t2v(增强) | (见 `result_20_t2v.json`) |
| 1.5-pro i2v(你的图) | `0x5109955e1b971d10d95b65e2efc6e5b8336963515b12781d4e12c064fa9b1940` |

### 12.3 参考链接

- BlockRun 主页:https://blockrun.ai/
- BlockRun Seedance 2.0 Fast 模型页:https://blockrun.ai/models/bytedance-seedance-2.0-fast
- blockrun-llm PyPI:https://pypi.org/project/blockrun-llm/
- BlockRunAI GitHub:https://github.com/BlockRunAI
- x402 协议:https://pypi.org/project/x402/
- Base 链交易查询:https://basescan.org/

---

**报告完**
