"""HaryAI's models as ComfyUI nodes: video (Seedance, Volcengine / BytePlus
ModelArk format), images (Seedream, Nano Banana, GPT-Image, OpenAI images format) and
chat (DeepSeek, Claude, GPT, MiniMax, OpenAI chat completions).

Standard library plus what ComfyUI ships (torch, numpy, PIL, av). The key is
the node's api_key field (saved inside the workflow file). The models and
their limits are in models.py, generated from HaryAI's catalog. API reference:
https://haryai.com/docs/video.md, https://haryai.com/docs/image.md and
https://haryai.com/docs/api.md
"""
import base64
import io
import json
import os
import time
import urllib.error
import urllib.request
import uuid
import wave

import numpy as np
import torch
from PIL import Image

import folder_paths

from .models import CHAT, IMAGE, VIDEO

API = "https://api.haryai.com"
VIDEO_BASE = API + "/api/v3"
NO_KEY = "Fill in api_key with your HaryAI key from https://haryai.com/en/dashboard"
KEY_TIP = "Your HaryAI key. It is saved in the workflow file: clear it before you share one."
SEED_TIP = "Change it to run again with the same inputs (ComfyUI reuses cached results otherwise). Not sent to the model."

RESOLUTIONS = [r for r in ("480p", "720p", "1080p") if any(r in m["resolutions"] for m in VIDEO.values())]
DRAFT_MODELS = [name for name, m in VIDEO.items() if m["draft"]]
RATIOS = ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"]
# Each reference video or audio clip is at least 2 s; each, and each kind
# together, at most the model's references["seconds"] (2.5: 30, 2.0: 15);
# a reference video has 409,600 to 8,295,044 pixels (854x480 is enough).
REF_MIN_SECONDS = 2
REF_MIN_PIXELS, REF_MAX_PIXELS = 409_600, 8_295_044
# Reference files go inline as data URIs; keep the request well under the
# 64 MB some proxies refuse.
REF_MAX_BYTES = 45 * 1024 * 1024

IMAGE_SIZES = [s for s in ("1K", "1.5K", "2K", "4K") if any(s in m["sizes"] for m in IMAGE.values())]
IMAGE_RATIOS = ["1:1", "3:4", "4:3", "9:16", "16:9", "2:3", "3:2", "21:9"]
MAX_IMAGES = 14
# Models sized in pixels (dialect "size", Seedream): pixels per size at 1:1;
# 1.5K stays under the 2.61 MP price step.
SIZE_PIXELS = {"1K": 1024 * 1024, "1.5K": 2_330_000, "2K": 2048 * 2048}


def _interrupted():
    try:
        import comfy.model_management as mm
        mm.throw_exception_if_processing_interrupted()
    except ImportError:
        pass


def _key(api_key):
    key = (api_key or "").strip()
    if not key:
        raise ValueError(NO_KEY)
    return key


def _request(method, url, key, body=None, timeout=60, content_type="application/json"):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {key}", "Content-Type": content_type, "User-Agent": "comfyui-haryai"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def _jpeg(image):
    """One ComfyUI IMAGE (H, W, C float 0..1) as JPEG bytes."""
    arr = np.clip(image.cpu().numpy() * 255.0, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).convert("RGB").save(buf, format="JPEG", quality=95)
    return buf.getvalue()


def _data_uri(image):
    return "data:image/jpeg;base64," + base64.b64encode(_jpeg(image)).decode()


def _video_output(path):
    try:
        from comfy_api.input_impl import VideoFromFile
        return VideoFromFile(path)
    except ImportError:  # older ComfyUI without a VIDEO type
        return path


