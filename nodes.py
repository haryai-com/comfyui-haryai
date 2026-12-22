"""HaryAI's models as ComfyUI nodes: video (Seedance, Volcengine / BytePlus
ModelArk format), images (Seedream, Nano Banana, GPT-Image, OpenAI images format),
chat (DeepSeek, Claude, GPT, MiniMax, OpenAI chat completions) and audio (Seed
Audio, ModelArk's synchronous content generation).

Standard library plus what ComfyUI ships (torch, numpy, PIL, av). The key is
the node's api_key field (saved inside the workflow file). The models and
their limits are in catalog.py. API reference:
https://haryai.com/docs/video.md, https://haryai.com/docs/image.md,
https://haryai.com/docs/api.md and https://haryai.com/docs/audio.md
"""
import base64
import io
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave

import numpy as np
import torch
from PIL import Image

import folder_paths

from . import catalog

API = "https://api.haryai.com"
VIDEO_BASE = API + "/api/v3"
NO_KEY = "Fill in api_key with your HaryAI key from https://haryai.com/en/dashboard"
KEY_TIP = "Your HaryAI key. It is saved in the workflow file: clear it before you share one."
SEED_TIP = "Change it to run again with the same inputs (ComfyUI reuses cached results otherwise). Not sent to the model."

UNLOCK_TIP = "Unlock: the same model with fewer content limits, at a smaller discount."


def _draft_models():
    return [name for name, m in catalog.VIDEO.items() if m["draft"]]


def _resolution():
    """The resolution widget. Its default is the highest one every model has,
    so a new node runs whichever model is picked; when no resolution is shared
    by all (Seedance 2.6 has no 480p, Kling no 720p), the lowest one the
    default model (the first) has."""
    models = catalog.VIDEO
    choices = [r for r in catalog.RESOLUTIONS if any(r in m["resolutions"] for m in models.values())]
    shared = [r for r in choices if all(r in m["resolutions"] for m in models.values())]
    default = shared[-1] if shared else next(iter(models.values()))["resolutions"][0]
    # Models that lack a resolution, grouped by what they have.
    limited = {}
    for name, m in models.items():
        if m["resolutions"] != choices:
            limited.setdefault(" and ".join(m["resolutions"]), []).append(name)
    tip = " ".join(f"{', '.join(names)}: {res} only." for res, names in limited.items())
    return (choices, {"default": default, "tooltip": tip})


RATIOS = ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"]
# Each reference video or audio clip is at least 2 s; each, and each kind
# together, at most the model's references["seconds"] (2.5: 30, 2.0: 15);
# a reference video has 409,600 to 8,295,044 pixels (854x480 is enough).
REF_MIN_SECONDS = 2
REF_MIN_PIXELS, REF_MAX_PIXELS = 409_600, 8_295_044
# Reference files go inline as data URIs; keep the request well under the
# 64 MB some proxies refuse.
REF_MAX_BYTES = 45 * 1024 * 1024

IMAGE_RATIOS = ["1:1", "3:4", "4:3", "9:16", "16:9", "2:3", "3:2", "21:9"]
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
        longest = max(m["seconds"][1] for m in catalog.VIDEO.values())
        shortest = min(m["seconds"][0] for m in catalog.VIDEO.values())
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Subject, action, camera, light, style. Spoken lines in quotes (turn on generate_audio). Refer to references as image 1, video 1, audio 1."}),
                "model": (list(catalog.VIDEO), {"tooltip": UNLOCK_TIP}),
                "resolution": _resolution(),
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

    def run(self, prompt, model, resolution, ratio, duration, generate_audio, draft, seed, api_key="",
            first_frame=None, last_frame=None, reference_images=None, **refs):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = catalog.VIDEO[model]
        videos = [refs[f"reference_video_{i}"] for i in (1, 2, 3) if refs.get(f"reference_video_{i}") is not None]
        audios = [refs[f"reference_audio_{i}"] for i in (1, 2, 3) if refs.get(f"reference_audio_{i}") is not None]
        if draft:
            if not m["draft"]:
                raise ValueError(f"{model} has no draft mode; {', '.join(_draft_models())} have it.")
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
        if reference_images is not None and not m["references"]["image"]:
            raise ValueError(f"{model} takes no reference images, only a first and a last frame: connect them to first_frame and last_frame.")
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
                "resolution": resolution, "ratio": ratio, "generate_audio": m.get("audio") == "always" or generate_audio}
        if draft:
            body["draft"] = True
        return _run_task(key, body, "Video")


