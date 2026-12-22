"""The models the nodes offer and their limits, from HaryAI's public model list.

models.json beside this file is a copy of the list from the release (written
by haryai-geo/build). When ComfyUI starts, refresh() reads the current list
once from LIST_URL, in the background and without a key, so a new model shows
without an update of this package. It is data only: names, ids and limits. If
the list can't be read, or an entry isn't as expected, the copy stays.
"""
import json
import os
import urllib.request

LIST_URL = "https://haryai.com/models.json"
MAX_BYTES = 2 * 1024 * 1024

RESOLUTIONS = ("480p", "720p", "1080p")
# How the nodes know to call a model; one that needs another way is left out
# until a release adds it. Images: the sizes each dialect takes.
VIDEO_APIS = ("ark", "dashscope")
IMAGE_SIZES = {"size": ("1K", "1.5K", "2K"), "aspect": ("1K", "2K", "4K"), "openai": ("1K", "2K", "4K")}
MAX_TRACKS = 6  # HaryAI Separate Audio's outputs


def _text(v):
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"not a text: {v!r}")
    return v


def _count(v):
    if type(v) is not int or v < 0:
        raise ValueError(f"not a count: {v!r}")
    return v


def _flag(v):
    if type(v) is not bool:
        raise ValueError(f"not true or false: {v!r}")
    return v


def _counts(v, *names):
    return {n: _count(v[n]) for n in names}


def _video(e):
    resolutions = [r for r in RESOLUTIONS if r in e["resolutions"]]
    if e["api"] not in VIDEO_APIS or not resolutions:
        return None
    return {"resolutions": resolutions, "seconds": [_count(e["seconds"]["min"]), _count(e["seconds"]["max"])],
            "references": _counts(e["references"], "image", "video", "audio", "seconds"),
            "draft": _flag(e["draft"]), "api": e["api"], "audio": e.get("audio")}


def _image(e):
    sizes = [s for s in IMAGE_SIZES.get(e["dialect"], ()) if s in e["sizes"]]
    if not sizes:
        return None
    return {"sizes": sizes, "dialect": e["dialect"], "max_images": _count(e["references"]["image"])}


def _chat(e):
    return {"reads_images": _flag(e["readsImages"])}


def _audio(e):
    if e["api"] != "ark":
        return None
    dubbing = [_text(x) for x in e["dubbingLanguages"]]
    if not dubbing:
        raise ValueError("no dubbing languages")
    return {"references": _counts(e["references"], "audio"), "tracks": min(_count(e["tracks"]), MAX_TRACKS), "dubbing": dubbing}


def tables(data):
    """{kind: {name: limits}} of a model list; raises if it isn't one."""
    read = {"video": _video, "image": _image, "chat": _chat, "audio": _audio}
    out = {kind: {} for kind in read}
    for e in data["models"]:
        row = read[e["kind"]](e) if e["kind"] in read else None
        if row:
            out[e["kind"]][_text(e["name"])] = {"id": _text(e["id"]), **row}
    empty = [kind for kind, models in out.items() if not models]
    if empty:
        raise ValueError(f"no {' or '.join(empty)} models")
    return out


def _use(t):
    global VIDEO, IMAGE, CHAT, AUDIO
    VIDEO, IMAGE, CHAT, AUDIO = t["video"], t["image"], t["chat"], t["audio"]


with open(os.path.join(os.path.dirname(__file__), "models.json"), encoding="utf-8") as _f:
    _use(tables(json.load(_f)))


def refresh():
    """Read the current list. True if it is in use now."""
    try:
        req = urllib.request.Request(LIST_URL, headers={"User-Agent": "comfyui-haryai"})
        with urllib.request.urlopen(req, timeout=15) as r:
            t = tables(json.loads(r.read(MAX_BYTES)))
    except Exception as e:  # noqa: BLE001 - whatever is wrong with it, the copy stays
        print(f"[HaryAI] couldn't read the current model list ({type(e).__name__}: {e}); using the one from this release")
        return False
    _use(t)
    return True
