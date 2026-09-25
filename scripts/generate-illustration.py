#!/usr/bin/env python3
"""Trusted offline GPU worker. Called by cinetra.illustrations, not the web view."""

import argparse
import json
import re
import time
from pathlib import Path


MODEL = "Tongyi-MAI/Z-Image-Turbo"
REVISION = "f332072aa78be7aecdf3ee76d5c247082da564a6"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    args = parser.parse_args()
    recipe = json.loads(args.request.read_text(encoding="utf-8"))
    marker = json.loads((args.model / "cinetra-model.json").read_text())
    if marker.get("model") != MODEL or marker.get("revision") != REVISION:
        raise ValueError("The installed illustration model does not match the pinned revision")
    if any(recipe.get(key) != value for key, value in {
        "model": MODEL, "revision": REVISION, "recipe_version": 1,
        "seed": 42, "width": 512, "height": 512, "steps": 9, "guidance_scale": 0.0,
    }.items()):
        raise ValueError("Unsupported illustration recipe")
    subject = recipe.get("subject", "")
    palette = recipe.get("palette", {})
    if not isinstance(subject, str) or not 3 <= len(subject) <= 2000:
        raise ValueError("Invalid illustration subject")
    if any(not re.fullmatch(r"#[0-9a-fA-F]{6}", str(palette.get(key, "")))
           for key in ("background", "foreground", "accent")):
        raise ValueError("Invalid illustration palette")

    # Imports only in this isolated, pinned environment. No remote Python files
    # are downloaded, no trust_remote_code, and no network is needed at render.
    import torch
    from diffusers import ZImagePipeline
    from PIL import ImageOps

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required; CPU inference is not a fallback")
    torch.cuda.reset_peak_memory_stats()
    started = time.monotonic()
    pipeline = ZImagePipeline.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, local_files_only=True,
        use_safetensors=True, low_cpu_mem_usage=True,
    )
    # Keep the whole application inside the measured L4 envelope, loading only
    # the current component on GPU. Model, encoder and VAE are not resident
    # together. No code compilation or optional Flash Attention dependency.
    pipeline.enable_model_cpu_offload()
    pipeline.set_progress_bar_config(disable=True)
    loaded = time.monotonic()
    prompt = (
        "A polished editorial concept illustration for a science explainer. "
        "One clear focal subject, simple rounded shapes, flat vector-inspired design, "
        "clean silhouette, generous negative space, no written words, no lettering, "
        "no labels, no numbers, no watermark, no logo. "
        f"Dark background {palette['background']}, luminous accent {palette['accent']}, "
        f"light highlights {palette['foreground']}. Subject: {subject}"
    )
    with torch.inference_mode():
        image = pipeline(
            prompt=prompt, height=512, width=512, num_inference_steps=9,
            guidance_scale=0.0, generator=torch.Generator("cuda").manual_seed(42),
        ).images[0]
    torch.cuda.synchronize()
    finished = time.monotonic()
    # Apply the approved colors deterministically. This is stylized illustrative
    # art, not documentary evidence; foreground and background keep their values.
    gray = ImageOps.autocontrast(image.convert("L"), cutoff=1)
    image = ImageOps.colorize(gray, black=palette["background"], white=palette["foreground"],
                             mid=palette["accent"], midpoint=150)
    image.save(args.output, format="PNG")
    args.metrics.write_text(json.dumps({
        "load_seconds": round(loaded - started, 3),
        "generation_seconds": round(finished - loaded, 3),
        "peak_vram_mib": round(torch.cuda.max_memory_reserved() / 1024 ** 2, 2),
    }, indent=2))


if __name__ == "__main__":
    main()