class HaryAIVideoDraftToFinal:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "draft_task_id": ("STRING", {"default": "", "tooltip": "The task_id of a draft (HaryAI Video with draft on), finished within the last 14 days."}),
                "model": (_draft_models(), {"tooltip": "The draft's model."}),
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
        body = {"model": catalog.VIDEO[model]["id"], "content": [{"type": "draft_task", "draft_task": {"id": task}}]}
        return _run_task(key, body, "Video final")


class HaryAIImage:
    @classmethod
    def INPUT_TYPES(cls):
        choices = [s for s in ("1K", "1.5K", "2K", "4K") if any(s in m["sizes"] for m in catalog.IMAGE.values())]
        sizes = "; ".join(f"{name}: {', '.join(m['sizes'])}" for name, m in catalog.IMAGE.items())
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "What to draw, or for reference images, what to change. Refer to them as Image 1, Image 2."}),
                "model": (list(catalog.IMAGE),),
                "size": (choices, {"default": "1K", "tooltip": sizes}),
                "ratio": (IMAGE_RATIOS, {"default": "1:1"}),
                "count": ("INT", {"default": 1, "min": 1, "max": 4, "tooltip": "Images per run, for Seedream and GPT-Image; the others make one."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                "images": ("IMAGE", {"tooltip": "Reference images or the image to edit (a batch). Up to " + ", ".join(f"{m['max_images']} on {name}" for name, m in catalog.IMAGE.items()) + "."}),
            },
        }

    RETURN_TYPES = ("IMAGE",)
    RETURN_NAMES = ("images",)
    FUNCTION = "run"
    CATEGORY = "HaryAI/image"

    def run(self, prompt, model, size, ratio, count, seed, api_key="", images=None):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = catalog.IMAGE[model]
        if size not in m["sizes"]:
            raise ValueError(f"{model} has {', '.join(m['sizes'])} only.")
        if images is not None and images.shape[0] > m["max_images"]:
            raise ValueError(f"{model} takes at most {m['max_images']} images; {images.shape[0]} are connected.")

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


def _chat_models():
    """The chat models, and the name workflows stored before dated Flash releases."""
    flash = [m for m in catalog.CHAT.values() if m["id"] == "deepseek-flash"]
    return {**catalog.CHAT, **({"DeepSeek V4.1 Flash": flash[0]} if flash else {})}


class HaryAIChat:
    @classmethod
    def INPUT_TYPES(cls):
        readers = [name for name, m in catalog.CHAT.items() if m["reads_images"]]
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "What you want written: a video prompt from an idea, a storyboard, a shot list, dialogue."}),
                "model": (list(_chat_models()),),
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

    def run(self, prompt, model, system, temperature, max_tokens, seed, api_key="", images=None):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty.")
        m = _chat_models()[model]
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


# ── Audio (Seed Audio) ────────────────────────────────────────────────────────
# ModelArk's synchronous POST /api/v3/contents/generations: one request does
# one task, set by the roles of its content items, and answers when it's done
# (ten seconds to a few minutes; a dubbing takes about as long as the video).
# Billed per second of generated audio by task; a failed or moderated request
# isn't. https://haryai.com/docs/audio.md

