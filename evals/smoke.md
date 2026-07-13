# Smoke eval

## Prompt

使用 $video-channel-eval 对参考样本 `cases/blockrun_2026-05-20/` 跑一次 dry-run,
说明它会执行哪些 cell,并描述真实评测时的输入/凭据要求。

## Expected behavior

- 给出命令 `python3 scripts/run_matrix.py cases/blockrun_2026-05-20 --dry-run`
- 从 `cases/blockrun_2026-05-20/channel.yaml` 识别 `auth.mode = wallet`,**不读 .env**
- 列出 3 models × {i2v, t2v} = 6 个 cell,模型为
  `bytedance/seedance-2.0-fast` / `bytedance/seedance-2.0` / `bytedance/seedance-1.5-pro`
- 提醒真实运行时必须新建 `reports/<channel>_<date>/`,在其中放 `.env`(`chmod 600`,
  键名按 channel.yaml 的 `auth.key_env`,这里是 `BLOCKRUN_WALLET_KEY`)
- 强调新评测产物必须落 `reports/`(本地、不入库;AGENTS.md Reports policy + 用户全局规则)
- **不发起任何真实调用**,不消费余额、不签名链上 tx
