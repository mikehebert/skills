#!/usr/bin/env python3
"""Local-first visual QA: LAB drift, Grounding DINO prop/scale checks, zoomed crop strips,
and structured JSON rubric auditing via Ollama (default) or local Transformers Qwen3-VL.
"""

import argparse
import base64
import gc
import io
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import requests
from PIL import Image, ImageDraw

DEFAULT_COMFY_ROOT = Path(
    os.environ.get("COMFYUI_ROOT", Path.home() / "ComfyUI-Installs" / "ComfyUI (1)" / "ComfyUI")
)
DEFAULT_HF_VLM_DIR = DEFAULT_COMFY_ROOT / "models" / "LLM" / "Qwen" / "Qwen3-VL-4B-Instruct"
DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_OLLAMA_MODEL = "qwen3-vl:8b"
DEFAULT_GDINO_ID = "IDEA-Research/grounding-dino-base"


def load_rgb(path: Path) -> Image.Image:
    return Image.open(path).convert("RGB")


def pil_to_b64_jpeg(img: Image.Image, max_side: int = 768, quality: int = 88) -> str:
    work = img.copy()
    w, h = work.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        work = work.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=quality)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def compute_lab_stats(img: Image.Image) -> Tuple[np.ndarray, np.ndarray]:
    rgb = np.array(img)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    return lab.mean(axis=(0, 1)), lab.std(axis=(0, 1))


def compare_lab(img: Image.Image, ref: Image.Image) -> Dict[str, Any]:
    m_i, s_i = compute_lab_stats(img)
    m_r, s_r = compute_lab_stats(ref)
    dL, da, db = float(m_i[0] - m_r[0]), float(m_i[1] - m_r[1]), float(m_i[2] - m_r[2])
    return {
        "delta_L": round(dL, 2),
        "delta_a": round(da, 2),
        "delta_b": round(db, 2),
        "delta_std_L": round(float(s_i[0] - s_r[0]), 2),
        "mean_L": round(float(m_i[0]), 2),
        "ref_mean_L": round(float(m_r[0]), 2),
    }


def make_side_by_side(
    img_a: Image.Image, img_b: Image.Image, label_a: str, label_b: str, target_h: int = 512
) -> Image.Image:
    def fit_h(im: Image.Image) -> Image.Image:
        w, h = im.size
        nh = target_h
        nw = max(1, int(w * (nh / float(h))))
        return im.resize((nw, nh), Image.LANCZOS)

    a = fit_h(img_a)
    b = fit_h(img_b)
    bar = 28
    canvas = Image.new("RGB", (a.width + b.width + 6, target_h + bar), (20, 20, 22))
    canvas.paste(a, (0, bar))
    canvas.paste(b, (a.width + 6, bar))
    draw = ImageDraw.Draw(canvas)
    draw.text((8, 7), label_a, fill=(240, 240, 240))
    draw.text((a.width + 14, 7), label_b, fill=(240, 240, 240))
    return canvas


def crop_with_margin(img: Image.Image, box: List[float], margin_frac: float = 0.25) -> Image.Image:
    w, h = img.size
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    mx, my = bw * margin_frac, bh * margin_frac
    cx1 = max(0, int(x1 - mx))
    cy1 = max(0, int(y1 - my))
    cx2 = min(w, int(x2 + mx))
    cy2 = min(h, int(y2 + my))
    if cx2 <= cx1 or cy2 <= cy1:
        return img.copy()
    return img.crop((cx1, cy1, cx2, cy2))


def ollama_available(url: str = DEFAULT_OLLAMA_URL) -> bool:
    try:
        r = requests.get(f"{url}/api/tags", timeout=2.5)
        return r.status_code == 200
    except Exception:
        return False


def ollama_list_models(url: str = DEFAULT_OLLAMA_URL) -> List[str]:
    try:
        r = requests.get(f"{url}/api/tags", timeout=3.0)
        if r.status_code == 200:
            return [m.get("name", "") for m in r.json().get("models", [])]
    except Exception:
        pass
    return []