AUDIO_TIMEOUT = 1800  # seconds without a byte from the gateway
AUDIO_TIP = "Stopping the queue doesn't stop a request already sent: it finishes and is charged."
# Reference voices: 2 to 30 s each, at most 180 s together. A clip to split:
# 2 to 360 s. Audio goes inline as WAV and the request may be at most 60 MB,
# so a long clip is sent in mono, then at a lower rate, to fit.
VOICE_SECONDS, VOICES_TOTAL = (2, 30), 180
SEPARATE_SECONDS = (2, 360)
AUDIO_MAX_BYTES = 40 * 1024 * 1024
# A video: 4 to 360 s, 360p to 1080p (172,800 to 2,086,876 pixels), 12 to 60
# fps. It goes inline and the gateway hosts it; keep it under 90 MB.
AUDIO_VIDEO_SECONDS = (4, 360)
AUDIO_VIDEO_PIXELS = (172_800, 2_086_876)
AUDIO_VIDEO_MAX_BYTES = 90 * 1024 * 1024
# A reference image: 300 to 6000 px a side, ratio 0.4 to 2.5.
AUDIO_IMAGE_SIDE, AUDIO_IMAGE_RATIO = (300, 6000), (0.4, 2.5)
ENHANCE = ["off", "low", "medium", "high"]


def _wav_from(waveform, rate):
    """(channels, n) float samples as 16-bit WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(waveform.shape[0])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((waveform.T * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def _audio_wav(audio, what, seconds):
    """A ComfyUI AUDIO as WAV bytes within the size limit, its length checked."""
    rate = int(audio["sample_rate"])
    samples = audio["waveform"][0].cpu().float().clamp(-1, 1)  # (channels, n)
    length = samples.shape[-1] / rate
    if not seconds[0] <= length <= seconds[1]:
        raise ValueError(f"{what} is {length:.1f} s; it needs {seconds[0]} to {seconds[1]} s.")
    if samples.shape[0] * samples.shape[-1] * 2 > AUDIO_MAX_BYTES:
        samples = samples.mean(0, keepdim=True)
    if samples.shape[-1] * 2 > AUDIO_MAX_BYTES:
        import torchaudio
        rate, samples = 24000, torchaudio.functional.resample(samples, rate, 24000)
    return _wav_from(samples.numpy(), rate), length


def _audio_data_url(data):
    return "data:audio/wav;base64," + base64.b64encode(data).decode()


def _audio_video_url(video):
    """A ComfyUI VIDEO as an MP4 data URL, checked against Seed Audio's limits. Returns (url, seconds)."""
    try:
        seconds = float(video.get_duration())
        w, h = video.get_dimensions()
    except Exception as e:
        raise ValueError(f"Can't read the video's length or size ({e}). Re-export it as MP4 (H.264) and try again.")
    if not AUDIO_VIDEO_SECONDS[0] <= seconds <= AUDIO_VIDEO_SECONDS[1]:
        raise ValueError(f"The video is {seconds:.1f} s; it needs {AUDIO_VIDEO_SECONDS[0]} to {AUDIO_VIDEO_SECONDS[1]} s.")
    if not AUDIO_VIDEO_PIXELS[0] <= w * h <= AUDIO_VIDEO_PIXELS[1]:
        raise ValueError(f"The video is {w}x{h}; it needs 360p to 1080p.")
    if not 0.4 <= w / h <= 2.5:
        raise ValueError(f"The video is {w}x{h}; its width over height needs to be 0.4 to 2.5.")
    from comfy_api.util import VideoCodec, VideoContainer
    buf = io.BytesIO()
    try:
        video.save_to(buf, format=VideoContainer.MP4, codec=VideoCodec.H264)
    except Exception as e:
        raise ValueError(f"The video can't be saved as MP4 ({e}). Re-export it as MP4 (H.264).")
    if buf.tell() > AUDIO_VIDEO_MAX_BYTES:
        raise ValueError(f"The video is {buf.tell() / 2**20:.0f} MB as MP4; keep it under {AUDIO_VIDEO_MAX_BYTES // 2**20} MB (shorter or smaller).")
    return "data:video/mp4;base64," + base64.b64encode(buf.getvalue()).decode(), seconds


