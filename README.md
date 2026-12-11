# HaryAI for ComfyUI: Seedance video, Seedream and Nano Banana images, DeepSeek chat

[中文](README.zh-CN.md)

ComfyUI nodes for [HaryAI](https://haryai.com/en/seedance-2-5-comfyui?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai)'s models: ByteDance's Seedance video at 12% off the official price, Seedream 5.5 at 20% off and Nano Banana 2.1 at 50% off, and DeepSeek chat at 55% off, all billed to your HaryAI balance. No BytePlus, Google or DeepSeek account and no Comfy credits. ComfyUI's built-in Seedance nodes charge about 1.4 times the official price in Comfy credits; the same model (Seedance 2.5 Unlock) costs 34% less here.

| Node | Category | What it does |
|---|---|---|
| HaryAI Video | HaryAI/video | Seedance 2.5, Seedance 2.5 Unlock, Seedance 2.5 Flash, Seedance 2.5 Flash Unlock, Seedance 2.0, Seedance 2.0 Unlock, Seedance 2.0 Fast, Seedance 2.0 Fast Unlock, Seedance 2.0 mini, Seedance 2.0 mini Unlock and HappyWan: text to video, first and last frame, reference images, videos and audio, sound and lip sync, draft mode. Outputs the VIDEO (previewed on the node), the task id and the last frame as an IMAGE |
| HaryAI Video Draft to Final | HaryAI/video | The 1080p final of a draft, from its task id |
| HaryAI Image (Seedream, Nano Banana) | HaryAI/image | Seedream 5.5, Nano Banana 3, Nano Banana 2.1, Nano Banana 2, GPT-Image 2.6 Sunburst and GPT-Image 2.6 Flare: text to image, reference images or an image to edit (up to 14). Outputs an IMAGE batch |
| HaryAI Chat (DeepSeek) | HaryAI/chat | DeepSeek V4.1 Flash, DeepSeek V4 Pro, MiniMax M4, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna: writes video prompts, storyboards and shot lists inside the workflow. Outputs the reply as text for any prompt input; DeepSeek V4.1 Flash, MiniMax M4, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna can also look at images |

## Install

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/haryai-com/comfyui-haryai
```

Or in ComfyUI Manager, **Install via Git URL** with `https://github.com/haryai-com/comfyui-haryai`. No extra Python packages. Restart ComfyUI.

## Key

Copy a key from your [HaryAI account page](https://haryai.com/en/dashboard?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai) into each node's `api_key` field. It is saved inside the workflow file, so clear it before you share a workflow.

## Example workflows

In ComfyUI open **Workflow → Browse Templates** and pick **comfyui-haryai**: text to video 480p (Flash), chat writes the prompt, then video, image to video from a first frame, reference images keep a character, draft first then the 1080p final and continue a shot from the last frame. Fill in `api_key` before you run one.

## Video inputs

| Input | What it does |
|---|---|
| prompt | Subject, action, camera, light, style. Put spoken lines in quotes and turn on generate_audio. Refer to references as image 1, video 1, audio 1 |
| model | Seedance 2.5 (480p, 720p, 1080p, 4 to 30 s), Seedance 2.5 Unlock (480p, 720p, 1080p, 4 to 30 s), Seedance 2.5 Flash (480p, 720p, 4 to 30 s), Seedance 2.5 Flash Unlock (480p, 720p, 4 to 30 s), Seedance 2.0 (480p, 720p, 1080p, 4 to 15 s), Seedance 2.0 Unlock (480p, 720p, 1080p, 4 to 15 s), Seedance 2.0 Fast (480p, 720p, 4 to 15 s), Seedance 2.0 Fast Unlock (480p, 720p, 4 to 15 s), Seedance 2.0 mini (480p, 720p, 4 to 15 s), Seedance 2.0 mini Unlock (480p, 720p, 4 to 15 s) and HappyWan (480p, 720p, 1080p, 2 to 45 s). Unlock: the same model with fewer content limits, at a smaller discount |
| resolution, ratio, duration | Billed per second of output |
| generate_audio | Sound and speech |
| draft | Seedance 2.5 and Seedance 2.5 Unlock: a 480p draft at the 480p price. Connect task_id to Draft to Final for the 1080p video |
| seed | Change it to run again with the same inputs. ComfyUI reuses a cached result otherwise. Not sent to the model |
| first_frame, last_frame | Image to video |
| reference_images | A batch of images that keep a character or product (Seedance 2.5 30, Seedance 2.5 Unlock 30, Seedance 2.5 Flash 10, Seedance 2.5 Flash Unlock 10, Seedance 2.0 9, Seedance 2.0 Unlock 9, Seedance 2.0 Fast 9, Seedance 2.0 Fast Unlock 9, Seedance 2.0 mini 9, Seedance 2.0 mini Unlock 9, HappyWan 50) |
| reference_video_1 to 3 | Videos to follow or to edit or extend: each 2 s or longer and at least 480p, together up to 30 s, billed as input seconds |
| reference_audio_1 to 3 | Music or a voice: each 2 s or longer, together up to 30 s |

The clip is also saved to `ComfyUI/output/haryai/<task id>.mp4`.

## Chat inputs

| Input | What it does |
|---|---|
| prompt | What you want written |
| model | DeepSeek V4.1 Flash, DeepSeek V4 Pro, MiniMax M4, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra or GPT-6 Luna |
| system | Standing instructions, for example "Write one Seedance video prompt: subject, action, camera, light, style. Reply with the prompt only." |
| temperature, max_tokens | How varied, and the longest reply. max_tokens counts the thinking the model does before it answers (often 1,000 tokens or more), so keep it in the thousands |
| images | Images for the model to look at (DeepSeek V4.1 Flash, MiniMax M4, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna) |

## Cost

From your HaryAI balance. Video per second: Seedance 2.5 at 720p $0.203, Seedance 2.5 Flash at 480p $0.059. Images: Seedream 5.5 1K $0.016, Nano Banana 2.1 1K $0.0168. Chat: DeepSeek V4.1 Flash $0.135 per million input tokens and $0.54 per million output tokens, so a prompt costs a small fraction of a cent. A failed or moderated request is not charged. All prices: [pricing](https://haryai.com/en/pricing?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai).

## Q&A

**Does it use Comfy credits?** No. It calls HaryAI's API with your HaryAI key and bills your HaryAI balance.

**How is it different from ComfyUI's built-in Seedance nodes?** Those bill Comfy credits at about 1.4 times the official price. Here the same model costs 34% less, and the pack also has image nodes, and chat nodes that write prompts and storyboards.

**I installed seedance-comfyui before.** It keeps working. This package replaces it and can be installed beside it; the node names differ.

## Related

- [seedance-2.5-api](https://github.com/haryai-com/seedance-2.5-api): the Seedance API, curl examples, Q&A
- [nano-banana-api](https://github.com/haryai-com/nano-banana-api): Nano Banana through the OpenAI images API or Gemini's own format
- [n8n-nodes-haryai](https://github.com/haryai-com/n8n-nodes-haryai): the same in n8n
- API reference: [video](https://haryai.com/docs/video.md), [images](https://haryai.com/docs/image.md), [chat](https://haryai.com/docs/api.md)

MIT. Prices as of 2026-12-11.