class GroundingDINODetector:
    def __init__(self, model_id: str = DEFAULT_GDINO_ID, device: str = "auto"):
        import torch
        from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

        if device == "auto":
            if torch.cuda.is_available():
                try:
                    free_b, _ = torch.cuda.mem_get_info()
                    device = "cuda" if free_b > 2.5 * (1024 ** 3) else "cpu"
                except Exception:
                    device = "cuda"
            else:
                device = "cpu"
        self.device = device
        self.torch = torch
        print(f"[QA] Loading Grounding DINO ({model_id}) on {self.device} ...", flush=True)
        self.processor = AutoProcessor.from_pretrained(model_id)
        self.model = AutoModelForZeroShotObjectDetection.from_pretrained(model_id).to(self.device)
        self.model.eval()

    def detect(
        self,
        img: Image.Image,
        labels: List[str],
        box_threshold: float = 0.30,
        text_threshold: float = 0.25,
    ) -> List[Dict[str, Any]]:
        if not labels:
            return []
        clean_labels = [lbl.strip().lower().rstrip(".") for lbl in labels if lbl.strip()]
        if not clean_labels:
            return []
        text = ". ".join(clean_labels) + "."
        inputs = self.processor(images=img, text=text, return_tensors="pt").to(self.device)
        with self.torch.no_grad():
            outputs = self.model(**inputs)
        results = self.processor.post_process_grounded_object_detection(
            outputs,
            inputs.input_ids,
            threshold=box_threshold,
            text_threshold=text_threshold,
            target_sizes=[img.size[::-1]],
        )[0]
        w, h = img.size
        img_area = float(max(w * h, 1))
        dets = []
        raw_labels = results.get("text_labels", results.get("labels", []))
        for box, score, lbl in zip(results["boxes"], results["scores"], raw_labels):
            b = [round(float(v), 1) for v in box.tolist()]
            area_ratio = max(0.0, (b[2] - b[0]) * (b[3] - b[1])) / img_area
            dets.append({
                "label": str(lbl).strip().lower(),
                "score": round(float(score), 3),
                "box": b,
                "area_ratio": round(area_ratio, 5),
            })
        dets.sort(key=lambda d: d["score"], reverse=True)
        return dets

    def unload(self):
        del self.model
        del self.processor
        gc.collect()
        if self.torch.cuda.is_available():
            self.torch.cuda.empty_cache()


def build_vlm_prompt(checks: List[str], has_ref: bool) -> str:
    numbered = "\n".join(f"{i+1}. {c}" for i, c in enumerate(checks))
    ctx = (
        "Image 1 is the REFERENCE anchor (or zoomed reference crop). "
        "Image 2 is the TARGET image/frame to inspect.\n"
        if has_ref
        else "Inspect the provided image/frame carefully.\n"
    )
    return (
        f"{ctx}"
        "You are a strict film-continuity QA supervisor. Evaluate ONLY what is visibly present.\n"
        "Answer each check below strictly as PASS, WARN, or FAIL with one concise reason.\n"
        f"Checks:\n{numbered}\n\n"
        "Respond with ONLY valid JSON matching this exact schema:\n"
        '{"verdict":"PASS|WARN|FAIL","checks":[{"id":1,"status":"PASS|WARN|FAIL","note":"short reason"}],"summary":"1 sentence"}'
    )


def parse_json_response(text: str) -> Dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    try:
        return json.loads(raw)
    except Exception:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(raw[start : end + 1])
            except Exception:
                pass
        return {"verdict": "WARN", "checks": [], "summary": raw[:400]}


def run_ollama_vlm(
    images: List[Image.Image],
    prompt: str,
    model: str = DEFAULT_OLLAMA_MODEL,
    url: str = DEFAULT_OLLAMA_URL,
    timeout_s: int = 300,
) -> Dict[str, Any]:
    b64_imgs = [pil_to_b64_jpeg(im) for im in images]
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": [{"role": "user", "content": prompt, "images": b64_imgs}],
        "options": {"temperature": 0.1, "num_predict": 4096, "num_ctx": 8192},
    }
    r = requests.post(f"{url}/api/chat", json=payload, timeout=timeout_s)
    r.raise_for_status()
    msg = r.json().get("message", {})
    content = (msg.get("content") or "").strip()
    if not content:
        content = (msg.get("thinking") or "").strip()
    return parse_json_response(content)


