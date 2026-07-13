# inputs.json 填写规范

`inputs.json` 是某次评测的**冻结输入**。本规范摘自 SOP §1.3,违反任一条都会让评测结果失去横向可比性。

## 四条铁律

1. **一旦写入,评测全程不许改**
   - `image_url`、`prompt_i2v`、`prompt_t2v`、`duration_s` 任何一个改动 = 重新评测,前面 cell 结果作废
   - `frozen_at` 是写入时间戳,改 = 等于声明你换了输入
   - `run_matrix.py` 会算 inputs.json 的 SHA256 写入 summary.json,文件改动会让 hash 变,审计时可看出

2. **i2v 必须依赖图,t2v 必须独立成立**
   - `prompt_i2v` 用 `这个/她/这张图里的...` 指代图中元素 → 验证渠道能否真把图作为视觉锚点
   - `prompt_t2v` 不能含图指代词 → 验证渠道凭文字能不能产出对应场景
   - **场景关键词必须一致**(动作、风格、人物特征),只在"如何引用主角"上不同

3. **两条 prompt 必须语义等价**
   - 反例:i2v="宋朝公主被箭射昏" + t2v="日落海边的猫" — 完全不同场景,横向对比无意义
   - 正例:i2v="用这个美女做一个宋朝公主被人一箭射入水中昏迷的场景" + t2v="一位宋朝装扮的美丽公主被人一箭射入水中昏迷的场景,古风电影感"

4. **`duration_s` 是计费颗粒度,不是测试参数 — 第一轮锁 5**
   - 视频生成的计费基本单位 = `per video`,各家(火山官方表 / 筷子后台 / BlockRun 钱包)定义 `1 video = 5 秒`
   - **第一轮成本探针必须锁 `duration_s: 5`**,这是反推 per-video 单价的唯一干净起点
   - 想测"延长时长是否成比例加价",**新建一份 inputs.json 改 duration**(等于重新评测),不要在已有 inputs 里改
   - 想测"音频是否额外加价",同理:新一份 inputs + `channel.yaml.extra_params.generate_audio: true`

## 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `version` | string | 当前 `"1.0"`,不要改 |
| `frozen_at` | ISO8601 string | 第一次写入时填,后续锁死 |
| `image_url` | https URL | 公开可访问;建议先 curl HEAD 验证不被防盗链拦 |
| `prompt_i2v` | string | 见铁律 2 |
| `prompt_t2v` | string | 见铁律 2 |
| `duration_s` | integer | **第一轮锁 5**(铁律 4);多 duration 探针另起 inputs.json |
| `test_matrix` | array | 固定值,run_matrix.py 不读它,仅作文档记录 |

## 推荐流程

1. 选场景 → 选图(高清、构图清晰、人物特征明显)
2. 先写 `prompt_i2v`,再用"去掉对图的指代"+"补人物描述"的方式改写为 `prompt_t2v`
3. 互相对照,确保两条 prompt 描述的是**同一个场景同一个动作**
4. `cp templates/inputs.json reports/<channel>_<YYYY-MM-DD>/inputs.json`,再填值
5. 填完 `git diff`(如果有)/ 手动 review,确认无误后开跑

## 反例排查

| 症状 | 多半是哪里错了 |
|---|---|
| 同一场景下 i2v 出来的人脸跟图不像 | 渠道 i2v 实际是 t2v fallback;但你的 prompt_i2v 写得太详细把图覆盖了 |
| t2v 生成的内容跟 i2v 完全是两回事 | 两条 prompt 描述的场景关键词不一致 |
| t2v 拒绝调用("missing prompt") | 你在 prompt_t2v 里只写了"这个美女...",没有把人物特征文字化 |
| 渠道返回 `image_required` | 该模型只支持 i2v;t2v 调用预期会拿到这个错(SOP §1.2.2 表) |
| 跨渠道对比时单价对不上 | 检查 duration_s / generate_audio / resolution 是否都一致(见铁律 4) |

