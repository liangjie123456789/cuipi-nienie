#!/usr/bin/env python3
"""
Reusable Static, 44-Clip Audio, WebP Materials, Compatibility & Perf QA Checker
for 脆皮捏捏 (V10 baseline, V11, and future releases).

Usage:
    python3 tests/check_static_and_audio.py <path/to/game.html> [--baseline-samples-sha <sha256>] [--json-out docs/qa/results/out.json]

Zero external dependencies (Python 3 stdlib only).
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import math
import os
import re
import struct
import sys
from datetime import datetime, timezone

EXPECTED_CATEGORIES = {
    "tap": 3,
    "tick": 4,
    "snap": 5,
    "tear": 5,
    "bit": 6,
    "fold": 5,
    "snow": 8,
    "rub": 4,
    "crush": 4,
}
V10_SAMPLES_SHA256 = "73eb71a04f80bec3d214cc8eaad817c4a9a947e19c367a5b5631e585576c595d"
SAMPLE_RATE = 29400


def parse_webp_info(raw: bytes) -> dict:
    if len(raw) < 30 or raw[:4] != b"RIFF" or raw[8:12] != b"WEBP":
        return {"valid_webp": False}
    chunk = raw[12:16].decode("ascii", errors="replace")
    info = {"valid_webp": True, "chunk": chunk, "bytes": len(raw)}
    if chunk == "VP8X" and len(raw) >= 30:
        flags = raw[20]
        w = 1 + int.from_bytes(raw[24:27], "little")
        h = 1 + int.from_bytes(raw[27:30], "little")
        info.update({"width": w, "height": h, "has_alpha": bool(flags & 0x10)})
    elif chunk == "VP8L" and len(raw) >= 25:
        bits = int.from_bytes(raw[21:25], "little")
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        info.update({"width": w, "height": h, "has_alpha": bool((bits >> 28) & 1)})
    elif chunk == "VP8 " and len(raw) >= 30:
        w = struct.unpack("<H", raw[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", raw[28:30])[0] & 0x3FFF
        info.update({"width": w, "height": h, "has_alpha": False})
    return info


def analyze_audio(html_text: str, baseline_sha: str | None) -> dict:
    m = re.search(r"const samples=(\{.*?\});", html_text)
    if not m:
        return {"ok": False, "error": "const samples={...}; not found"}

    raw_json = m.group(1)
    sha256 = hashlib.sha256(raw_json.encode("utf-8")).hexdigest()
    samples = json.loads(raw_json)

    categories = {}
    clip_details = []
    anomalies = []
    total_clips = 0
    total_bytes = 0
    total_duration_s = 0.0

    for cat, clips in samples.items():
        categories[cat] = len(clips)
        total_clips += len(clips)
        for idx, b64 in enumerate(clips):
            clip_id = f"{cat}[{idx}]"
            try:
                pcm = base64.b64decode(b64, validate=True)
            except Exception as exc:
                anomalies.append({"clip": clip_id, "issue": f"invalid base64: {exc}"})
                continue
            nbytes = len(pcm)
            total_bytes += nbytes
            if nbytes == 0 or nbytes % 2 != 0:
                anomalies.append({"clip": clip_id, "issue": f"invalid PCM byte length: {nbytes}"})
                continue
            nsamples = nbytes // 2
            vals = struct.unpack(f"<{nsamples}h", pcm)
            dur = nsamples / SAMPLE_RATE
            total_duration_s += dur
            peak = max(abs(v) for v in vals) / 32768.0
            rms = math.sqrt(sum(v * v for v in vals) / nsamples) / 32768.0
            rms_dbfs = 20.0 * math.log10(max(rms, 1e-9))
            mean_dc = (sum(vals) / nsamples) / 32768.0
            clipped = sum(1 for v in vals if v == 32767 or v == -32768)
            if peak < 0.01:
                anomalies.append({"clip": clip_id, "issue": f"near-silent clip (peak={peak:.5f})"})
            if dur < 0.015:
                anomalies.append({"clip": clip_id, "issue": f"abnormally short clip ({dur*1000:.1f} ms)"})
            clip_details.append(
                {
                    "id": clip_id,
                    "bytes": nbytes,
                    "samples": nsamples,
                    "duration_ms": round(dur * 1000.0, 2),
                    "peak": round(peak, 4),
                    "rms_dbfs": round(rms_dbfs, 2),
                    "dc_offset": round(mean_dc, 5),
                    "clipped_samples": clipped,
                }
            )

    expected_total = sum(EXPECTED_CATEGORIES.values())
    cat_match = categories == EXPECTED_CATEGORIES
    if not cat_match:
        anomalies.append({"clip": "CATEGORIES", "issue": f"expected {EXPECTED_CATEGORIES}, got {categories}"})

    sha_matches_baseline = (sha256 == baseline_sha) if baseline_sha else None
    if baseline_sha and not sha_matches_baseline:
        anomalies.append({"clip": "SHA256", "issue": f"samples sha256 mismatch vs baseline ({sha256} != {baseline_sha})"})

    return {
        "ok": cat_match and total_clips == expected_total and len(anomalies) == 0,
        "total_clips": total_clips,
        "expected_clips": expected_total,
        "categories": categories,
        "samples_sha256": sha256,
        "matches_v10_baseline_sha": sha_matches_baseline,
        "raw_json_bytes": len(raw_json),
        "decoded_pcm_bytes": total_bytes,
        "total_duration_s": round(total_duration_s, 3),
        "min_duration_ms": min((c["duration_ms"] for c in clip_details), default=0),
        "max_duration_ms": max((c["duration_ms"] for c in clip_details), default=0),
        "min_peak": min((c["peak"] for c in clip_details), default=0),
        "max_peak": max((c["peak"] for c in clip_details), default=0),
        "anomalies": anomalies,
        "clips": clip_details,
    }


def analyze_materials(html_text: str) -> dict:
    m = re.search(r'<script[^>]*id="materials"[^>]*>(.*?)</script>', html_text, re.S)
    if not m:
        return {"present": False, "count": 0, "textures": []}
    data = json.loads(m.group(1))
    textures = []
    anomalies = []
    for idx, item in enumerate(data):
        src = item.get("src", "")
        profile = item.get("profile", [])
        if not src.startswith("data:image/webp;base64,"):
            anomalies.append({"index": idx, "issue": "src is not data:image/webp;base64"})
            continue
        b64 = src.split(",", 1)[1]
        raw = base64.b64decode(b64, validate=True)
        w_info = parse_webp_info(raw)
        if not w_info.get("valid_webp"):
            anomalies.append({"index": idx, "issue": "invalid WebP header"})
        if len(profile) != 129:
            anomalies.append({"index": idx, "issue": f"profile length {len(profile)} != 129"})
        if len(src) > 750000:
            anomalies.append({"index": idx, "issue": f"src length {len(src)} exceeds loadFood 750000 cap"})
        textures.append(
            {
                "index": idx,
                "hx": item.get("hx"),
                "map": item.get("map"),
                "profile_len": len(profile),
                "src_len": len(src),
                **w_info,
            }
        )
    return {
        "present": True,
        "ok": len(anomalies) == 0 and len(textures) == len(data),
        "count": len(data),
        "total_decoded_webp_bytes": sum(t.get("bytes", 0) for t in textures),
        "total_rgba_memory_mb_est": round(sum(t.get("width", 0) * t.get("height", 0) * 4 for t in textures) / (1024 * 1024), 2),
        "textures": textures,
        "anomalies": anomalies,
    }


def analyze_flavors(html_text: str) -> dict:
    m = re.search(r"const flavors=\[(.*?)\];", html_text, re.S)
    if not m:
        return {"ok": False, "error": "const flavors=[...] not found"}
    entries = re.findall(r"\{kind:'([^']+)',name:'([^']+)'[^}]*\}", m.group(1))
    return {
        "ok": len(entries) == 7 and 'id="dots"' in html_text and 'id="prev"' in html_text and 'id="next"' in html_text,
        "count": len(entries),
        "flavors": [{"index": i, "kind": k, "name": n} for i, (k, n) in enumerate(entries)],
    }


def analyze_compat_and_audio_lifecycle(html_text: str) -> dict:
    lines = html_text.splitlines()

    def find_lines(pattern):
        return [i + 1 for i, l in enumerate(lines) if re.search(pattern, l)]

    csp_m = re.search(r'Content-Security-Policy"\s+content="([^"]+)"', html_text)
    csp = csp_m.group(1) if csp_m else ""

    checks = {
        "csp": csp,
        "csp_allows_img_data": "img-src data:" in csp,
        "csp_allows_media_data": "media-src data:" in csp,
        "has_touch_action_none": "touch-action:none" in html_text,
        "has_overscroll_none": "overscroll-behavior:none" in html_text,
        "ios_audio_session_playback": "navigator.audioSession.type='playback'" in html_text,
        "silent_wav_unlock_el": "makeSilentWav" in html_text and "playsinline" in html_text,
        "weixin_jsbridge_ready": "WeixinJSBridgeReady" in html_text,
        "canvas_2d_filter_blur_lines": find_lines(r"\.filter\s*=\s*'blur"),
        "visibilitychange_lines": find_lines(r"visibilitychange"),
        "pageshow_listener_lines": find_lines(r"pageshow"),
        "audio_statechange_listener_lines": find_lines(r"onstatechange|statechange"),
        "thump_requires_running_lines": find_lines(r"function thump|ac\.state!=='running'"),
        "rub_sound_lines": find_lines(r"function rubSound|friction=play\('rub'"),
        "button_keydown_guard_lines": find_lines(r"tagName==='BUTTON'"),
        "aria_tab_uses_aria_current_lines": find_lines(r"aria-current"),
    }

    risks = []
    if checks["canvas_2d_filter_blur_lines"]:
        risks.append("Uses CanvasRenderingContext2D.filter='blur(...)' (unsupported in iOS Safari < 17.2; falls back to hard unblurred silhouette shadow).")
    if not checks["pageshow_listener_lines"]:
        risks.append("No 'pageshow' recovery hook for iOS Safari BFCache / WeChat return.")
    if not checks["audio_statechange_listener_lines"]:
        risks.append("No AudioContext 'statechange' listener to track iOS 'interrupted' transitions.")
    if checks["thump_requires_running_lines"]:
        risks.append("thump() returns early when ac.state !== 'running', dropping impact thump on async first-tap/post-BG resume.")
    if checks["rub_sound_lines"]:
        risks.append("rubSound() calls play('rub', 0, ...) even when ac.state !== 'running', queueing untracked 0-gain rub sources on delayed unlock.")
    if checks["button_keydown_guard_lines"]:
        risks.append("keydown early-returns on e.target.tagName==='BUTTON', blocking ArrowLeft/ArrowRight after clicking #prev/#next/#dots.")

    return {"checks": checks, "static_risks": risks}


def analyze_perf_static(html_text: str) -> dict:
    fs_m = re.search(r"const fs=`(.*?)`;", html_text, re.S)
    fs_text = fs_m.group(1) if fs_m else ""
    fs_loops = re.findall(r"for\s*\([^)]*\)", fs_text)
    render_scale_cap = re.search(r"renderScale=min\([^;\n]*,(\d+)\)", html_text)
    passes_expr = re.search(r"const passes=Math\.ceil\(dt\*(\d+)\)", html_text)
    mash_substep = re.search(r"const n=Math\.ceil\(dt/([.\d]+)\)", html_text)
    tex_uploads = re.findall(r"texSubImage2D\([^)]+\)", html_text)
    return {
        "file_bytes": len(html_text.encode("utf-8")),
        "file_mb": round(len(html_text.encode("utf-8")) / (1024 * 1024), 2),
        "total_lines": len(html_text.splitlines()),
        "glsl_loop_count": len(fs_loops),
        "render_scale_cap": int(render_scale_cap.group(1)) if render_scale_cap else None,
        "fluid_passes_multiplier": int(passes_expr.group(1)) if passes_expr else None,
        "mash_substep_dt": float(mash_substep.group(1)) if mash_substep else None,
        "per_frame_texSubImage2D_sites": len(tex_uploads),
    }


def main():
    parser = argparse.ArgumentParser(description="Static, audio & material QA checker for 脆皮捏捏")
    parser.add_argument("html_path", nargs="?", default=os.path.join(os.path.dirname(__file__), "..", "index.html"))
    parser.add_argument("--baseline-samples-sha", default=None, help="Expected samples SHA-256 (optional)")
    parser.add_argument("--json-out", help="Write full JSON report to this path")
    args = parser.parse_args()

    html_path = os.path.abspath(args.html_path)
    with open(html_path, "r", encoding="utf-8") as f:
        html_text = f.read()

    title_m = re.search(r"<title>(.*?)</title>", html_text)
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "target_file": os.path.basename(html_path),
        "title": title_m.group(1) if title_m else "",
        "audio_integrity": analyze_audio(html_text, args.baseline_samples_sha),
        "materials": analyze_materials(html_text),
        "flavors": analyze_flavors(html_text),
        "compat_and_audio_lifecycle": analyze_compat_and_audio_lifecycle(html_text),
        "perf_static": analyze_perf_static(html_text),
    }

    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as out:
            json.dump(report, out, ensure_ascii=False, indent=2)

    a = report["audio_integrity"]
    m = report["materials"]
    fl = report["flavors"]
    pf = report["perf_static"]
    print(f"=== QA Static Check: {report['target_file']} ({report['title']}) ===")
    print(f"[Audio] ok={a['ok']} clips={a['total_clips']}/{a['expected_clips']} dur={a['total_duration_s']}s sha256={a['samples_sha256']} baseline_match={a['matches_v10_baseline_sha']}")
    print(f"[Materials] present={m['present']} count={m['count']} webp_bytes={m.get('total_decoded_webp_bytes', 0)} est_rgba_mb={m.get('total_rgba_memory_mb_est', 0)}")
    for t in m.get("textures", []):
        print(f"   tex[{t['index']}]: {t.get('width')}x{t.get('height')} {t.get('chunk')} alpha={t.get('has_alpha')} {t.get('bytes')}B profile={t.get('profile_len')}")
    print(f"[Flavors] ok={fl['ok']} count={fl['count']} names={[x['name'] for x in fl['flavors']]}")
    print(f"[Perf Static] {pf['file_mb']}MB ({pf['file_bytes']}B) glsl_loops={pf['glsl_loop_count']} renderScaleCap={pf['render_scale_cap']} texUploads={pf['per_frame_texSubImage2D_sites']}")
    print(f"[Static Risks] {len(report['compat_and_audio_lifecycle']['static_risks'])}")
    for idx, r in enumerate(report["compat_and_audio_lifecycle"]["static_risks"], 1):
        print(f"   R{idx}: {r}")

    ok = a["ok"] and fl["ok"] and (not m["present"] or m["ok"])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