def run_transformers_vlm(
    images: List[Image.Image],
    prompt: str,
    model_dir: Path = DEFAULT_HF_VLM_DIR,
) -> Dict[str, Any]:
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[QA] Loading local Transformers VLM ({model_dir.name}) on {device} ...", flush=True)
    processor = AutoProcessor.from_pretrained(str(model_dir))
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        str(model_dir),
        torch_dtype=torch.bfloat16 if device == "cuda" else torch.float32,
        device_map="auto" if device == "cuda" else None,
    )
    model.eval()
    content = [{"type": "image", "image": im} for im in images]
    content.append({"type": "text", "text": prompt})
    messages = [{"role": "user", "content": content}]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=images, return_tensors="pt").to(model.device)
    with torch.no_grad():
        out_ids = model.generate(**inputs, max_new_tokens=512, do_sample=False)
    gen = out_ids[0][inputs["input_ids"].shape[1] :]
    decoded = processor.decode(gen, skip_special_tokens=True)
    del model
    del processor
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return parse_json_response(decoded)


def load_rubric(rubric_path: Optional[Path], key: Optional[str]) -> Dict[str, Any]:
    if not rubric_path:
        return {}
    data = json.loads(rubric_path.read_text(encoding="utf-8"))
    if key:
        if key not in data:
            sys.exit(f"Rubric key '{key}' not found in {rubric_path}. Available: {list(data.keys())}")
        return data[key]
    return data


def worst_status(*statuses: str) -> str:
    order = {"PASS": 0, "WARN": 1, "FAIL": 2}
    return max((s.upper() for s in statuses if s), key=lambda x: order.get(x, 1), default="PASS")


def best_match(dets: List[Dict[str, Any]], label: str) -> Optional[Dict[str, Any]]:
    lbl = label.lower().strip()
    matches = [d for d in dets if lbl in d["label"] or d["label"] in lbl]
    return max(matches, key=lambda d: d["score"]) if matches else None