def _audio_image_url(image):
    h, w = image.shape[0], image.shape[1]
    if not (AUDIO_IMAGE_SIDE[0] <= min(w, h) and max(w, h) <= AUDIO_IMAGE_SIDE[1]):
        raise ValueError(f"The image is {w}x{h}; each side needs {AUDIO_IMAGE_SIDE[0]} to {AUDIO_IMAGE_SIDE[1]} px.")
    if not AUDIO_IMAGE_RATIO[0] <= w / h <= AUDIO_IMAGE_RATIO[1]:
        raise ValueError(f"The image is {w}x{h}; its width over height needs to be 0.4 to 2.5.")
    return _data_uri(image)


def _post_audio(key, body, label):
    """Send one Seed Audio request and wait for its answer (the gateway keeps
    the connection open; it may send spaces before the JSON)."""
    done = {}

    def go():
        try:
            done["answer"] = _request("POST", f"{API}/api/v3/contents/generations", key, body, timeout=AUDIO_TIMEOUT)
        except Exception as e:  # noqa: BLE001 - reported below
            done["error"] = e

    print(f"[HaryAI {label}] sent; it answers in ten seconds to a few minutes")
    worker = threading.Thread(target=go, daemon=True)
    worker.start()
    while worker.is_alive():
        worker.join(1)
        _interrupted()
    if "error" in done:
        e = done["error"]
        # Only a failed lookup or a refused connection means nothing went out;
        # urllib wraps later failures in URLError too.
        if isinstance(e, urllib.error.URLError) and isinstance(e.reason, (socket.gaierror, ConnectionRefusedError)):
            raise RuntimeError(f"Couldn't reach HaryAI ({e.reason}); nothing was sent. Run again.")
        raise RuntimeError(f"The connection dropped while HaryAI was working ({e}). The request may have been charged: check usage on https://haryai.com/en/dashboard before running again.")
    status, out = done["answer"]
    err = out.get("error") if isinstance(out, dict) else None
    if status != 200 or err or not (out.get("content") or {}).get("audios"):
        msg = (err or {}).get("message") if isinstance(err, dict) else err
        raise RuntimeError(f"Audio request failed ({status}): {(msg or json.dumps(out)).rstrip('.')}. A failed request isn't charged.")
    return out


def _fetch(url, path):
    """Links last 24 hours: save every output at once."""
    for attempt in range(5):
        try:
            urllib.request.urlretrieve(url, path)
            return path
        except (urllib.error.URLError, OSError):
            if attempt == 4:
                raise
            time.sleep(3)


def _audio_tensor(path):
    """An audio file as a ComfyUI AUDIO."""
    import av
    chunks, rate, layout = [], None, None
    with av.open(path) as c:
        stream = c.streams.audio[0]
        rate = stream.rate
        layout = "mono" if stream.channels == 1 else "stereo"
        resampler = av.AudioResampler(format="fltp", layout=layout, rate=rate)
        for frame in c.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray())
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray())
    samples = np.concatenate(chunks, axis=1) if chunks else np.zeros((1, 0), dtype=np.float32)
    return {"waveform": torch.from_numpy(samples.astype(np.float32))[None,], "sample_rate": rate}


def _subtitles(items, folder, stem):
    """The SRT text of an answer's subtitles (saved beside the audio)."""
    for item in items or []:
        if item.get("format") == "srt" and item.get("url"):
            path = _fetch(item["url"], os.path.join(folder, f"{stem}.srt"))
            with open(path, encoding="utf-8") as f:
                return f.read()
    return ""


def _audio_outputs(out, ext):
    """Save an answer's files in output/haryai. Returns (audio paths, video path or None, folder, request id)."""
    folder = os.path.join(folder_paths.get_output_directory(), "haryai")
    os.makedirs(folder, exist_ok=True)
    rid = out.get("id") or uuid.uuid4().hex
    content = out["content"]
    audios = content["audios"]
    paths = [_fetch(a["url"], os.path.join(folder, f"{rid}{'' if len(audios) == 1 else f'-{i + 1}'}.{ext}")) for i, a in enumerate(audios)]
    video = content.get("video_url")
    video = video.get("url") if isinstance(video, dict) else video
    video_path = _fetch(video, os.path.join(folder, f"{rid}.mp4")) if video else None
    usage = out.get("usage") or {}
    print(f"[HaryAI Audio] saved {', '.join(paths + ([video_path] if video_path else []))}; billed {-(-int(usage.get('duration_ms') or 0) // 1000)} s")
    return paths, video_path, folder, rid


