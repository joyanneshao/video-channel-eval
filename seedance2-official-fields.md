# Seedance 2.0 官方支持字段整理

来源：[火山引擎 Seedance 2.0 API 参考](https://www.volcengine.com/docs/82379/1520757?lang=zh)

接口：

```text
POST https://ark.cn-beijing.volces.com/api/v3/contents/generations/tasks
```

## 结论

官方 Seedance 2.0 支持 `generate_audio`，字段名是 snake_case。

## 请求体字段

| 字段 | 类型 / 默认值 | Seedance 2.0 支持情况 |
|---|---:|---|
| `model` | `string` | 支持。模型 ID 或 Endpoint ID |
| `content` | `object[]` | 支持。输入文本、图片、视频、音频、样片任务 ID |
| `callback_url` | `string` | 支持。任务状态变化时的回调地址 |
| `return_last_frame` | `boolean`, 默认 `false` | 支持。返回生成视频尾帧 |
| `execution_expires_after` | `integer`, 默认 `172800` | 支持。任务过期时间，范围 `[3600, 259200]` 秒 |
| `generate_audio` | `boolean`, 默认 `true` | 支持。控制是否生成与画面同步的声音 |
| `tools` | `object[]` | 仅 Seedance 2.0 系列支持。用于配置模型可调用工具 |
| `safety_identifier` | `string` | 支持。终端用户唯一标识，最长 64 字符 |
| `priority` | `integer`, 默认 `0` | 仅 Seedance 2.0 系列支持。范围 `0~9`，数值越大优先级越高 |
| `resolution` | `string`, 默认 `720p` | 支持。可选 `480p`、`720p`、`1080p`；Seedance 2.0 fast 不支持 `1080p` |
| `ratio` | `string`, 默认 `adaptive` | 支持。可选 `16:9`、`4:3`、`1:1`、`3:4`、`9:16`、`21:9`、`adaptive` |
| `duration` | `integer`, 默认 `5` | 支持。Seedance 2.0 系列范围 `[4,15]` 秒，也支持 `-1` 智能时长 |
| `seed` | `integer`, 默认 `-1` | 支持。范围 `[-1, 2^32-1]` |
| `watermark` | `boolean`, 默认 `false` | 支持。控制生成视频是否带右下角 AI 水印 |

## `content` 子字段

| 字段 | 说明 |
|---|---|
| `content.type` | 内容类型，例如 `text`、`image_url`、`video_url`、`audio_url` |
| `content.text` | 文本提示词 |
| `content.image_url.url` | 图片 URL、图片 Base64、或素材 ID，素材 ID 格式为 `asset://<ASSET_ID>` |
| `content.video_url.url` | 视频 URL 或素材 ID。仅 Seedance 2.0 系列支持输入视频 |
| `content.audio_url.url` | 音频 URL、音频 Base64、或素材 ID。仅 Seedance 2.0 系列支持输入音频 |
| `content.role` | 图片、视频、音频用途，例如 `first_frame`、`last_frame`、`reference_image`、`reference_video`、`reference_audio` |

## 官方明确不适用于 Seedance 2.0 的字段

| 字段 | 官方说明 |
|---|---|
| `draft` | 仅 Seedance 1.5 pro 支持 |
| `frames` | Seedance 2.0 系列、Seedance 1.5 pro 暂不支持 |
| `camera_fixed` | Seedance 2.0 系列暂不支持，参考图场景也不支持 |
| `service_tier` | Seedance 2.0 系列仅支持在线推理模式，不支持配置该参数 |

## 真人脸和素材说明

官方文档没有 `realFaceAssetId` 字段。

Seedance 2.0 的官方素材传入方式是通过 `content.image_url.url`、`content.video_url.url` 或 `content.audio_url.url` 传入素材 ID：

```text
asset://<ASSET_ID>
```

官方说明 Seedance 2.0 系列不支持直接上传含有真人人脸的参考图或视频。可用方案包括：

- 使用部分模型的含人脸原始产物作为输入素材
- 使用预置虚拟人像作为输入素材
- 使用已授权真人素材作为输入

