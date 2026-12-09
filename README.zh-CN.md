# HaryAI 的 ComfyUI 节点：Seedance 视频、Seedream 和 Nano Banana 图片、DeepSeek 对话

[English](README.md)

在 ComfyUI 里调用 [HaryAI](https://haryai.com/zh/seedance-2-5-comfyui?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai) 的模型：字节的 Seedance 视频是官方价的 88 折，Seedream 5.5 是 8 折、Nano Banana 2.1 是 5 折，DeepSeek 对话是 45 折，费用都从 HaryAI 余额扣。不用开 BytePlus、Google 或 DeepSeek 账号，也不扣 Comfy 积分。ComfyUI 自带的 Seedance 节点按官方价的约 1.4 倍扣 Comfy 积分，同一个模型（Seedance 2.5 Unlock）在这里便宜 34%。

| 节点 | 分类 | 作用 |
|---|---|---|
| HaryAI Video | HaryAI/video | Seedance 2.5、Seedance 2.5 Unlock、Seedance 2.5 Flash、Seedance 2.5 Flash Unlock、Seedance 2.0、Seedance 2.0 Unlock、Seedance 2.0 Fast、Seedance 2.0 Fast Unlock、Seedance 2.0 mini、Seedance 2.0 mini Unlock、HappyWan：文生视频、首尾帧、参考图、参考视频和参考音频、生成声音和对口型、草稿模式。输出 VIDEO（节点上直接预览）、任务 id，以及最后一帧的 IMAGE |
| HaryAI Video Draft to Final | HaryAI/video | 用草稿的任务 id 出 1080p 成片 |
| HaryAI Image (Seedream, Nano Banana) | HaryAI/image | Seedream 5.5、Nano Banana 3、Nano Banana 2.1、Nano Banana 2、GPT-Image 2.6 Sunburst、GPT-Image 2.6 Flare：文生图，也可以放参考图或要修改的图（最多 14 张）。输出 IMAGE |
| HaryAI Chat (DeepSeek) | HaryAI/chat | DeepSeek V4.1 Flash、DeepSeek V4 Pro、MiniMax M4、Claude Opus 5.5、Claude Fable 5.2、Claude Sonnet 5.5、Claude Haiku 5.5、GPT-6.2 Sol、GPT-6.2 Astra、GPT-6.1 Terra、GPT-6 Luna：在工作流里写视频提示词、分镜和镜头表，回复以文本输出，可以接到任何提示词输入上。DeepSeek V4.1 Flash、MiniMax M4、Claude Opus 5.5、Claude Fable 5.2、Claude Sonnet 5.5、Claude Haiku 5.5、GPT-6.2 Sol、GPT-6.2 Astra、GPT-6.1 Terra、GPT-6 Luna 还能看图 |

## 安装

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/haryai-com/comfyui-haryai
```

也可以在 ComfyUI Manager 里选 **Install via Git URL**，填写 `https://github.com/haryai-com/comfyui-haryai`。不需要额外安装 Python 包。安装后重启 ComfyUI。

## Key

在 [HaryAI 账户页](https://haryai.com/zh/dashboard?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai) 复制 key，填写到每个节点的 `api_key`。key 会存进工作流文件，分享工作流之前记得清空。

## 示例工作流

在 ComfyUI 里打开 **Workflow → Browse Templates**，选择 **comfyui-haryai**。里面有：用 Flash 出 480p 文生视频、先让 DeepSeek 写提示词再生成视频、用首帧做图生视频、用参考图保持角色一致、先出草稿再出 1080p 成片，以及用上一段的最后一帧接着拍。运行前先填写 `api_key`。

## 视频节点的输入

| 输入 | 作用 |
|---|---|
| prompt | 主体、动作、镜头、光线、风格。台词写在引号里，并打开 generate_audio。用 图片1、视频1、音频1 指代参考素材 |
| model | Seedance 2.5（480p、720p、1080p，4 到 30 秒）、Seedance 2.5 Unlock（480p、720p、1080p，4 到 30 秒）、Seedance 2.5 Flash（480p、720p，4 到 30 秒）、Seedance 2.5 Flash Unlock（480p、720p，4 到 30 秒）、Seedance 2.0（480p、720p、1080p，4 到 15 秒）、Seedance 2.0 Unlock（480p、720p、1080p，4 到 15 秒）、Seedance 2.0 Fast（480p、720p，4 到 15 秒）、Seedance 2.0 Fast Unlock（480p、720p，4 到 15 秒）、Seedance 2.0 mini（480p、720p，4 到 15 秒）、Seedance 2.0 mini Unlock（480p、720p，4 到 15 秒）、HappyWan（480p、720p、1080p，2 到 45 秒）。Unlock 是同一个模型的内容限制更少的版本，折扣小一些 |
| resolution、ratio、duration | 按输出秒数计费 |
| generate_audio | 生成声音和台词 |
| draft | Seedance 2.5、Seedance 2.5 Unlock 支持：按 480p 的价格先出一版 480p 草稿，把 task_id 接到 Draft to Final 出 1080p |
| seed | 输入不变但想重新生成时修改它。不修改的话 ComfyUI 会直接用缓存的结果。不会传给模型 |
| first_frame、last_frame | 图生视频 |
| reference_images | 一批保持角色或商品一致的参考图（Seedance 2.5 最多 30 张、Seedance 2.5 Unlock 最多 30 张、Seedance 2.5 Flash 最多 10 张、Seedance 2.5 Flash Unlock 最多 10 张、Seedance 2.0 最多 9 张、Seedance 2.0 Unlock 最多 9 张、Seedance 2.0 Fast 最多 9 张、Seedance 2.0 Fast Unlock 最多 9 张、Seedance 2.0 mini 最多 9 张、Seedance 2.0 mini Unlock 最多 9 张、HappyWan 最多 50 张） |
| reference_video_1 到 3 | 要照着做、或者要修改、续写的视频：每段至少 2 秒、至少 480p，合计不超过 30 秒，按输入秒数计费 |
| reference_audio_1 到 3 | 音乐或人声：每段至少 2 秒，合计不超过 30 秒 |

成片也会存到 `ComfyUI/output/haryai/<任务 id>.mp4`。

## 对话节点的输入

| 输入 | 作用 |
|---|---|
| prompt | 要写的内容 |
| model | DeepSeek V4.1 Flash、DeepSeek V4 Pro、MiniMax M4、Claude Opus 5.5、Claude Fable 5.2、Claude Sonnet 5.5、Claude Haiku 5.5、GPT-6.2 Sol、GPT-6.2 Astra、GPT-6.1 Terra、GPT-6 Luna |
| system | 固定的要求，例如「写一段 Seedance 视频提示词：主体、动作、镜头、光线、风格。只回复提示词。」 |
| temperature、max_tokens | 回复的变化程度和最长长度。max_tokens 包括模型回答前的思考（常常超过 1000 token），所以设成几千 |
| images | 让模型看的图片（DeepSeek V4.1 Flash、MiniMax M4、Claude Opus 5.5、Claude Fable 5.2、Claude Sonnet 5.5、Claude Haiku 5.5、GPT-6.2 Sol、GPT-6.2 Astra、GPT-6.1 Terra、GPT-6 Luna） |

## 费用

从 HaryAI 余额扣费。视频按秒：Seedance 2.5 720p 每秒 $0.203，Seedance 2.5 Flash 480p 每秒 $0.059。图片：Seedream 5.5 1K 每张 $0.016、Nano Banana 2.1 1K 每张 $0.0168。对话：DeepSeek V4.1 Flash 每百万输入 token $0.135，每百万输出 token $0.54，写一段提示词花不到一美分。失败或审核没过的请求不扣费。全部价格见 [价格页](https://haryai.com/zh/pricing?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai)。

## 常见问题

**会扣 Comfy 积分吗？** 不会。节点用你的 HaryAI key 调用 HaryAI 的接口，从 HaryAI 余额扣费。

**和 ComfyUI 自带的 Seedance 节点有什么区别？** 自带节点按官方价的约 1.4 倍扣 Comfy 积分。这里同一个模型便宜 34%，这个节点包还有图片节点，以及写提示词和分镜的对话节点。

**以前装过 seedance-comfyui 怎么办？** 它可以继续用。这个包取代了它，两个可以同时安装，节点名称不同。

## 相关

- [seedance-2.5-api](https://github.com/haryai-com/seedance-2.5-api)：Seedance 的接口、curl 示例和常见问题
- [nano-banana-api](https://github.com/haryai-com/nano-banana-api)：用 OpenAI 图片接口或 Gemini 原生格式调用 Nano Banana
- [n8n-nodes-haryai](https://github.com/haryai-com/n8n-nodes-haryai)：在 n8n 里用
- 接口文档：[视频](https://haryai.com/docs/video.md)、[图片](https://haryai.com/docs/image.md)、[对话](https://haryai.com/docs/api.md)

MIT 许可。价格截至 2026-12-09。
