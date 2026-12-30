#!/usr/bin/env python3
"""
Static, 44-clip Audio Integrity, Audio-Unlock & Shader Complexity QA Checker
for 脆皮捏捏 (index.html).

Usage:
    python3 qa/check_static_and_audio.py [path/to/index.html] [--json-out qa/results/out.json]

Zero external dependencies (Python 3 stdlib only). Reusable for V10, V11, and future releases.
"""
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
SAMPLE_RATE = 29400


def analyze_audio(html_text: str) -> dict:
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
                anomalies.append({"clip": clip_id, "issue": f"invalid 16-bit PCM byte length: {nbytes}"})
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
        anomalies.append(
            {
                "clip": "CATEGORIES",
                "issue": f"expected {EXPECTED_CATEGORIES}, got {categories}",
            }
        )

    return {
        "ok": cat_match and total_clips == expected_total and len(anomalies) == 0,
        "total_clips": total_clips,
        "expected_clips": expected_total,
        "categories": categories,
        "samples_sha256": sha256,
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


def analyze_flavors(html_text: str) -> dict:
    m = re.search(r"const flavors=\[(.*?)\];", html_text, re.S)
    if not m:
        return {"ok": False, "error": "const flavors=[...] not found"}

    block = m.group(1)
    entries = re.findall(r"\{kind:'([^']+)',name:'([^']+)'[^}]*\}", block)
    kinds = [k for k, _ in entries]
    names = [n for _, n in entries]

    # Check shape handlers in JS curve() and initFilling()
    curve_m = re.search(r"function curve\(x,y\)\{(.*?)\n\}", html_text, re.S)
    init_m = re.search(r"function initFilling\(\)\{(.*?)\n\}", html_text, re.S)
    curve_body = curve_m.group(1) if curve_m else ""
    init_body = init_m.group(1) if init_m else ""

    has_dots_dom = 'id="dots"' in html_text
    has_prev_next = 'id="prev"' in html_text and 'id="next"' in html_text

    return {
        "ok": len(entries) == 7 and has_dots_dom and has_prev_next,
        "count": len(entries),
        "flavors": [{"index": i, "kind": k, "name": n} for i, (k, n) in enumerate(entries)],
        "has_dots_ui": has_dots_dom,
        "has_prev_next_ui": has_prev_next,
        "curve_custom_kinds": [k for k in kinds if f"'{k}'" in curve_body],
        "initFilling_custom_kinds": [k for k in kinds if f"'{k}'" in init_body],
    }


def analyze_audio_lifecycle(html_text: str) -> dict:
    lines = html_text.splitlines()

    def find_lines(pattern):
        return [i + 1 for i, l in enumerate(lines) if re.search(pattern, l)]

    checks = {
        "csp_allows_media_data": "media-src data:" in html_text,
        "ios_audio_session_playback": "navigator.audioSession.type='playback'" in html_text,
        "silent_wav_unlock_el": "makeSilentWav" in html_text and "playsinline" in html_text,
        "weixin_jsbridge_ready": "WeixinJSBridgeReady" in html_text,
        "gesture_unlock_events": find_lines(r"\['touchstart','touchend','click'\]"),
        "visibilitychange_lines": find_lines(r"visibilitychange"),
        "pageshow_listener_lines": find_lines(r"pageshow"),
        "audio_statechange_listener_lines": find_lines(r"onstatechange|statechange"),
        "interrupted_state_check_lines": find_lines(r"interrupted"),
        "thump_requires_running_lines": find_lines(r"function thump|ac\.state!=='running'"),
        "play_queues_when_not_running_lines": find_lines(r"ac\.resume\(\)\.then\(\(\)=>\{startSample"),
        "rub_sound_lines": find_lines(r"function rubSound|friction=play\('rub'"),
    }

    findings = []
    if not checks["pageshow_listener_lines"]:
        findings.append(
            "No window 'pageshow' / 'focus' recovery hook (iOS Safari BFCache / WeChat return sometimes fires pageshow without visibilitychange)."
        )
    if not checks["audio_statechange_listener_lines"]:
        findings.append(
            "No AudioContext 'statechange' listener to observe iOS 'interrupted' -> 'suspended' transitions cleanly."
        )
    if checks["thump_requires_running_lines"]:
        findings.append(
            "thump() immediately returns when ac.state !== 'running', so the low-frequency impact thump is dropped on the very first press (and first press after background if resume is async)."
        )
    if checks["rub_sound_lines"] and checks["play_queues_when_not_running_lines"]:
        findings.append(
            "rubSound() calls play('rub', 0, ...); when ac.state !== 'running', play() returns null while still queuing ac.resume().then(() => startSample('rub', 0, ...)), potentially spawning untracked 0-gain rub BufferSources until audio unlocks."
        )

    return {"checks": checks, "static_risk_findings": findings}


def analyze_perf_static(html_text: str) -> dict:
    fs_m = re.search(r"const fs=`(.*?)`;", html_text, re.S)
    fs_text = fs_m.group(1) if fs_m else ""
    fs_loops = re.findall(r"for\s*\([^)]*\)", fs_text)

    # Check high-cost functions in JS
    render_scale_cap = re.search(r"renderScale=min\([^;\n]*,(\d+)\)", html_text)
    passes_expr = re.search(r"const passes=Math\.ceil\(dt\*(\d+)\)", html_text)
    mash_substep = re.search(r"const n=Math\.ceil\(dt/([.\d]+)\)", html_text)
    tex_uploads = re.findall(r"texSubImage2D\([^)]+\)", html_text)

    return {
        "file_bytes": len(html_text.encode("utf-8")),
        "total_lines": len(html_text.splitlines()),
        "glsl_loop_count": len(fs_loops),
        "glsl_loops": fs_loops,
        "render_scale_cap": int(render_scale_cap.group(1)) if render_scale_cap else None,
        "fluid_passes_multiplier": int(passes_expr.group(1)) if passes_expr else None,
        "mash_substep_dt": float(mash_substep.group(1)) if mash_substep else None,
        "per_frame_texSubImage2D_sites": len(tex_uploads),
    }


def main():
    parser = argparse.ArgumentParser(description="Static & audio QA check for 脆皮捏捏")
    parser.add_argument(
        "html_path",
        nargs="?",
        default=os.path.join(os.path.dirname(__file__), "..", "index.html"),
        help="Path to index.html",
    )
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
        "audio_integrity": analyze_audio(html_text),
        "flavors": analyze_flavors(html_text),
        "audio_lifecycle": analyze_audio_lifecycle(html_text),
        "perf_static": analyze_perf_static(html_text),
    }

    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as out:
            json.dump(report, out, ensure_ascii=False, indent=2)

    a = report["audio_integrity"]
    fl = report["flavors"]
    pf = report["perf_static"]
    print(f"=== Static & Audio QA Summary ({report['title']}) ===")
    print(f"[Audio] ok={a['ok']} clips={a['total_clips']}/{a['expected_clips']} "
          f"total_dur={a['total_duration_s']}s sha256={a['samples_sha256'][:16]}...")
    print(f"        categories={a['categories']} anomalies={len(a['anomalies'])}")
    print(f"[Flavors] ok={fl['ok']} count={fl['count']} names={[x['name'] for x in fl['flavors']]}")
    print(f"[Audio Lifecycle] static risks={len(report['audio_lifecycle']['static_risk_findings'])}")
    for idx, r in enumerate(report["audio_lifecycle"]["static_risk_findings"], 1):
        print(f"   R{idx}: {r}")
    print(f"[Perf Static] file={pf['file_bytes']}B glsl_loops={pf['glsl_loop_count']} "
          f"renderScaleCap={pf['render_scale_cap']} texUploads={pf['per_frame_texSubImage2D_sites']}")

    sys.exit(0 if (a["ok"] and fl["ok"]) else 1)


if __name__ == "__main__":
    main()