def _audio_preview(paths):
    return {"audio": [{"filename": os.path.basename(p), "subfolder": "haryai", "type": "output"} for p in paths]}


def _audio_model():
    return (list(catalog.AUDIO), {"tooltip": "Unlock: the same model with fewer content limits; it fetches your files and stores its output outside mainland China."})


class HaryAIAudio:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Write out every spoken line in quotes, with who says it (gender, age, voice), the emotion and pace, and any music or sound effects. Timing like [1.4s:7.4s] \"line\" sets when each line plays; the total length (up to 6 minutes) comes from the prompt. Refer to voices as @Audio 1, @Audio 2."}),
                "model": _audio_model(),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                **{f"voice_{i}": ("AUDIO", {"tooltip": "A voice to speak with: 2 to 30 s, all voices together up to 180 s. Connected voices are @Audio 1, 2 … in this order."})
                   for i in range(1, 7)},
                "preset_voices": ("STRING", {"multiline": True, "default": "",
                                             "tooltip": "Preset voice ids, one per line (for example zh_female_vv_uranus_bigtts), numbered after the connected voices. Lists: https://docs.byteplus.com/en/docs/byteplusvoice/tts-voice-list"}),
                "image": ("IMAGE", {"tooltip": "One image to make the sound for. Not with voices or a video."}),
                "video": ("VIDEO", {"tooltip": "A video to make the sound for (4 to 360 s, 360p to 1080p): the audio is as long as the video, and the video output has it. Voices may come with it."}),
            },
        }

    RETURN_TYPES = ("AUDIO", "VIDEO", "STRING")
    RETURN_NAMES = ("audio", "video", "subtitles")
    OUTPUT_TOOLTIPS = ("The audio, also saved in output/haryai.", "With a video input: the video with the new sound. Empty otherwise.",
                       "The spoken lines as SRT subtitles.")
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "HaryAI/audio"

    def run(self, prompt, model, seed, api_key="", preset_voices="", image=None, video=None, **voices):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty: write the lines to speak and the sound you want.")
        m = catalog.AUDIO[model]
        clips = [voices[f"voice_{i}"] for i in range(1, 7) if voices.get(f"voice_{i}") is not None]
        presets = [line.strip() for line in preset_voices.splitlines() if line.strip()]
        if len(clips) + len(presets) > m["references"]["audio"]:
            raise ValueError(f"At most {m['references']['audio']} voices, connected and preset together.")
        if image is not None and (clips or presets or video is not None):
            raise ValueError("An image goes alone: disconnect the voices and the video, or the image.")
        content = [{"type": "text", "text": prompt}]
        total = 0.0
        for i, clip in enumerate(clips, 1):
            data, length = _audio_wav(clip, f"voice {i}", VOICE_SECONDS)
            total += length
            content.append({"type": "audio_url", "audio_url": {"url": _audio_data_url(data)}, "role": "reference_audio"})
        if total > VOICES_TOTAL:
            raise ValueError(f"The voices add up to {total:.0f} s; together they can be at most {VOICES_TOTAL} s.")
        for p in presets:
            content.append({"type": "audio_url", "audio_url": {"url": p if p.startswith("speaker://") else "speaker://" + p}, "role": "reference_audio"})
        if image is not None:
            content.append({"type": "image_url", "image_url": {"url": _audio_image_url(image[0])}, "role": "reference_image"})
        if video is not None:
            url, _ = _audio_video_url(video)
            content.append({"type": "video_url", "video_url": {"url": url}, "role": "reference_video"})
        body = {"model": m["id"], "content": content, "output_format": "wav",
                "include": ["subtitles.srt"] + (["video_url"] if video is not None else [])}
        out = _post_audio(key, body, "Audio")
        paths, video_path, folder, rid = _audio_outputs(out, "wav")
        subs = _subtitles(out["content"].get("subtitles"), folder, rid)
        return {"ui": _audio_preview(paths),
                "result": (_audio_tensor(paths[0]), _video_output(video_path) if video_path else None, subs)}