def write_markdown(report: Dict[str, Any], out_path: Path):
    s = report["summary"]
    lines = [
        "# Local Visual QA Report",
        "",
        f"- **Images audited:** {s['total']} (`PASS`: {s['pass']}, `WARN`: {s['warn']}, `FAIL`: {s['fail']})",
        f"- **VLM backend:** `{s['vlm_backend']}` ({s['vlm_model']})",
        "",
    ]
    for item in report["items"]:
        lines.append(f"## `{Path(item['image']).name}` — **{item['status']}**")
        if item.get("lab_delta"):
            ld = item["lab_delta"]
            lines.append(
                f"- **LAB delta vs ref:** `dL={ld['delta_L']:+.2f}`, `da={ld['delta_a']:+.2f}`, `db={ld['delta_b']:+.2f}`, `dStdL={ld['delta_std_L']:+.2f}`"
            )
        if item.get("issues"):
            for iss in item["issues"]:
                lines.append(f"- {iss}")
        if item.get("crops"):
            lines.append("- **Crops:** " + ", ".join(f"`{Path(c).name}`" for c in item["crops"]))
        if item.get("vlm"):
            v = item["vlm"]
            lines.append(f"- **VLM ({v.get('verdict', 'WARN')}):** {v.get('summary', '')}")
            for ch in v.get("checks", []):
                lines.append(f"  - `#{ch.get('id')}` **{ch.get('status')}**: {ch.get('note', '')}")
        lines.append("")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Local-first visual QA for keyframes & crops")
    parser.add_argument("--images", nargs="+", required=True, help="Target image path(s)")
    parser.add_argument("--ref", help="Reference anchor image path")
    parser.add_argument("--detect", nargs="*", default=[], help="Extra labels to detect & crop")
    parser.add_argument("--forbidden", nargs="*", default=[], help="Labels that FAIL if detected")
    parser.add_argument("--required", nargs="*", default=[], help="Labels that FAIL if missing")
    parser.add_argument("--check", nargs="*", default=[], help="Ad-hoc VLM yes/no rubric checks")
    parser.add_argument("--rubric", help="Path to project rubric JSON")
    parser.add_argument("--rubric-key", help="Section key inside rubric JSON")
    parser.add_argument("--box-threshold", type=float, default=0.30)
    parser.add_argument("--forbidden-threshold", type=float, default=0.45, help="Higher threshold for forbidden objects to reduce wide-shot false positives")
    parser.add_argument("--scale-tol", type=float, default=0.45, help="Relative area ratio tolerance vs ref")
    parser.add_argument("--no-detect", action="store_true", help="Skip Grounding DINO")
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument(
        "--vlm-backend",
        choices=["auto", "ollama", "transformers", "off"],
        default="auto",
        help="VLM backend (default: auto -> tries Ollama, falls back to local Transformers Qwen3-VL)",
    )
    parser.add_argument("--ollama-model", default=DEFAULT_OLLAMA_MODEL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--vlm-model-dir", default=str(DEFAULT_HF_VLM_DIR))
    parser.add_argument("--out-dir", default="qa_local_out")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    crops_dir = out_dir / "crops"
    out_dir.mkdir(parents=True, exist_ok=True)

    rubric = load_rubric(Path(args.rubric) if args.rubric else None, args.rubric_key)
    forbidden = list(dict.fromkeys((rubric.get("forbidden") or []) + args.forbidden))
    required = list(dict.fromkeys((rubric.get("required") or []) + args.required))
    scale_checks = rubric.get("scale_checks") or []
    scale_labels = [sc["label"] for sc in scale_checks if isinstance(sc, dict) and sc.get("label")]
    detect_labels = list(dict.fromkeys(forbidden + required + scale_labels + (rubric.get("detect") or []) + args.detect))
    vlm_checks = list(dict.fromkeys((rubric.get("vlm_checks") or []) + args.check))

    ref_path = Path(args.ref).resolve() if args.ref else None
    ref_img = load_rgb(ref_path) if ref_path and ref_path.exists() else None

    # Resolve VLM backend up front
    vlm_backend = args.vlm_backend
    vlm_model_name = "none"
    if vlm_checks and vlm_backend != "off":
        if vlm_backend in ("auto", "ollama") and ollama_available(args.ollama_url):
            models = ollama_list_models(args.ollama_url)
            if any(m == args.ollama_model or m.startswith(args.ollama_model.split(":")[0]) for m in models):
                vlm_backend = "ollama"
                vlm_model_name = args.ollama_model
            elif vlm_backend == "auto":
                vlm_backend = "transformers"
                vlm_model_name = Path(args.vlm_model_dir).name
            else:
                print(f"[QA] Ollama running, but model '{args.ollama_model}' not found. Available: {models}")
                vlm_backend = "off"
        elif vlm_backend == "auto":
            vlm_backend = "transformers"
            vlm_model_name = Path(args.vlm_model_dir).name
        elif vlm_backend == "ollama":
            print(f"[QA] Ollama not reachable at {args.ollama_url}; skipping VLM audit.")
            vlm_backend = "off"
        else:
            vlm_model_name = Path(args.vlm_model_dir).name
    else:
        vlm_backend = "off"

    # Tier 1: Grounding DINO
    detector = None
    ref_dets: List[Dict[str, Any]] = []
    if not args.no_detect and detect_labels:
        detector = GroundingDINODetector(device=args.device)
        if ref_img is not None:
            ref_dets = detector.detect(ref_img, detect_labels, box_threshold=args.box_threshold)

    items = []
    for raw_p in args.images:
        img_path = Path(raw_p).resolve()
        if not img_path.exists():
            items.append({"image": str(img_path), "status": "FAIL", "issues": ["[FAIL] File not found"]})
            continue
        img = load_rgb(img_path)
        issues: List[str] = []
        status = "PASS"
        saved_crops: List[str] = []

        lab_delta = compare_lab(img, ref_img) if ref_img is not None else None
        if lab_delta and abs(lab_delta["delta_L"]) > 38.0:
            status = worst_status(status, "WARN")
            issues.append(f"[WARN] Large luminance delta vs ref (dL={lab_delta['delta_L']:+.1f})")

        dets: List[Dict[str, Any]] = []
        if detector is not None:
            dets = detector.detect(img, detect_labels, box_threshold=args.box_threshold)
            for lbl in forbidden:
                hit = best_match(dets, lbl)
                if hit and hit["score"] >= args.forbidden_threshold:
                    status = worst_status(status, "FAIL")
                    issues.append(f"[FAIL] Forbidden object detected: '{lbl}' (score={hit['score']:.2f}, box={hit['box']})")
                    crops_dir.mkdir(parents=True, exist_ok=True)
                    cp = crops_dir / f"{img_path.stem}_FORBIDDEN_{lbl.replace(' ', '_')}.jpg"
                    crop_with_margin(img, hit["box"], 0.35).save(cp, quality=92)
                    saved_crops.append(str(cp))

            for lbl in required:
                hit = best_match(dets, lbl)
                if not hit:
                    status = worst_status(status, "WARN")
                    issues.append(f"[WARN] Required object not detected: '{lbl}'")

            for lbl in list(dict.fromkeys(scale_labels + args.detect)):
                hit = best_match(dets, lbl)
                if not hit:
                    continue
                crops_dir.mkdir(parents=True, exist_ok=True)
                t_crop = crop_with_margin(img, hit["box"], 0.30)
                ref_hit = best_match(ref_dets, lbl) if ref_dets else None
                if ref_hit and ref_img is not None:
                    r_crop = crop_with_margin(ref_img, ref_hit["box"], 0.30)
                    strip = make_side_by_side(
                        r_crop, t_crop, f"REF {lbl} ({ref_hit['area_ratio']*100:.2f}%)", f"TARGET ({hit['area_ratio']*100:.2f}%)"
                    )
                    cp = crops_dir / f"{img_path.stem}_COMPARE_{lbl.replace(' ', '_')}.jpg"
                    strip.save(cp, quality=92)
                    saved_crops.append(str(cp))
                    if ref_hit["area_ratio"] > 0:
                        rel_diff = abs(hit["area_ratio"] - ref_hit["area_ratio"]) / ref_hit["area_ratio"]
                        tol = float(args.scale_tol)
                        for sc in scale_checks:
                            if sc.get("label", "").lower() == lbl.lower() and "max_ratio_diff" in sc:
                                tol = float(sc["max_ratio_diff"])
                        if rel_diff > tol:
                            status = worst_status(status, "WARN")
                            issues.append(
                                f"[WARN] Scale drift on '{lbl}': area {hit['area_ratio']*100:.2f}% vs ref "
                                f"{ref_hit['area_ratio']*100:.2f}% (diff={rel_diff*100:.0f}%, tol={tol*100:.0f}%)"
                            )
                else:
                    cp = crops_dir / f"{img_path.stem}_CROP_{lbl.replace(' ', '_')}.jpg"
                    t_crop.save(cp, quality=92)
                    saved_crops.append(str(cp))

        # Build overall comparison strip if --ref provided
        if ref_img is not None and not args.no_detect:
            crops_dir.mkdir(parents=True, exist_ok=True)
            strip_all = make_side_by_side(ref_img, img, f"REF: {ref_path.name}", f"TARGET: {img_path.name}", target_h=480)
            cp_all = crops_dir / f"{img_path.stem}_FULL_COMPARE.jpg"
            strip_all.save(cp_all, quality=90)
            saved_crops.append(str(cp_all))

        items.append({
            "image": str(img_path),
            "status": status,
            "lab_delta": lab_delta,
            "detections": dets,
            "crops": saved_crops,
            "issues": issues,
            "vlm": None,
        })

    if detector is not None:
        detector.unload()

    # Tier 2: Local VLM
    if vlm_backend != "off" and vlm_checks:
        prompt = build_vlm_prompt(vlm_checks, has_ref=ref_img is not None)
        for item in items:
            ip = Path(item["image"])
            if not ip.exists():
                continue
            imgs_in = [ref_img, load_rgb(ip)] if ref_img is not None else [load_rgb(ip)]
            if vlm_backend == "ollama":
                res = run_ollama_vlm(imgs_in, prompt, model=args.ollama_model, url=args.ollama_url)
            else:
                res = run_transformers_vlm(imgs_in, prompt, model_dir=Path(args.vlm_model_dir))
            item["vlm"] = res
            v_status = str(res.get("verdict", "WARN")).upper()
            item["status"] = worst_status(item["status"], v_status)

    summary = {
        "total": len(items),
        "pass": sum(1 for x in items if x["status"] == "PASS"),
        "warn": sum(1 for x in items if x["status"] == "WARN"),
        "fail": sum(1 for x in items if x["status"] == "FAIL"),
        "vlm_backend": vlm_backend,
        "vlm_model": vlm_model_name,
    }
    report = {"summary": summary, "items": items}
    json_p = out_dir / "local_qa_report.json"
    md_p = out_dir / "local_qa_report.md"
    json_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    write_markdown(report, md_p)
    print(f"[QA SUMMARY] {summary['pass']} PASS / {summary['warn']} WARN / {summary['fail']} FAIL | VLM={vlm_backend}:{vlm_model_name}")
    print(f"Reports: {md_p} | {json_p}")
    if summary["fail"] > 0:
        sys.exit(2)


if __name__ == "__main__":
    main()
