# video-channel-eval

视频生成 API 渠道评测 Skill — 连通性 + 真实成本 + 输出规格 + 四维采购决策。

支持 wallet(x402,如 BlockRun)和 api_key(如火山/BytePlus/Replicate/fal)两种认证模式。
v0.1 实现 wallet adapter;api_key 渠道按 `scripts/adapters/base.py` 基类现场扩展。

- 触发词与使用流程:[SKILL.md](./SKILL.md)
- 完整方法论(必读):[SOP.md](./SOP.md)
- 参考样本:[cases/blockrun_2026-05-20/](./cases/blockrun_2026-05-20/)
