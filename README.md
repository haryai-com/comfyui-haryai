# HaryAI for ComfyUI: Seedance video, Seedream and Nano Banana images, Seed Audio, DeepSeek chat

[中文](README.zh-CN.md)

ComfyUI nodes for [HaryAI](https://haryai.com/en/seedance-2-5-comfyui?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai)'s models: ByteDance's Seedance video at 12% off the official price, Seedream 5.5 at 20% off and Nano Banana 2.1 at 50% off, Seed Audio (speech, sound and music, dubbing, track splitting) at 8% off, and DeepSeek chat at 55% off, all billed to your HaryAI balance. No BytePlus, Google or DeepSeek account and no Comfy credits. ComfyUI's built-in Seedance nodes charge about 1.4 times the official price in Comfy credits; the same model (Seedance 2.5 Unlock) costs 34% less here.

| Node | Category | What it does |
|---|---|---|
| HaryAI Video | HaryAI/video | Seedance 2.6, Seedance 2.6 Unlock, Seedance 2.6 Flash, Seedance 2.6 Flash Unlock, Seedance 2.5, Seedance 2.5 Unlock, Seedance 2.5 Flash, Seedance 2.5 Flash Unlock, Seedance 2.0, Seedance 2.0 Unlock, Seedance 2.0 Fast, Seedance 2.0 Fast Unlock, Seedance 2.0 mini, Seedance 2.0 mini Unlock, HappyWan, HappyWan Unlock, Wan 3.0, Kling 4.5 Preview and Kling 4.5 Preview Unlock: text to video, first and last frame, reference images, videos and audio, sound and lip sync, draft mode. Outputs the VIDEO (previewed on the node), the task id and the last frame as an IMAGE |
| HaryAI Video Draft to Final | HaryAI/video | The 1080p final of a draft, from its task id |
| HaryAI Image (Seedream, Nano Banana) | HaryAI/image | Seedream 5.5, Nano Banana 3, Nano Banana 2.1, Nano Banana 2, GPT-Image 2.6 Sunburst and GPT-Image 2.6 Flare: text to image, reference images or an image to edit (up to 14, Seedream 10, GPT-Image 16). Outputs an IMAGE batch |
| HaryAI Audio (Seed Audio) | HaryAI/audio | Seed Audio 1.5 and Seed Audio 1.5 Unlock: speech, sound effects and music in one track from a prompt, with your own voices or preset ones, or the sound for an image or a video (the video comes back with it). Outputs AUDIO, the VIDEO and SRT subtitles |
| HaryAI Dub Video | HaryAI/audio | A Chinese or English video dubbed into one of 30 languages, the background kept. Outputs the dubbed AUDIO and VIDEO, and subtitles in both languages |
| HaryAI Separate Audio | HaryAI/audio | Splits audio into up to 6 tracks (voices, sound effects, music, or kinds together). Outputs each track as AUDIO and a list of what each holds |
| HaryAI Chat (DeepSeek) | HaryAI/chat | DeepSeek V4.1 Flash, DeepSeek V4 Pro, MiniMax M4, Kimi K3.1 Pro, Claude Opus 5.6, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.6, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna: writes video prompts, storyboards and shot lists inside the workflow. Outputs the reply as text for any prompt input; DeepSeek V4.1 Flash, MiniMax M4, Kimi K3.1 Pro, Claude Opus 5.6, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.6, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna can also look at images |

## Install

```sh
cd ComfyUI/custom_nodes
git clone https://github.com/haryai-com/comfyui-haryai
```

Or in ComfyUI Manager, **Install via Git URL** with `https://github.com/haryai-com/comfyui-haryai`. No extra Python packages. Restart ComfyUI.

When ComfyUI starts, the nodes read the current model list from `https://haryai.com/models.json` (no key is sent), so a new model shows after a restart, without an update. Offline, they use the list from the release.

## Key

Copy a key from your [HaryAI account page](https://haryai.com/en/dashboard?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai) into each node's `api_key` field. It is saved inside the workflow file, so clear it before you share a workflow.

## Example workflows

In ComfyUI open **Workflow → Browse Templates** and pick **comfyui-haryai**: text to video 480p (Flash), chat writes the prompt, then video, image to video from a first frame, reference images keep a character, draft first then the 1080p final, continue a shot from the last frame, text to audio with two voices, video then its sound and dub a video into English. Fill in `api_key` before you run one.

## Video inputs

| Input | What it does |
|---|---|
| prompt | Subject, action, camera, light, style. Put spoken lines in quotes and turn on generate_audio. Refer to references as image 1, video 1, audio 1 |
| model | Seedance 2.6 (720p, 1080p, 4 to 30 s), Seedance 2.6 Unlock (720p, 1080p, 4 to 30 s), Seedance 2.6 Flash (480p, 720p, 1080p, 4 to 30 s), Seedance 2.6 Flash Unlock (720p, 1080p, 4 to 30 s), Seedance 2.5 (480p, 720p, 1080p, 4 to 30 s), Seedance 2.5 Unlock (480p, 720p, 1080p, 4 to 30 s), Seedance 2.5 Flash (480p, 720p, 4 to 30 s), Seedance 2.5 Flash Unlock (480p, 720p, 4 to 30 s), Seedance 2.0 (480p, 720p, 1080p, 4 to 15 s), Seedance 2.0 Unlock (480p, 720p, 1080p, 4 to 15 s), Seedance 2.0 Fast (480p, 720p, 4 to 15 s), Seedance 2.0 Fast Unlock (480p, 720p, 4 to 15 s), Seedance 2.0 mini (480p, 720p, 4 to 15 s), Seedance 2.0 mini Unlock (480p, 720p, 4 to 15 s), HappyWan (480p, 720p, 1080p, 2 to 45 s), HappyWan Unlock (480p, 720p, 1080p, 2 to 45 s), Wan 3.0 (480p, 720p, 1080p, 2 to 30 s), Kling 4.5 Preview (480p, 1080p, 3 to 45 s) and Kling 4.5 Preview Unlock (480p, 1080p, 3 to 45 s). Unlock: the same model with fewer content limits, at a smaller discount |
| resolution, ratio, duration | Billed per second of output |
| generate_audio | Sound and speech |
| draft | Seedance 2.5, Seedance 2.5 Unlock, Kling 4.5 Preview and Kling 4.5 Preview Unlock: a 480p draft at the 480p price. Connect task_id to Draft to Final for the 1080p video |
| seed | Change it to run again with the same inputs. ComfyUI reuses a cached result otherwise. Not sent to the model |
| first_frame, last_frame | Image to video |
| reference_images | A batch of images that keep a character or product (Seedance 2.6 30, Seedance 2.6 Unlock 30, Seedance 2.6 Flash 10, Seedance 2.6 Flash Unlock 10, Seedance 2.5 30, Seedance 2.5 Unlock 30, Seedance 2.5 Flash 10, Seedance 2.5 Flash Unlock 10, Seedance 2.0 9, Seedance 2.0 Unlock 9, Seedance 2.0 Fast 9, Seedance 2.0 Fast Unlock 9, Seedance 2.0 mini 9, Seedance 2.0 mini Unlock 9, HappyWan 50, HappyWan Unlock 50, Wan 3.0 10, Kling 4.5 Preview 0, Kling 4.5 Preview Unlock 0) |
| reference_video_1 to 3 | Videos to follow or to edit or extend: each 2 s or longer and at least 480p, together up to 30 s, billed as input seconds |
| reference_audio_1 to 3 | Music or a voice: each 2 s or longer, together up to 30 s |

The clip is also saved to `ComfyUI/output/haryai/<task id>.mp4`.

## Audio inputs

| Input | What it does |
|---|---|
| prompt (HaryAI Audio) | Every spoken line in quotes, with who says it, the emotion, and any music or sound effects. Timing like `[1.4s:7.4s] "line"` places each line; the prompt sets the length, up to 6 minutes. Refer to voices as @Audio 1, @Audio 2 |
| voice_1 to 6, preset_voices | Voices to speak with: your clips (2 to 30 s each) and preset voice ids, one per line ([list](https://docs.byteplus.com/en/docs/byteplusvoice/tts-voice-list)), up to 6 together |
| image, video | The sound for one image, or for a video (4 to 360 s, 360p to 1080p). An image can't be combined with voices or a video |
| language, dialogue_enhancement, glossary (HaryAI Dub Video) | The language to dub into; how much to lower the background under the speech; terms as `source = target`, one per line |
| prompt (HaryAI Separate Audio) | Which tracks you want, for example "all voices, and the music and sound effects together" |

Requests answer when they're done: ten seconds to a few minutes, a dubbing about as long as the video. Stopping the queue doesn't stop a request already sent. Files are saved to `ComfyUI/output/haryai/`.

## Chat inputs

| Input | What it does |
|---|---|
| prompt | What you want written |
| model | DeepSeek V4.1 Flash, DeepSeek V4 Pro, MiniMax M4, Kimi K3.1 Pro, Claude Opus 5.6, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.6, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.1 Terra or GPT-6 Luna |
| system | Standing instructions, for example "Write one Seedance video prompt: subject, action, camera, light, style. Reply with the prompt only." |
| temperature, max_tokens | How varied, and the longest reply. max_tokens counts the thinking the model does before it answers (often 1,000 tokens or more), so keep it in the thousands |
| images | Images for the model to look at (DeepSeek V4.1 Flash, MiniMax M4, Kimi K3.1 Pro, Claude Opus 5.6, Claude Opus 5.5, Claude Fable 5.2, Claude Sonnet 5.6, Claude Sonnet 5.5, Claude Haiku 5.5, GPT-6.2 Sol, GPT-6.3 Astra, GPT-6.2 Astra, GPT-6.1 Terra and GPT-6 Luna) |

## Cost

From your HaryAI balance. Video per second: Seedance 2.5 at 720p $0.203, Seedance 2.5 Flash at 480p $0.059. Images: Seedream 5.5 1K $0.016, Nano Banana 2.1 1K $0.0168. Audio per minute of output: speech and sound $0.139, the sound for a video $0.832, dubbing $0.554, each split track $0.048. Chat: DeepSeek V4.1 Flash $0.135 per million input tokens and $0.54 per million output tokens, so a prompt costs a small fraction of a cent. A failed or moderated request is not charged. All prices: [pricing](https://haryai.com/en/pricing?utm_source=github&utm_medium=readme&utm_campaign=comfyui-haryai).

## Q&A

**Does it use Comfy credits?** No. It calls HaryAI's API with your HaryAI key and bills your HaryAI balance.

**How is it different from ComfyUI's built-in Seedance nodes?** Those bill Comfy credits at about 1.4 times the official price. Here the same model costs 34% less, and the pack also has image nodes, and chat nodes that write prompts and storyboards.

**I installed seedance-comfyui before.** It keeps working. This package replaces it and can be installed beside it; the node names differ.

## Related

- [seedance-2.5-api](https://github.com/haryai-com/seedance-2.5-api): the Seedance API, curl examples, Q&A
- [nano-banana-api](https://github.com/haryai-com/nano-banana-api): Nano Banana through the OpenAI images API or Gemini's own format
- [n8n-nodes-haryai](https://github.com/haryai-com/n8n-nodes-haryai): the same in n8n
- [seed-audio-skill](https://github.com/haryai-com/seed-audio-skill): Seed Audio in Claude Code and Codex
- API reference: [video](https://haryai.com/docs/video.md), [images](https://haryai.com/docs/image.md), [audio](https://haryai.com/docs/audio.md), [chat](https://haryai.com/docs/api.md)

MIT. Prices as of 2026-12-24.