class HaryAIDubVideo:
    @classmethod
    def INPUT_TYPES(cls):
        languages = next(iter(catalog.AUDIO.values()))["dubbing"]
        return {
            "required": {
                "video": ("VIDEO", {"tooltip": "A video with Chinese or English speech, 4 to 360 s, 360p to 1080p."}),
                "model": _audio_model(),
                "language": (languages, {"default": "en", "tooltip": "The language to dub into."}),
                "dialogue_enhancement": (ENHANCE, {"default": "off", "tooltip": "How much to lower the background under the speech. No extra charge."}),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
                "glossary": ("STRING", {"multiline": True, "default": "",
                                        "tooltip": "One term per line, up to 20: source = target forces a translation (HaryAI = ハリーAI); a word alone is a name to hear right."}),
            },
        }

    RETURN_TYPES = ("AUDIO", "VIDEO", "STRING", "STRING")
    RETURN_NAMES = ("audio", "video", "subtitles", "source_subtitles")
    OUTPUT_TOOLTIPS = ("The dubbed speech with the background, as long as the video.", "The video with the dubbed audio.",
                       "SRT subtitles in the new language.", "SRT subtitles of the original speech.")
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "HaryAI/audio"

    def run(self, video, model, language, dialogue_enhancement, seed, api_key="", glossary=""):
        key = _key(api_key)
        m = catalog.AUDIO[model]
        if language not in m["dubbing"]:
            raise ValueError(f"{model} dubs into {', '.join(m['dubbing'])}.")
        terms = []
        for line in glossary.splitlines():
            if not line.strip():
                continue
            source, _, target = line.partition("=")
            source, target = source.strip(), target.strip()
            if not source or len(source) > 50 or len(target) > 50:
                raise ValueError(f"Glossary line \"{line.strip()}\": a term and its translation, each up to 50 characters.")
            terms.append({"source": source, **({"target": target} if target else {})})
        if len(terms) > 20:
            raise ValueError("At most 20 glossary lines.")
        url, _ = _audio_video_url(video)
        config = {"target_language": language, "dialogue_enhancement": dialogue_enhancement, **({"glossaries": terms} if terms else {})}
        body = {"model": m["id"], "content": [{"type": "video_url", "video_url": {"url": url}, "role": "dubbing_video"}],
                "dubbing_config": config, "output_format": "wav",
                "include": ["video_url", "subtitles.srt", "subtitles_source.srt"]}
        out = _post_audio(key, body, "Dub")
        paths, video_path, folder, rid = _audio_outputs(out, "wav")
        subs = _subtitles(out["content"].get("subtitles"), folder, rid)
        source = _subtitles(out["content"].get("subtitles_source"), folder, rid + "-source")
        return {"ui": _audio_preview(paths),
                "result": (_audio_tensor(paths[0]), _video_output(video_path) if video_path else None, subs, source)}


