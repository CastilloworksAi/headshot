#!/usr/bin/env python3
"""headshot — turn a selfie into studio headshots, locally, for free.

People pay $40+ for AI headshots. This does it on your own GPU. Give it a
selfie; it generates a professional portrait and swaps your real face onto it
(via ReActor), so it actually looks like you.

    headshot me.jpg                       # default "corporate" style
    headshot me.jpg --style linkedin      # pick a look
    headshot me.jpg --style outdoor --count 4
    headshot --list-styles                # see all styles

Needs a running ComfyUI with the ReActor node + inswapper model installed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "workflow_api.json")
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")

STYLES = {
    "corporate": "professional corporate headshot of a person, dark business suit, "
                 "neutral grey studio background, soft key lighting, sharp focus, "
                 "high detail, 50mm portrait, looking at camera",
    "linkedin":  "professional LinkedIn profile headshot, smart casual blazer, "
                 "softly blurred modern office background, friendly confident "
                 "expression, natural window light, crisp and clean",
    "outdoor":   "outdoor professional portrait, natural daylight, blurred green "
                 "park background, smart casual shirt, golden hour, candid warm smile",
    "creative":  "editorial creative portrait, moody studio lighting, dark "
                 "background, dramatic rim light, cinematic color grade, magazine cover",
    "bw":        "classic black and white studio portrait, high-contrast Rembrandt "
                 "lighting, plain dark background, timeless, fine grain, sharp eyes",
}


def _get(path: str, timeout: float = 5.0):
    with urllib.request.urlopen(COMFY + path, timeout=timeout) as r:
        return json.load(r)


def comfy_up() -> bool:
    try:
        _get("/system_stats", timeout=3)
        return True
    except Exception:  # noqa: BLE001
        return False


def has_reactor() -> bool:
    try:
        info = _get("/object_info/ReActorFaceSwap", timeout=5)
        return "ReActorFaceSwap" in info
    except Exception:  # noqa: BLE001
        return False


def load_template() -> dict:
    with open(TEMPLATE, encoding="utf-8") as f:
        return json.load(f)


def build_graph(style_prompt: str, selfie_name: str, *, model: str,
                steps: int, seed: int, width: int, height: int) -> dict:
    g = load_template()
    g["6"]["inputs"]["text"] = style_prompt
    g["4"]["inputs"]["ckpt_name"] = model
    g["3"]["inputs"]["steps"] = steps
    g["3"]["inputs"]["seed"] = seed
    g["5"]["inputs"]["width"] = width
    g["5"]["inputs"]["height"] = height
    g["10"]["inputs"]["image"] = selfie_name
    return g


def upload_image(path: str) -> str:
    """Upload a local image into ComfyUI's input folder; return its name."""
    name = os.path.basename(path)
    with open(path, "rb") as f:
        data = f.read()
    boundary = "----headshot" + os.urandom(8).hex()
    pre = (f"--{boundary}\r\n"
           f'Content-Disposition: form-data; name="image"; filename="{name}"\r\n'
           f"Content-Type: application/octet-stream\r\n\r\n").encode()
    mid = (f"\r\n--{boundary}\r\n"
           f'Content-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
           f"--{boundary}--\r\n").encode()
    body = pre + data + mid
    req = urllib.request.Request(
        COMFY + "/upload/image", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["name"]


def queue(graph: dict) -> str:
    body = json.dumps({"prompt": graph}).encode()
    req = urllib.request.Request(COMFY + "/prompt", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)["prompt_id"]


def wait_and_fetch(prompt_id: str, out_dir: str, max_wait: float = 600) -> list[str]:
    deadline = time.time() + max_wait
    while time.time() < deadline:
        hist = _get(f"/history/{prompt_id}", timeout=10)
        if prompt_id in hist:
            saved = []
            os.makedirs(out_dir, exist_ok=True)
            for node in hist[prompt_id].get("outputs", {}).values():
                for img in node.get("images", []):
                    q = urllib.parse.urlencode(
                        {"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                         "type": img.get("type", "output")})
                    with urllib.request.urlopen(COMFY + "/view?" + q, timeout=30) as r:
                        dest = os.path.join(out_dir, img["filename"])
                        with open(dest, "wb") as fh:
                            fh.write(r.read())
                        saved.append(dest)
            return saved
        time.sleep(1.0)
    raise TimeoutError("ComfyUI did not finish in time")


def cmd_check() -> int:
    ok = True
    json.loads(open(TEMPLATE, encoding="utf-8").read())
    print("✓ workflow_api.json is valid JSON")
    if comfy_up():
        print(f"✓ ComfyUI reachable at {COMFY}")
        if has_reactor():
            print("✓ ReActorFaceSwap node available")
        else:
            print("✗ ReActor node not found — install ComfyUI-ReActor + inswapper_128.onnx")
            ok = False
    else:
        print(f"✗ ComfyUI not reachable at {COMFY}")
        ok = False
    return 0 if ok else 1


def parse_size(s: str) -> tuple[int, int]:
    if "x" not in s:
        raise argparse.ArgumentTypeError("size must look like 832x1216")
    w, h = s.lower().split("x", 1)
    return int(w), int(h)


def main() -> int:
    ap = argparse.ArgumentParser(description="selfie -> studio headshots, local + free")
    ap.add_argument("selfie", nargs="?", help="path to a selfie (clear, front-facing)")
    ap.add_argument("--style", default="corporate", choices=sorted(STYLES))
    ap.add_argument("--count", type=int, default=1, help="how many to generate")
    ap.add_argument("--model", default="juggernautXL_v9.safetensors")
    ap.add_argument("--steps", type=int, default=28)
    ap.add_argument("--seed", type=int, default=int.from_bytes(os.urandom(4), "big"))
    ap.add_argument("--size", type=parse_size, default=(832, 1216))
    ap.add_argument("--out", default="./headshots")
    ap.add_argument("--dry-run", action="store_true", help="print the graph, queue nothing")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list-styles", action="store_true")
    args = ap.parse_args()

    if args.list_styles:
        for name in sorted(STYLES):
            print(f"  {name:10s} {STYLES[name][:60]}…")
        return 0
    if args.check:
        return cmd_check()
    if not args.selfie:
        ap.error("give me a selfie path (or use --check / --list-styles)")

    w, h = args.size
    prompt = STYLES[args.style]

    if args.dry_run:
        g = build_graph(prompt, os.path.basename(args.selfie), model=args.model,
                        steps=args.steps, seed=args.seed, width=w, height=h)
        print(json.dumps(g, indent=2))
        return 0

    if not os.path.isfile(args.selfie):
        print(f"✗ no such file: {args.selfie}", file=sys.stderr); return 1
    if not comfy_up():
        print(f"✗ ComfyUI not reachable at {COMFY} (headshot --check)", file=sys.stderr); return 1
    if not has_reactor():
        print("✗ ReActor node missing (headshot --check)", file=sys.stderr); return 1

    name = upload_image(args.selfie)
    print(f'selfie uploaded as "{name}" — making {args.count} "{args.style}" headshot(s)…')
    all_files = []
    for i in range(args.count):
        seed = args.seed + i
        g = build_graph(prompt, name, model=args.model, steps=args.steps,
                        seed=seed, width=w, height=h)
        pid = queue(g)
        files = wait_and_fetch(pid, args.out)
        all_files += files
        for f in files:
            print(f"✓ saved {f}  (seed {seed})")
    return 0 if all_files else 1


if __name__ == "__main__":
    sys.exit(main())