def _video_bytes(video, index):
    """A ComfyUI VIDEO as MP4 bytes, checked against the reference limits."""
    try:
        seconds = float(video.get_duration())
        w, h = video.get_dimensions()
    except Exception as e:
        raise ValueError(f"Reference video {index}: can't read its length or size ({e}).")
    if seconds < REF_MIN_SECONDS:
        raise ValueError(f"Reference video {index} is {seconds:.1f} s; each one needs at least {REF_MIN_SECONDS} s.")
    if not REF_MIN_PIXELS <= w * h <= REF_MAX_PIXELS:
        raise ValueError(f"Reference video {index} is {w}x{h}; it needs at least 480p (854x480) and at most 4K.")
    from comfy_api.util import VideoCodec, VideoContainer
    buf = io.BytesIO()
    try:
        video.save_to(buf, format=VideoContainer.MP4, codec=VideoCodec.H264)
    except Exception as e:
        raise ValueError(f"Reference video {index} can't be saved as MP4 ({e}). Re-export it as MP4 (H.264).")
    return buf.getvalue()


def _wav_bytes(audio, index):
    """A ComfyUI AUDIO as 16-bit WAV bytes."""
    waveform, rate = audio["waveform"], int(audio["sample_rate"])
    samples = waveform[0].cpu().float().clamp(-1, 1).numpy()  # (channels, n)
    if samples.shape[1] / rate < REF_MIN_SECONDS:
        raise ValueError(f"Reference audio {index} is {samples.shape[1] / rate:.1f} s; each one needs at least {REF_MIN_SECONDS} s.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(samples.shape[0])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((samples.T * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def _last_frame(path):
    """The last frame of a video file as a ComfyUI IMAGE batch of one."""
    import av
    with av.open(path) as c:
        if c.duration:  # jump near the end instead of decoding the whole clip
            c.seek(max(0, c.duration - 1_500_000))
        last = None
        for frame in c.decode(video=0):
            last = frame
    arr = last.to_ndarray(format="rgb24").astype(np.float32) / 255.0
    return torch.from_numpy(arr)[None,]


def _dashscope_task(task):
    """A DashScope task (HappyWan) in ModelArk's shape."""
    out = task.get("output") or {}
    state = out.get("task_status")
    if state == "SUCCEEDED":
        return {"status": "succeeded", "content": {"video_url": out.get("video_url")}}
    if state in ("FAILED", "CANCELED", "UNKNOWN"):
        return {"status": "failed", "error": {"code": out.get("code"), "message": out.get("message") or state}}
    return {"status": "running"}


def _run_task(key, body, label, api="ark"):
    """Submit a video task, wait for it, save the video. Returns (video, task_id, last_frame) with a preview.
    api "dashscope": Alibaba's task API (HappyWan); else ModelArk's (Seedance)."""
    dashscope = api == "dashscope"
    submit = f"{API}/api/v1/services/aigc/video-generation/video-synthesis" if dashscope else f"{VIDEO_BASE}/contents/generations/tasks"
    status, out = _request("POST", submit, key, body, timeout=600)
    task_id = (out.get("output") or {}).get("task_id") if dashscope else out.get("id")
    if status != 200 or not task_id:
        raise RuntimeError(f"Submit failed ({status}): {json.dumps(out)}")
    print(f"[HaryAI {label}] task {task_id} submitted")

    # Poll every 10 s. Dropped connections, 429 and 5xx are retried: the task keeps running.
    while True:
        for _ in range(10):
            _interrupted()
            time.sleep(1)
        try:
            query = f"{API}/api/v1/tasks/{task_id}" if dashscope else f"{VIDEO_BASE}/contents/generations/tasks/{task_id}"
            status, task = _request("GET", query, key)
        except (urllib.error.URLError, OSError, TimeoutError):
            continue
        if status == 429 or status >= 500:
            continue
        if status != 200:
            raise RuntimeError(f"Query failed ({status}): {json.dumps(task)}")
        if dashscope:
            task = _dashscope_task(task)
        if task.get("status") == "failed":
            # Failed and moderated tasks are refunded in full.
            raise RuntimeError(f"Video task failed: {json.dumps(task.get('error'))}. Change the prompt or references and run again.")
        if task.get("status") == "succeeded":
            break

    # The link needs no key, redirects to storage and expires after 24 hours.
    out_dir = os.path.join(folder_paths.get_output_directory(), "haryai")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{task_id}.mp4")
    for attempt in range(5):
        try:
            urllib.request.urlretrieve(task["content"]["video_url"], path)
            break
        except (urllib.error.URLError, OSError):
            if attempt == 4:
                raise
            time.sleep(5)
    print(f"[HaryAI {label}] saved {path}")
    # Shown on the node like Save Video's preview; the file is already in output/haryai.
    preview = {"images": [{"filename": os.path.basename(path), "subfolder": "haryai", "type": "output"}], "animated": (True,)}
    return {"ui": preview, "result": (_video_output(path), task_id, _last_frame(path))}


def _pixel_size(ratio, size):
    """WIDTHxHEIGHT at a ratio and size, in multiples of 16."""
    rw, rh = (int(x) for x in ratio.split(":"))
    w = (SIZE_PIXELS[size] * rw / rh) ** 0.5
    r16 = lambda x: max(16, int(x // 16) * 16)
    return f"{r16(w)}x{r16(w * rh / rw)}"


# GPT-Image (dialect "openai", OpenAI's own Images API): about this many
# pixels per size, no side over 3840 (OpenAI's image guide).
OPENAI_PIXELS = {"1K": 1024 * 1024, "2K": 2048 * 2048, "4K": 3840 * 2160}


def _openai_size(ratio, size):
    """WIDTHxHEIGHT for GPT-Image, multiples of 16, no side over 3840."""
    rw, rh = (int(x) for x in ratio.split(":"))
    w = (OPENAI_PIXELS[size] * rw / rh) ** 0.5
    h = w * rh / rw
    over = max(w, h) / 3840
    if over > 1:
        w, h = w / over, h / over
    r16 = lambda x: max(16, int(x // 16) * 16)
    return f"{r16(w)}x{r16(h)}"


def _multipart(fields, files, file_field="image"):
    boundary = uuid.uuid4().hex
    out = io.BytesIO()
    for name, value in fields.items():
        out.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for i, data in enumerate(files):
        out.write(f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="ref-{i}.jpg"\r\n'
                  f"Content-Type: image/jpeg\r\n\r\n".encode())
        out.write(data)
        out.write(b"\r\n")
    out.write(f"--{boundary}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={boundary}"


def _seed():
    return ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFF, "tooltip": SEED_TIP})


class HaryAIVideo:
    @classmethod
    def INPUT_TYPES(cls):
        longest = max(m["seconds"][1] for m in VIDEO.values())
        shortest = min(m["seconds"][0] for m in VIDEO.values())
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Subject, action, camera, light, style. Spoken lines in quotes (turn on generate_audio). Refer to references as image 1, video 1, audio 1."}),
                "model": (list(VIDEO), {"tooltip": "Unlock: the same model with fewer content limits (for example real people's faces), at a smaller discount."}),
                "resolution": (RESOLUTIONS, {"default": "720p", "tooltip": "Flash, Fast and mini models have 480p and 720p only."}),
                "ratio": (RATIOS, {"default": "16:9"}),
                "duration": ("INT", {"default": 5, "min": shortest, "max": longest, "step": 1, "tooltip": "Seconds. Billed per second of output."}),
                "generate_audio": ("BOOLEAN", {"default": False}),
                "draft": ("BOOLEAN", {"default": False, "tooltip": "Models with draft mode: a 480p draft at the 480p price, whatever resolution says. If you like it, connect task_id to HaryAI Video Draft to Final for the 1080p video."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                "first_frame": ("IMAGE", {"tooltip": "Image to video: the clip starts from this frame."}),
                "last_frame": ("IMAGE", {"tooltip": "Used together with first_frame."}),
                "reference_images": ("IMAGE", {"tooltip": "A batch of images that keep a character or product. Not together with first/last frame."}),
                **{f"reference_video_{i}": ("VIDEO", {"tooltip": "A video to follow for motion, camera or style, or to edit or extend: 2 s or longer, at least 480p. Reference videos together up to the model's limit (30 s on Seedance 2.5, 15 s on 2.0, 45 s on HappyWan); billed as input seconds."})
                   for i in (1, 2, 3)},
                **{f"reference_audio_{i}": ("AUDIO", {"tooltip": "Music or a voice to follow: 2 s or longer, all reference audio together up to the model's limit (30 s on Seedance 2.5, 15 s on 2.0, 45 s on HappyWan)."})
                   for i in (1, 2, 3)},
            },
        }

    RETURN_TYPES = ("VIDEO", "STRING", "IMAGE")
    RETURN_NAMES = ("video", "task_id", "last_frame")
    OUTPUT_NODE = True
    OUTPUT_TOOLTIPS = ("The video, also saved in output/haryai.", "The task id (for Draft to Final).",
                       "The clip's last frame: connect it to first_frame of the next clip to continue the shot.")
    FUNCTION = "run"
    CATEGORY = "HaryAI/video"
    DESCRIPTION = "Video through HaryAI (https://haryai.com): " + ", ".join(VIDEO) + ". Text to video, first and last frame, reference images, videos and audio, sound, draft mode."

    def run(self, prompt, model, resolution, ratio, duration, generate_audio, draft, seed, api_key="",
            first_frame=None, last_frame=None, reference_images=None, **refs):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = VIDEO[model]
        videos = [refs[f"reference_video_{i}"] for i in (1, 2, 3) if refs.get(f"reference_video_{i}") is not None]
        audios = [refs[f"reference_audio_{i}"] for i in (1, 2, 3) if refs.get(f"reference_audio_{i}") is not None]
        if draft:
            if not m["draft"]:
                raise ValueError(f"{model} has no draft mode; {', '.join(DRAFT_MODELS)} have it.")
            resolution = "480p"
        if resolution not in m["resolutions"]:
            raise ValueError(f"{model} has {', '.join(m['resolutions'])} only.")
        if not m["seconds"][0] <= duration <= m["seconds"][1]:
            raise ValueError(f"{model} makes clips of {m['seconds'][0]} to {m['seconds'][1]} seconds.")
        frames = first_frame is not None or last_frame is not None
        if frames and (reference_images is not None or videos or audios):
            raise ValueError("Use either first_frame/last_frame or references (images, videos, audio), not both.")
        if last_frame is not None and first_frame is None:
            raise ValueError("last_frame needs first_frame.")
        limits = m["references"]
        if reference_images is not None and reference_images.shape[0] > limits["image"]:
            raise ValueError(f"{model} takes at most {limits['image']} reference images.")
        if len(videos) > limits["video"] or len(audios) > limits["audio"]:
            raise ValueError(f"{model} takes at most {limits['video']} reference videos and {limits['audio']} audio clips.")

        content = [{"type": "text", "text": prompt}]
        if first_frame is not None:
            content.append({"type": "image_url", "image_url": {"url": _data_uri(first_frame[0])}, "role": "first_frame"})
        if last_frame is not None:
            content.append({"type": "image_url", "image_url": {"url": _data_uri(last_frame[0])}, "role": "last_frame"})
        if reference_images is not None:
            for img in reference_images:
                content.append({"type": "image_url", "image_url": {"url": _data_uri(img)}, "role": "reference_image"})
        # Lengths first, so a set that's too long fails before anything is encoded.
        for kind, items, length in (("video", videos, lambda v: float(v.get_duration())),
                                    ("audio", audios, lambda a: a["waveform"].shape[-1] / int(a["sample_rate"]))):
            limit = m["references"].get("seconds", 30)
            total = sum(length(item) for item in items)
            if total > limit:
                raise ValueError(f"The reference {kind} clips add up to {total:.1f} s; on {model} they can be at most {limit} s, each and together.")
        size = 0
        for kind, items, encode, mime in (("video", videos, _video_bytes, "video/mp4"), ("audio", audios, _wav_bytes, "audio/wav")):
            for i, item in enumerate(items, 1):
                data = encode(item, i)
                size += len(data)
                content.append({"type": f"{kind}_url", f"{kind}_url": {"url": f"data:{mime};base64," + base64.b64encode(data).decode()},
                                "role": f"reference_{kind}"})
        if size > REF_MAX_BYTES:
            raise ValueError(f"The reference videos and audio add up to {size / 2**20:.0f} MB; keep them under {REF_MAX_BYTES // 2**20} MB (shorter or smaller clips).")

        if m.get("api") == "dashscope":
            # Alibaba's own format (HappyWan): media in input, settings in parameters.
            media = [{"type": item["role"], "url": item[item["type"]]["url"]} for item in content[1:]]
            frames_set = any(x["type"] in ("first_frame", "last_frame") for x in media)
            body = {"model": m["id"], "input": {"prompt": prompt, **({"media": media} if media else {})},
                    "parameters": {"duration": duration, "resolution": resolution.upper(),
                                   "ratio": "adaptive" if frames_set else ratio, "audio": generate_audio}}
            return _run_task(key, body, "Video", "dashscope")

        # Always send duration: without it the longest clip is held from the balance.
        body = {"model": m["id"], "content": content, "duration": duration,
                "resolution": resolution, "ratio": ratio, "generate_audio": generate_audio}
        if draft:
            body["draft"] = True
        return _run_task(key, body, "Video")


class HaryAIVideoDraftToFinal:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "draft_task_id": ("STRING", {"default": "", "tooltip": "The task_id of a draft (HaryAI Video with draft on), finished within the last 14 days."}),
                "model": (DRAFT_MODELS, {"tooltip": "The draft's model."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
            },
        }

    RETURN_TYPES = ("VIDEO", "STRING", "IMAGE")
    RETURN_NAMES = ("video", "task_id", "last_frame")
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "HaryAI/video"
    DESCRIPTION = "Turns a draft into the 1080p final. It keeps the draft's prompt, references, duration and ratio."

    def run(self, draft_task_id, model, seed, api_key=""):
        key = _key(api_key)
        task = (draft_task_id or "").strip()
        if not task:
            raise ValueError("draft_task_id is empty: connect task_id from a HaryAI Video node with draft on.")
        body = {"model": VIDEO[model]["id"], "content": [{"type": "draft_task", "draft_task": {"id": task}}]}
        return _run_task(key, body, "Video final")


class HaryAIImage:
    @classmethod
    def INPUT_TYPES(cls):
        sizes = "; ".join(f"{name}: {', '.join(m['sizes'])}" for name, m in IMAGE.items())
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "What to draw, or for reference images, what to change. Refer to them as Image 1, Image 2."}),
                "model": (list(IMAGE),),
                "size": (IMAGE_SIZES, {"default": "1K", "tooltip": sizes}),
                "ratio": (IMAGE_RATIOS, {"default": "1:1"}),
                "count": ("INT", {"default": 1, "min": 1, "max": 4, "tooltip": "Images per run, for Seedream and GPT-Image; the others make one."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                "images": ("IMAGE", {"tooltip": f"Reference images or the image to edit (a batch, up to {MAX_IMAGES})."}),
            },
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)
    FUNCTION = "run"
    CATEGORY = "HaryAI/image"
    DESCRIPTION = "Images through HaryAI (https://haryai.com): " + ", ".join(IMAGE) + ". Text to image, reference images and edits."

    def run(self, prompt, model, size, ratio, count, seed, api_key="", images=None):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = IMAGE[model]
        if size not in m["sizes"]:
            raise ValueError(f"{model} has {', '.join(m['sizes'])} only.")
        if images is not None and images.shape[0] > MAX_IMAGES:
            raise ValueError(f"At most {MAX_IMAGES} images.")

        if m["dialect"] == "size":  # Seedream: pixels, n, references inline
            body = {"model": m["id"], "prompt": prompt, "n": count, "size": _pixel_size(ratio, size),
                    "response_format": "b64_json", "watermark": False}
            if images is not None:
                body["image"] = [_data_uri(img) for img in images]
            status, out = _request("POST", f"{API}/v1/images/generations", key, body, timeout=300)
        elif m["dialect"] == "openai":  # GPT-Image: pixels, quality, n; edits take image[] files
            fields = {"model": m["id"], "prompt": prompt, "size": _openai_size(ratio, size), "quality": "high", "n": count}
            if images is not None:
                data, ctype = _multipart(fields, [_jpeg(img) for img in images], "image[]")
                status, out = _request("POST", f"{API}/v1/images/edits", key, data, timeout=600, content_type=ctype)
            else:
                status, out = _request("POST", f"{API}/v1/images/generations", key, fields, timeout=600)
        elif images is not None:  # Nano Banana edits: multipart
            data, ctype = _multipart({"model": m["id"], "prompt": prompt, "aspect_ratio": ratio, "image_size": size},
                                     [_jpeg(img) for img in images])
            status, out = _request("POST", f"{API}/v1/images/edits", key, data, timeout=300, content_type=ctype)
        else:
            body = {"model": m["id"], "prompt": prompt, "aspect_ratio": ratio, "image_size": size}
            status, out = _request("POST", f"{API}/v1/images/generations", key, body, timeout=300)

        items = out.get("data") if isinstance(out, dict) else None
        if status != 200 or not items:
            raise RuntimeError(f"Image request failed ({status}): {json.dumps(out)}")
        tensors = []
        for item in items:
            img = Image.open(io.BytesIO(base64.b64decode(item["b64_json"]))).convert("RGB")
            tensors.append(torch.from_numpy(np.asarray(img).astype(np.float32) / 255.0))
        if len({t.shape for t in tensors}) > 1:
            tensors = tensors[:1]  # a batch needs one size
        return (torch.stack(tensors),)


class HaryAIChat:
    @classmethod
    def INPUT_TYPES(cls):
        readers = [name for name, m in CHAT.items() if m["reads_images"]]
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "What you want written: a video prompt from an idea, a storyboard, a shot list, dialogue."}),
                "model": (list(CHAT),),
                "system": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Standing instructions, for example: Write one Seedance video prompt in English: subject, action, camera, light, style. Reply with the prompt only."}),
                "temperature": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.1, "tooltip": "Lower is steadier, higher is more varied."}),
                "max_tokens": ("INT", {"default": 4096, "min": 1, "max": 65536, "tooltip": "The longest reply in tokens, counting the model's thinking before it answers (often 1,000 or more): keep it in the thousands. Billed by what is actually written."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                "images": ("IMAGE", {"tooltip": "Images for the model to look at (a batch): " + (", ".join(readers) or "none of the models") + " read images."}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("text",)
    OUTPUT_TOOLTIPS = ("The reply. Connect it to a prompt input (for example HaryAI Video's prompt).",)
    FUNCTION = "run"
    CATEGORY = "HaryAI/chat"
    DESCRIPTION = "Chat models through HaryAI (https://haryai.com): " + ", ".join(CHAT) + ". Writes video prompts, storyboards and shot lists inside a workflow."

    def run(self, prompt, model, system, temperature, max_tokens, seed, api_key="", images=None):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = CHAT[model]
        if images is not None and not m["reads_images"]:
            raise ValueError(f"{model} doesn't read images; use one that does or disconnect images.")
        content = prompt
        if images is not None:
            content = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": _data_uri(img)}} for img in images]
        messages = ([{"role": "system", "content": system}] if system.strip() else []) + [{"role": "user", "content": content}]
        body = {"model": m["id"], "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        status, out = _request("POST", f"{API}/v1/chat/completions", key, body, timeout=600)
        choices = out.get("choices") if isinstance(out, dict) else None
        if status != 200 or not choices:
            raise RuntimeError(f"Chat request failed ({status}): {json.dumps(out)}")
        text = (choices[0].get("message") or {}).get("content") or ""
        if not text.strip():
            raise RuntimeError(f"The model returned no text (finish_reason: {choices[0].get('finish_reason')}). It may have spent max_tokens thinking: raise max_tokens (a few thousand).")
        return (text.strip(),)


# Keys differ from seedance-comfyui's (HaryAISeedance …), so both packages can be installed.
NODE_CLASS_MAPPINGS = {
    "HaryAI_Video": HaryAIVideo,
    "HaryAI_VideoDraftToFinal": HaryAIVideoDraftToFinal,
    "HaryAI_Image": HaryAIImage,
    "HaryAI_Chat": HaryAIChat,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "HaryAI_Video": "HaryAI Video",
    "HaryAI_VideoDraftToFinal": "HaryAI Video Draft to Final",
    "HaryAI_Image": "HaryAI Image (Seedream, Nano Banana, GPT-Image)",
    "HaryAI_Chat": "HaryAI Chat (DeepSeek, Claude, GPT, MiniMax)",
}