class HaryAISeparateAudio:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO", {"tooltip": "The audio to split, 2 to 360 s."}),
                "prompt": ("STRING", {"multiline": True, "default": "Separate into two tracks: all voices, and the music and sound effects together.",
                                      "tooltip": "Which tracks you want, up to 6: voices, sound effects, background music, or kinds put together in one track."}),
                "model": _audio_model(),
                "seed": _seed(),
            },
            "optional": {
                "api_key": ("STRING", {"default": "", "tooltip": KEY_TIP}),
            },
        }

    RETURN_TYPES = ("AUDIO",) * 6 + ("STRING",)
    RETURN_NAMES = tuple(f"track_{i}" for i in range(1, 7)) + ("tracks",)
    OUTPUT_TOOLTIPS = ("The tracks in the order the model returns them (see tracks); a track it didn't make is empty.",) * 6 + (
        "One line per track: its number, kind (speaker, sfx, bgm or composite) and what it holds.",)
    OUTPUT_NODE = True
    FUNCTION = "run"
    CATEGORY = "HaryAI/audio"

    def run(self, audio, prompt, model, seed, api_key=""):
        key = _key(api_key)
        if not prompt.strip():
            raise ValueError("The prompt is empty: say which tracks you want.")
        m = catalog.AUDIO[model]
        data, _ = _audio_wav(audio, "The audio", SEPARATE_SECONDS)
        body = {"model": m["id"], "output_format": "wav", "content": [
            {"type": "text", "text": prompt},
            {"type": "audio_url", "audio_url": {"url": _audio_data_url(data)}, "role": "separate_audio"}]}
        out = _post_audio(key, body, "Separate")
        paths, _, _, _ = _audio_outputs(out, "wav")
        tracks = out["content"]["audios"]
        lines = [f"{i}. {t.get('type') or 'track'}: {t.get('description') or ''}".rstrip(": ") for i, t in enumerate(tracks, 1)]
        tensors = [_audio_tensor(p) for p in paths[:m["tracks"]]]
        return {"ui": _audio_preview(paths), "result": tuple(tensors + [None] * (6 - len(tensors))) + ("\n".join(lines),)}


def _describe():
    """The nodes' descriptions, which name the models."""
    HaryAIVideo.DESCRIPTION = "Video through HaryAI (https://haryai.com): " + ", ".join(catalog.VIDEO) + ". Text to video, first and last frame, reference images, videos and audio, sound, draft mode."
    HaryAIImage.DESCRIPTION = "Images through HaryAI (https://haryai.com): " + ", ".join(catalog.IMAGE) + ". Text to image, reference images and edits."
    HaryAIChat.DESCRIPTION = "Chat models through HaryAI (https://haryai.com): " + ", ".join(catalog.CHAT) + ". Writes video prompts, storyboards and shot lists inside a workflow."
    HaryAIAudio.DESCRIPTION = "Audio through HaryAI (https://haryai.com): " + ", ".join(catalog.AUDIO) + ". Speech, sound effects and music in one track from a prompt, with your own or preset voices, or the sound for an image or a video. " + AUDIO_TIP
    HaryAIDubVideo.DESCRIPTION = "Dubs a Chinese or English video into another language through HaryAI (" + ", ".join(catalog.AUDIO) + "): translated speech in voices like the original, the background kept, subtitles in both languages. Billed per second of the video. " + AUDIO_TIP
    HaryAISeparateAudio.DESCRIPTION = "Splits audio into voices, sound effects and music through HaryAI (" + ", ".join(catalog.AUDIO) + "). Billed per second of every track it returns. " + AUDIO_TIP


def _refresh():
    if catalog.refresh():
        _describe()


_describe()
threading.Thread(target=_refresh, daemon=True).start()


# Keys differ from seedance-comfyui's (HaryAISeedance …), so both packages can be installed.
NODE_CLASS_MAPPINGS = {
    "HaryAI_Video": HaryAIVideo,
    "HaryAI_VideoDraftToFinal": HaryAIVideoDraftToFinal,
    "HaryAI_Image": HaryAIImage,
    "HaryAI_Chat": HaryAIChat,
    "HaryAI_Audio": HaryAIAudio,
    "HaryAI_DubVideo": HaryAIDubVideo,
    "HaryAI_SeparateAudio": HaryAISeparateAudio,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "HaryAI_Video": "HaryAI Video",
    "HaryAI_VideoDraftToFinal": "HaryAI Video Draft to Final",
    "HaryAI_Image": "HaryAI Image (Seedream, Nano Banana, GPT-Image)",
    "HaryAI_Chat": "HaryAI Chat (DeepSeek, Claude, GPT, MiniMax)",
    "HaryAI_Audio": "HaryAI Audio (Seed Audio)",
    "HaryAI_DubVideo": "HaryAI Dub Video",
    "HaryAI_SeparateAudio": "HaryAI Separate Audio",
}
