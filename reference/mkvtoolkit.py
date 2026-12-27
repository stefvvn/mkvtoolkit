"""
MKV Toolkit — Audio Fixer + Crop Tool
A single-file GUI application combining audio conversion and
time-based cropping for MKV files.
"""

import json
import subprocess
import sys
import os
import re
import argparse
import threading
import signal
from pathlib import Path
from datetime import timedelta

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:
    print("Tkinter is required. Please install it and try again.")
    sys.exit(1)

# Optional: drag-and-drop support
_HAS_DND = False
try:
    import tkinterdnd2
    _HAS_DND = True
except ImportError:
    pass

# ═══════════════════════════════════════════════════════════
# Configuration & Persistence
# ═══════════════════════════════════════════════════════════

_DEFAULT_FFMPEG = r"E:\DoVi Scripts\tools\ffmpeg.exe"
_DEFAULT_FFPROBE = r"E:\DoVi Scripts\tools\ffprobe.exe"
_CONFIG_PATH = Path(__file__).with_name(".mkvtoolkit_config.json")


def _load_config():
    """Load persisted settings from disk, or return defaults."""
    defaults = {"ffmpeg": _DEFAULT_FFMPEG, "ffprobe": _DEFAULT_FFPROBE}
    if _CONFIG_PATH.exists():
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k in defaults:
                if k not in data or not data[k]:
                    data[k] = defaults[k]
            return data
        except Exception:
            pass
    return defaults


def _save_config(cfg):
    """Persist settings to disk."""
    try:
        with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


_config = _load_config()
FFMPEG = _config["ffmpeg"]
FFPROBE = _config["ffprobe"]

# Color / style constants
BG_DARK = "#f1f5f5"
BG_PANEL = "#ffffff"
BG_INPUT = "#e5eded"
FG_TEXT = "#0d1b20"
FG_DIM = "#293b41"
FG_ACCENT = "#074b42"
FG_GREEN = "#104d36"
FG_RED = "#872432"
FG_YELLOW = "#624000"
ACCENT = "#075e53"
ACCENT_HOVER = "#064b43"
BTN_GREEN = ACCENT
BTN_GREEN_HOVER = ACCENT_HOVER

# Stream-type accent colors (#7)
COLOR_VIDEO = "#173e70"    # blue
COLOR_AUDIO = FG_GREEN     # green
COLOR_SUBTITLE = FG_YELLOW # yellow

# Alternating row backgrounds (#9)
ROW_BG_EVEN = "#ffffff"
ROW_BG_ODD = "#edf2f2"
ROW_BG_HOVER = "#d5e6e1"   # (#11)

# Progress bar state colors (#10)
PROGRESS_BLUE = "#1c528b"
PROGRESS_GREEN = "#176344"
PROGRESS_RED = "#a92d38"


# ═══════════════════════════════════════════════════════════
# Shared Utilities
# ═══════════════════════════════════════════════════════════

def probe_mkv(path):
    """Probe an MKV file and return parsed JSON info."""
    cmd = [
        FFPROBE,
        "-v", "error",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return json.loads(result.stdout)


_RE_TIME = re.compile(r"time=(\d{2}):(\d{2}):(\d{2})\.(\d{2})")


def _parse_ffmpeg_time(line):
    """Extract elapsed seconds from an FFmpeg progress line like 'time=00:12:34.56'."""
    m = _RE_TIME.search(line)
    if m:
        h, mi, s, cs = int(m[1]), int(m[2]), int(m[3]), int(m[4])
        return h * 3600 + mi * 60 + s + cs / 100.0
    return None


def run_ffmpeg(cmd, log_callback=None, dry_run=False,
               progress_callback=None, total_seconds=None,
               proc_holder=None, command_holder=None):
    """
    Run an FFmpeg command.  Streams stderr line-by-line to *log_callback*.

    *progress_callback(pct)*  — called with 0‥100 float percentage.
    *total_seconds*           — file duration in seconds (for % calc).
    *proc_holder*             — mutable list; proc_holder[0] is set to the
                                Popen object so the caller can kill it.
    *command_holder*          — mutable list; command_holder[0] is set to the
                                command string so the caller can copy it.
    Returns True on success, raises on error.
    """
    # Store the command string for the copy button
    if command_holder is not None:
        command_holder[0] = " ".join(cmd)

    if log_callback:
        log_callback(f"▶ Command:\n  {' '.join(cmd)}\n")
    if dry_run:
        if log_callback:
            log_callback("🧪 DRY RUN — command NOT executed\n")
        if progress_callback:
            progress_callback(100.0)
        return True

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )

    # Allow external cancellation
    if proc_holder is not None:
        proc_holder[0] = proc

    # Stream stderr (where ffmpeg writes progress)
    for line in proc.stderr:
        line = line.rstrip()
        if not line:
            continue
        if log_callback:
            log_callback(line + "\n")
        # Parse progress
        if progress_callback and total_seconds and total_seconds > 0:
            elapsed = _parse_ffmpeg_time(line)
            if elapsed is not None:
                pct = min(elapsed / total_seconds * 100.0, 100.0)
                progress_callback(pct)

    proc.wait()
    if proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, cmd)
    if progress_callback:
        progress_callback(100.0)
    return True


def format_duration(seconds):
    """Convert seconds (float/int) to HH:MM:SS."""
    if seconds is None:
        return "N/A"
    try:
        s = int(float(seconds))
    except (ValueError, TypeError):
        return "N/A"
    return str(timedelta(seconds=s))


def parse_time_to_seconds(t):
    """Parse HH:MM:SS or MM:SS or SS to total seconds. Returns None on failure."""
    t = t.strip()
    parts = t.split(":")
    try:
        parts = [float(p) for p in parts]
    except ValueError:
        return None
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 1:
        return parts[0]
    return None


def human_size(nbytes):
    """Return a human-readable file size."""
    try:
        nbytes = int(nbytes)
    except (ValueError, TypeError):
        return "N/A"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(nbytes) < 1024:
            return f"{nbytes:.1f} {unit}"
        nbytes /= 1024
    return f"{nbytes:.1f} PB"


def size_diff_str(input_size, output_size):
    """Return a human-readable size comparison string, e.g. '📊 Size: 12.4 GB → 8.2 GB (-34%)'."""
    try:
        inp = int(input_size)
        out = int(output_size)
    except (ValueError, TypeError):
        return None
    if inp <= 0:
        return None
    pct = ((out - inp) / inp) * 100
    sign = "+" if pct > 0 else ""
    return f"📊 Size: {human_size(inp)} → {human_size(out)} ({sign}{pct:.0f}%)"


def codec_display(codec_name):
    """Return a friendly codec name."""
    mapping = {
        "hevc": "HEVC (H.265)",
        "h264": "AVC (H.264)",
        "h265": "HEVC (H.265)",
        "av1": "AV1",
        "vp9": "VP9",
        "aac": "AAC",
        "ac3": "AC-3",
        "eac3": "E-AC-3 (DDP)",
        "dts": "DTS",
        "truehd": "TrueHD",
        "flac": "FLAC",
        "opus": "Opus",
        "pcm_s16le": "PCM 16-bit",
        "pcm_s24le": "PCM 24-bit",
        "subrip": "SRT",
        "ass": "ASS/SSA",
        "hdmv_pgs_subtitle": "PGS",
    }
    return mapping.get(codec_name, codec_name.upper())


# ═══════════════════════════════════════════════════════════
# Audio-tool logic
# ═══════════════════════════════════════════════════════════

def get_language(stream):
    return stream.get("tags", {}).get("language", "und")

def get_title(stream):
    return stream.get("tags", {}).get("title", "").strip()

def channel_layout(stream):
    ch = stream.get("channels")
    if ch == 8: return "7.1"
    if ch == 6: return "5.1"
    if ch == 2: return "2.0"
    if ch == 1: return "1.0"
    return f"{ch}ch" if ch else ""

def is_commentary(title):
    t = title.lower()
    return "commentary" in t or "comment" in t

def smart_title(stream, target_codec):
    orig_title = get_title(stream)
    ch = channel_layout(stream)
    if orig_title and is_commentary(orig_title):
        return orig_title
    codec_labels = {"eac3": f"EAC3 {ch}".strip()}
    new_codec = codec_labels.get(target_codec)
    if not new_codec:
        return orig_title
    cleaned = orig_title
    for token in ("DTS-HD MA", "DTS-HD", "DTS", "TRUEHD", "FLAC", "OPUS", "AC3", "E-AC-3", "EAC3"):
        cleaned = cleaned.replace(token, "")
    cleaned = cleaned.strip()
    return f"{cleaned} {new_codec}".strip() if cleaned else new_codec


def plan_audio_streams(audio_streams, choice):
    plan = []
    first_eac3 = True
    selected_idx = None
    if isinstance(choice, dict) and choice.get("mode") in ("keep_one", "convert_one"):
        selected_idx = choice.get("track_idx")

    for in_idx, s in enumerate(audio_streams):
        codec = s["codec_name"]
        is_dts = "dts" in codec
        is_truehd = codec == "truehd"
        is_flac = codec == "flac"
        is_opus = codec == "opus"
        is_convert = is_dts or is_truehd or is_flac or is_opus
        lang = get_language(s)
        title = get_title(s)

        if isinstance(choice, dict) and choice.get("mode") == "keep_one":
            if in_idx == selected_idx:
                plan.append({"map": in_idx, "codec": "copy", "default": True,
                             "language": lang, "title": title})
            continue

        if isinstance(choice, dict) and choice.get("mode") == "convert_one":
            if in_idx == selected_idx:
                plan.append({"map": in_idx, "codec": "eac3", "bitrate": "640k",
                             "default": True, "language": lang,
                             "title": smart_title(s, "eac3")})
            continue

        if choice == "4":
            if is_convert:
                continue
            plan.append({"map": in_idx, "codec": "copy", "default": False,
                         "language": lang, "title": title})
            continue

        if choice == "6":
            if is_convert:
                plan.append({"map": in_idx, "codec": "eac3", "bitrate": "640k",
                             "default": first_eac3, "language": lang,
                             "title": smart_title(s, "eac3")})
                if first_eac3:
                    first_eac3 = False
            continue

        if not (is_convert and choice == "2"):
            plan.append({"map": in_idx, "codec": "copy", "default": False,
                         "language": lang, "title": title})

        if is_convert and choice in ("1", "2", "3"):
            should_be_default = choice == "3" and first_eac3
            plan.append({"map": in_idx, "codec": "eac3", "bitrate": "640k",
                         "default": should_be_default, "language": lang,
                         "title": smart_title(s, "eac3")})
            if choice == "3":
                first_eac3 = False

    return plan


def build_audio_command(mkv, out, audio_plan, subtitle_streams):
    cmd = [FFMPEG, "-i", str(mkv), "-map", "0:v", "-c:v", "copy",
           "-map_metadata", "0", "-map_chapters", "0"]
    if subtitle_streams:
        cmd += ["-map", "0:s?", "-c:s", "copy"]
    for out_idx, a in enumerate(audio_plan):
        cmd += ["-map", f"0:a:{a['map']}"]
        cmd += [f"-c:a:{out_idx}", a["codec"]]
        if a["codec"] == "eac3":
            cmd += [f"-b:a:{out_idx}", a["bitrate"]]
            cmd += [f"-ac:a:{out_idx}", "6"]  # Force 5.1 channels for EAC3
        cmd += [f"-disposition:a:{out_idx}", "default" if a.get("default") else "0"]
        if a.get("language"):
            cmd += [f"-metadata:s:a:{out_idx}", f"language={a['language']}"]
        if a.get("title"):
            cmd += [f"-metadata:s:a:{out_idx}", f"title={a['title']}"]
    cmd.append(str(out))
    return cmd


def build_combined_command(mkv, out, audio_plan, subtitle_plan):
    """Build a single FFmpeg command that handles both audio and subtitle streams.

    subtitle_plan=None   → copy all subtitle streams unchanged (-map 0:s?)
    subtitle_plan=[]     → strip all subtitle streams (remove_all)
    subtitle_plan=[...]  → per-stream subtitle mapping / conversion
    """
    cmd = [FFMPEG, "-i", str(mkv),
           "-map", "0:v", "-c:v", "copy",
           "-map_metadata", "0", "-map_chapters", "0"]

    for out_idx, a in enumerate(audio_plan):
        cmd += ["-map", f"0:a:{a['map']}"]
        cmd += [f"-c:a:{out_idx}", a["codec"]]
        if a["codec"] == "eac3":
            cmd += [f"-b:a:{out_idx}", a["bitrate"]]
            cmd += [f"-ac:a:{out_idx}", "6"]
        cmd += [f"-disposition:a:{out_idx}", "default" if a.get("default") else "0"]
        if a.get("language"):
            cmd += [f"-metadata:s:a:{out_idx}", f"language={a['language']}"]
        if a.get("title"):
            cmd += [f"-metadata:s:a:{out_idx}", f"title={a['title']}"]

    if subtitle_plan is None:
        cmd += ["-map", "0:s?", "-c:s", "copy"]
    else:
        for out_idx, s in enumerate(subtitle_plan):
            cmd += ["-map", f"0:s:{s['map']}"]
            cmd += [f"-c:s:{out_idx}", s["codec"]]
            if s.get("language"):
                cmd += [f"-metadata:s:s:{out_idx}", f"language={s['language']}"]
            if s.get("title"):
                cmd += [f"-metadata:s:s:{out_idx}", f"title={s['title']}"]

    cmd.append(str(out))
    return cmd


_ASS_CODECS = {"ass", "ssa"}
_TEXT_CODECS = {"ass", "ssa", "subrip", "srt", "webvtt", "mov_text", "text"}


def plan_subtitle_streams(subtitle_streams, action, selected_idx=None):
    """Plan subtitle stream handling for in-MKV conversion.

    action      : "ass_to_srt" | "text_to_srt" | "keep_one" | "remove_all"
    selected_idx: stream index (into subtitle_streams) for "keep_one"
    Returns a list of dicts with keys: map, codec, language, title.
    """
    plan = []
    for i, s in enumerate(subtitle_streams):
        codec = s["codec_name"]
        lang = get_language(s)
        title = get_title(s)

        if action == "remove_all":
            continue

        if action == "keep_one":
            if i == selected_idx:
                plan.append({"map": i, "codec": "copy", "language": lang, "title": title})
            continue

        if action == "ass_to_srt":
            target_codec = "subrip" if codec in _ASS_CODECS else "copy"
        elif action == "text_to_srt":
            target_codec = "subrip" if codec in _TEXT_CODECS else "copy"
        else:
            target_codec = "copy"

        plan.append({"map": i, "codec": target_codec, "language": lang, "title": title})

    return plan


def build_subtitle_command(mkv, out, subtitle_plan):
    """Build an FFmpeg command to convert/copy subtitle streams within an MKV."""
    cmd = [FFMPEG, "-i", str(mkv),
           "-map", "0:v", "-c:v", "copy",
           "-map", "0:a", "-c:a", "copy",
           "-map_metadata", "0", "-map_chapters", "0"]

    for out_idx, s in enumerate(subtitle_plan):
        cmd += ["-map", f"0:s:{s['map']}"]
        cmd += [f"-c:s:{out_idx}", s["codec"]]
        if s.get("language"):
            cmd += [f"-metadata:s:s:{out_idx}", f"language={s['language']}"]
        if s.get("title"):
            cmd += [f"-metadata:s:s:{out_idx}", f"title={s['title']}"]

    cmd.append(str(out))
    return cmd


def build_subtitle_remove_command(mkv, out):
    """Build an FFmpeg command to strip all subtitle streams from an MKV."""
    return [FFMPEG, "-i", str(mkv),
            "-map", "0:v", "-c:v", "copy",
            "-map", "0:a", "-c:a", "copy",
            "-map_metadata", "0", "-map_chapters", "0",
            str(out)]


def build_subtitle_extract_commands(mkv, subtitle_streams):
    """Build FFmpeg commands to extract each subtitle stream to a separate file.

    Text streams are converted to .srt; PGS/image streams are saved as .sup.
    Returns a list of (cmd, output_path) tuples.
    """
    commands = []
    base = Path(mkv)

    for i, s in enumerate(subtitle_streams):
        codec = s["codec_name"]
        lang = get_language(s)

        if codec in ("hdmv_pgs_subtitle", "dvb_subtitle", "dvd_subtitle"):
            ext = ".sup"
            out_codec = "copy"
        elif codec in _TEXT_CODECS:
            ext = ".srt"
            out_codec = "subrip"
        else:
            ext = f".{codec}"
            out_codec = "copy"

        lang_part = lang if lang != "und" else f"track{i}"
        out_file = base.with_name(f"{base.stem}.{lang_part}.{i}{ext}")

        cmd = [FFMPEG, "-i", str(mkv),
               "-map", f"0:s:{i}",
               "-c:s", out_codec,
               str(out_file)]

        commands.append((cmd, out_file))

    return commands


# # ═══════════════════════════════════════════════════════════
# # Subtitle-burn helpers
# # ═══════════════════════════════════════════════════════════

# _IMAGE_SUB_CODECS = {"hdmv_pgs_subtitle", "dvb_subtitle", "dvd_subtitle"}


# def _parse_hdr_metadata(video_stream):
#     """Extract HDR10 color / mastering-display metadata from a video stream.

#     Returns (x265_params_list, color_flags_list) where:
#       x265_params_list — list of 'key=value' strings, join with ':' for -x265-params
#       color_flags_list — flat list of FFmpeg -color_* flags
#     """
#     x265_parts = []
#     color_flags = []

#     transfer   = video_stream.get("color_transfer", "")
#     primaries  = video_stream.get("color_primaries", "")
#     colorspace = video_stream.get("color_space", "")

#     for val, flag in (
#         (transfer,   "-color_trc"),
#         (primaries,  "-color_primaries"),
#         (colorspace, "-colorspace"),
#     ):
#         if val and val not in ("unknown", "unspecified", "reserved"):
#             color_flags += [flag, val]

#     if transfer == "smpte2084":
#         x265_parts += ["hdr-opt=1", "repeat-headers=1"]
#         _prim = {"bt2020": "bt2020"}
#         _trc  = {"smpte2084": "smpte2084"}
#         _cs   = {"bt2020nc": "bt2020nc", "bt2020c": "bt2020c"}
#         if primaries  in _prim: x265_parts.append(f"colorprim={_prim[primaries]}")
#         if transfer   in _trc:  x265_parts.append(f"transfer={_trc[transfer]}")
#         if colorspace in _cs:   x265_parts.append(f"colormatrix={_cs[colorspace]}")

#         def _to_n(v, denom):
#             s = str(v)
#             if "/" in s:
#                 n, d = s.split("/")
#                 return round(int(n) * denom / int(d))
#             return round(float(s) * denom)

#         for sd in video_stream.get("side_data_list", []):
#             sdt = sd.get("side_data_type", "").lower()
#             if "mastering display" in sdt:
#                 try:
#                     gx = _to_n(sd["green_x"],       50000)
#                     gy = _to_n(sd["green_y"],       50000)
#                     bx = _to_n(sd["blue_x"],        50000)
#                     by = _to_n(sd["blue_y"],        50000)
#                     rx = _to_n(sd["red_x"],         50000)
#                     ry = _to_n(sd["red_y"],         50000)
#                     wx = _to_n(sd["white_point_x"], 50000)
#                     wy = _to_n(sd["white_point_y"], 50000)
#                     lx = _to_n(sd["max_luminance"], 10000)
#                     ln = _to_n(sd["min_luminance"], 10000)
#                     x265_parts.append(
#                         f"master-display=G({gx},{gy})B({bx},{by})R({rx},{ry})"
#                         f"WP({wx},{wy})L({lx},{ln})"
#                     )
#                 except (KeyError, ValueError, ZeroDivisionError):
#                     pass
#             elif "content light level" in sdt:
#                 try:
#                     x265_parts.append(
#                         f"max-cll={sd['max_content']},{sd['max_average']}"
#                     )
#                 except KeyError:
#                     pass

#     return x265_parts, color_flags


# def _escape_subtitle_filter_path(path_str):
#     """Escape a file path for FFmpeg's subtitles/ass filter (Windows-safe)."""
#     p = str(path_str).replace("\\", "/")
#     # Escape drive-letter colon: C:/ → C\:/
#     if len(p) >= 2 and p[1] == ":":
#         p = p[0] + "\\:" + p[2:]
#     for ch in ("'", "[", "]", ",", ";"):
#         p = p.replace(ch, f"\\{ch}")
#     return p


# def build_subtitle_burn_command(mkv, out, sub_stream_idx, sub_codec, video_stream, crf=17):
#     """Build FFmpeg command to burn a subtitle track into the video.

#     Uses libx265 re-encode.  HDR10 color/mastering metadata is preserved.
#     Dolby Vision RPU data is NOT preserved by standard FFmpeg.

#     sub_stream_idx : 0-based index into subtitle streams
#     sub_codec      : codec_name from probe (e.g. "ass", "hdmv_pgs_subtitle")
#     video_stream   : video stream dict from probe_mkv()
#     crf            : x265 CRF (0=lossless, 17=visually lossless, 23=FFmpeg default)
#     """
#     mkv_str = str(mkv)
#     x265_params, color_flags = _parse_hdr_metadata(video_stream)
#     is_image = sub_codec in _IMAGE_SUB_CODECS

#     cmd = [FFMPEG, "-i", mkv_str]
#     if is_image:
#         cmd += ["-filter_complex",
#                 f"[0:v][0:s:{sub_stream_idx}]overlay=shortest=1[v]",
#                 "-map", "[v]"]
#     else:
#         escaped = _escape_subtitle_filter_path(mkv_str)
#         cmd += ["-vf", f"subtitles='{escaped}':si={sub_stream_idx}",
#                 "-map", "0:v"]

#     cmd += ["-c:v", "libx265", "-crf", str(crf), "-preset", "slow"]
#     if x265_params:
#         cmd += ["-x265-params", ":".join(x265_params)]
#     cmd += color_flags
#     cmd += ["-map", "0:a", "-c:a", "copy",
#             "-sn",
#             "-map_metadata", "0", "-map_chapters", "0",
#             str(out)]
#     return cmd


# def build_combined_burn_command(mkv, out, audio_plan, sub_stream_idx, sub_codec,
#                                 video_stream, crf=17):
#     """Single FFmpeg pass: audio re-processing + subtitle burning + libx265 re-encode."""
#     mkv_str = str(mkv)
#     x265_params, color_flags = _parse_hdr_metadata(video_stream)
#     is_image = sub_codec in _IMAGE_SUB_CODECS

#     cmd = [FFMPEG, "-i", mkv_str]
#     if is_image:
#         cmd += ["-filter_complex",
#                 f"[0:v][0:s:{sub_stream_idx}]overlay=shortest=1[v]",
#                 "-map", "[v]"]
#     else:
#         escaped = _escape_subtitle_filter_path(mkv_str)
#         cmd += ["-vf", f"subtitles='{escaped}':si={sub_stream_idx}",
#                 "-map", "0:v"]

#     cmd += ["-c:v", "libx265", "-crf", str(crf), "-preset", "slow"]
#     if x265_params:
#         cmd += ["-x265-params", ":".join(x265_params)]
#     cmd += color_flags

#     for out_idx, a in enumerate(audio_plan):
#         cmd += ["-map", f"0:a:{a['map']}"]
#         cmd += [f"-c:a:{out_idx}", a["codec"]]
#         if a["codec"] == "eac3":
#             cmd += [f"-b:a:{out_idx}", a["bitrate"]]
#             cmd += [f"-ac:a:{out_idx}", "6"]
#         cmd += [f"-disposition:a:{out_idx}", "default" if a.get("default") else "0"]
#         if a.get("language"):
#             cmd += [f"-metadata:s:a:{out_idx}", f"language={a['language']}"]
#         if a.get("title"):
#             cmd += [f"-metadata:s:a:{out_idx}", f"title={a['title']}"]

#     cmd += ["-sn", "-map_metadata", "0", "-map_chapters", "0", str(out)]
#     return cmd

# ═══════════════════════════════════════════════════════════
# Subtitle-burn helpers (NVENC Hardware Accelerated)
# ═══════════════════════════════════════════════════════════

_IMAGE_SUB_CODECS = {"hdmv_pgs_subtitle", "dvb_subtitle", "dvd_subtitle"}


def _parse_nvenc_hdr_metadata(video_stream):
    """Extract HDR10 color metadata and construct a definitive HEVC bitstream filter override.
    
    This forces every frame passing out of the subtitle engine to contain persistent 
    HDR mastering packets, preventing mid-stream dimming when text displays.
    """
    nvenc_flags = []
    color_flags = []

    transfer   = video_stream.get("color_transfer", "")
    primaries  = video_stream.get("color_primaries", "")
    colorspace = video_stream.get("color_space", "")

    for val, flag in (
        (transfer,   "-color_trc"),
        (primaries,  "-color_primaries"),
        (colorspace, "-colorspace"),
    ):
        if val and val not in ("unknown", "unspecified", "reserved"):
            color_flags += [flag, val]

    if transfer == "smpte2084":
        # Force NVENC to generate identical repeat-headers on sequence units
        nvenc_flags += ["-forced-idr", "1", "-aud", "1"]

        def _to_coord(v):
            """Safely handle fraction string format or raw float/int data from ffprobe."""
            s = str(v)
            if "/" in s:
                n, d = s.split("/")
                return float(n) / float(d)
            return float(s)

        # Build structural entries for the bitstream metadata filter
        bsf_opts = []
        if transfer == "smpte2084":
            bsf_opts.append("transfer_characteristics=16")
        if primaries == "bt2020":
            bsf_opts.append("colour_primaries=9")
        if colorspace == "bt2020nc":
            bsf_opts.append("matrix_coefficients=9")

        for sd in video_stream.get("side_data_list", []):
            sdt = sd.get("side_data_type", "").lower()
            
            if "mastering display" in sdt:
                try:
                    # Convert to exact bitstream integers (coordinates multiplied by 50000, nits by 10000)
                    gx = round(_to_coord(sd["green_x"]) * 50000)
                    gy = round(_to_coord(sd["green_y"]) * 50000)
                    bx = round(_to_coord(sd["blue_x"]) * 50000)
                    by = round(_to_coord(sd["blue_y"]) * 50000)
                    rx = round(_to_coord(sd["red_x"]) * 50000)
                    ry = round(_to_coord(sd["red_y"]) * 50000)
                    wx = round(_to_coord(sd["white_point_x"]) * 50000)
                    wy = round(_to_coord(sd["white_point_y"]) * 50000)
                    lx = round(_to_coord(sd["max_luminance"]) * 10000)
                    ln = round(_to_coord(sd["min_luminance"]) * 10000)
                    
                    # Formatting syntax required for HEVC BSF
                    bsf_opts.append(
                        f"master_display='G({gx}|{gy})B({bx}|{by})R({rx}|{ry})WP({wx}|{wy})L({lx}|{ln})'"
                    )
                except (KeyError, ValueError, ZeroDivisionError):
                    pass
                    
            elif "content light level" in sdt:
                try:
                    max_cll = int(sd.get("max_content", 0))
                    max_fall = int(sd.get("max_average", 0))
                    if max_cll or max_fall:
                        bsf_opts.append(f"max_cll='{max_cll}|{max_fall}'")
                except (KeyError, ValueError):
                    pass

        if bsf_opts:
            # Combine options with colons and add the global bitstream filter flag
            nvenc_flags += ["-bsf:v", f"hevc_metadata={':'.join(bsf_opts)}"]

    return nvenc_flags, color_flags


def _escape_subtitle_filter_path(path_str):
    """Escape a file path for FFmpeg's subtitles/ass filter (Windows-safe)."""
    p = str(path_str).replace("\\", "/")
    # Escape drive-letter colon: C:/ → C\:/
    if len(p) >= 2 and p[1] == ":":
        p = p[0] + "\\:" + p[2:]
    for ch in ("'", "[", "]", ",", ";"):
        p = p.replace(ch, f"\\{ch}")
    return p


def build_subtitle_burn_command(mkv, out, sub_stream_idx, sub_codec, video_stream, cq=20):
    """Build FFmpeg command to burn a subtitle track into the video.

    Uses full-pipeline NVDEC decoding, CUDA filtering, and NVENC encoding.
    """
    mkv_str = str(mkv)
    nvenc_flags, color_flags = _parse_nvenc_hdr_metadata(video_stream)
    is_image = sub_codec in _IMAGE_SUB_CODECS

    cmd = [FFMPEG, "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", mkv_str]
    
    if is_image:
        cmd += [
            "-filter_complex", f"[0:v][0:s:{sub_stream_idx}]overlay_cuda=shortest=1[v]",
            "-map", "[v]"
        ]
    else:
        escaped = _escape_subtitle_filter_path(mkv_str)
        cmd += [
            "-vf", (
                f"hwdownload,format=p010,"
                f"scale=in_color_matrix=bt2020:out_color_matrix=bt2020:in_range=tv:out_range=tv,"
                f"subtitles='{escaped}':si={sub_stream_idx},"
                f"scale=in_color_matrix=bt2020:out_color_matrix=bt2020:in_range=tv:out_range=tv,"
                f"hwupload_cuda"
            ),
            "-map", "0:v"
        ]

    cmd += [
        "-c:v", "hevc_nvenc",
        "-rc", "vbr",
        "-cq", str(cq),
        "-preset", "p7",
        "-spatial_aq", "1",
        "-temporal_aq", "1"
    ]
    
    cmd += nvenc_flags
    cmd += color_flags
    cmd += ["-map", "0:a", "-c:a", "copy",
            "-sn",
            "-map_metadata", "0", "-map_chapters", "0",
            str(out)]
    return cmd


def build_combined_burn_command(mkv, out, audio_plan, sub_stream_idx, sub_codec,
                                video_stream, cq=20):
    """Single FFmpeg pass: audio re-processing + subtitle burning + NVDEC/NVENC pipeline."""
    mkv_str = str(mkv)
    nvenc_flags, color_flags = _parse_nvenc_hdr_metadata(video_stream)
    is_image = sub_codec in _IMAGE_SUB_CODECS

    cmd = [FFMPEG, "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", mkv_str]
    
    if is_image:
        cmd += [
            "-filter_complex", f"[0:v][0:s:{sub_stream_idx}]overlay_cuda=shortest=1[v]",
            "-map", "[v]"
        ]
    else:
        escaped = _escape_subtitle_filter_path(mkv_str)
        cmd += [
            "-vf", (
                f"hwdownload,format=p010,"
                f"scale=in_color_matrix=bt2020:out_color_matrix=bt2020:in_range=tv:out_range=tv,"
                f"subtitles='{escaped}':si={sub_stream_idx},"
                f"scale=in_color_matrix=bt2020:out_color_matrix=bt2020:in_range=tv:out_range=tv,"
                f"hwupload_cuda"
            ),
            "-map", "0:v"
        ]

    cmd += [
        "-c:v", "hevc_nvenc",
        "-rc", "vbr",
        "-cq", str(cq),
        "-preset", "p7",
        "-spatial_aq", "1",
        "-temporal_aq", "1"
    ]
    
    cmd += nvenc_flags
    cmd += color_flags

    for out_idx, a in enumerate(audio_plan):
        cmd += ["-map", f"0:a:{a['map']}"]
        cmd += [f"-c:a:{out_idx}", a["codec"]]
        if a["codec"] == "eac3":
            cmd += [f"-b:a:{out_idx}", a["bitrate"]]
            cmd += [f"-ac:a:{out_idx}", "6"]
        cmd += [f"-disposition:a:{out_idx}", "default" if a.get("default") else "0"]
        if a.get("language"):
            cmd += [f"-metadata:s:a:{out_idx}", f"language={a['language']}"]
        if a.get("title"):
            cmd += [f"-metadata:s:a:{out_idx}", f"title={a['title']}"]

    cmd += ["-sn", "-map_metadata", "0", "-map_chapters", "0", str(out)]
    return cmd

# ═══════════════════════════════════════════════════════════
# Crop-tool logic
# ═══════════════════════════════════════════════════════════

def build_crop_command(mkv, out, start, end, selected_streams=None):
    cmd = [FFMPEG, "-ss", start, "-to", end, "-i", str(mkv)]
    if selected_streams:
        for s in selected_streams:
            cmd += ["-map", f"0:{s}"]
    else:
        cmd += ["-map", "0"]
    cmd += ["-c", "copy", str(out)]
    return cmd


# ═══════════════════════════════════════════════════════════
# GUI — Custom Widgets & Helpers
# ═══════════════════════════════════════════════════════════

class ToolTip:
    """Hover tooltip for any widget."""
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip_window = None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    def _show(self, event=None):
        if self.tip_window:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(tw, text=self.text, justify="left",
                         background=BG_PANEL, foreground=FG_TEXT,
                         relief="solid", borderwidth=1,
                         font=("Segoe UI", 9), padx=8, pady=4)
        label.pack()

    def _hide(self, event=None):
        if self.tip_window:
            self.tip_window.destroy()
            self.tip_window = None


class ScrollableFrame(tk.Frame):
    """
    A vertically scrollable frame for tab content (#1).
    Pack or grid children inside self.interior.
    """
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG_DARK, **kw)
        self.canvas = tk.Canvas(self, bg=BG_DARK, highlightthickness=0, borderwidth=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.interior = tk.Frame(self.canvas, bg=BG_DARK)

        self.interior.bind("<Configure>",
                           lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.interior, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        # Resize interior width to match canvas
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # Mouse-wheel scrolling
        self.interior.bind("<Enter>", self._bind_mousewheel)
        self.interior.bind("<Leave>", self._unbind_mousewheel)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win, width=event.width)

    def _bind_mousewheel(self, _event):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


def _make_hoverable_row(frame, bg_normal):
    """Bind enter/leave on *frame* to toggle hover highlight (#11)."""
    def _enter(_e):
        frame.config(bg=ROW_BG_HOVER)
        for child in frame.winfo_children():
            try:
                child.config(bg=ROW_BG_HOVER)
            except tk.TclError:
                pass
    def _leave(_e):
        frame.config(bg=bg_normal)
        for child in frame.winfo_children():
            try:
                child.config(bg=bg_normal)
            except tk.TclError:
                pass
    frame.bind("<Enter>", _enter)
    frame.bind("<Leave>", _leave)


def _seconds_to_hms(seconds):
    """Convert float seconds to HH:MM:SS string."""
    s = max(0, int(seconds))
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:02d}"


class TimelineWidget(tk.Frame):
    """
    A horizontal timeline bar with two draggable handles for start/end selection.
    Displays tick marks with time labels.  Bidirectionally syncs with external
    StringVars for start and end time.
    """

    # Layout constants
    _PAD_X = 24          # horizontal padding for handle room
    _BAR_H = 28          # track bar height
    _HANDLE_W = 10       # handle half-width
    _HANDLE_H = 36       # handle height
    _TICK_H = 8          # minor tick height
    _CANVAS_H = 90       # total canvas height

    # Colors
    _BG = BG_DARK
    _BAR_BG = BG_INPUT
    _SELECTED = ACCENT
    _SELECTED_DIM = "#b8d9ce"
    _HANDLE_START = FG_GREEN
    _HANDLE_END = FG_RED
    _TICK_COLOR = FG_DIM
    _LABEL_COLOR = FG_DIM

    def __init__(self, parent, start_var: tk.StringVar, end_var: tk.StringVar, **kw):
        super().__init__(parent, bg=BG_DARK, **kw)
        self._start_var = start_var
        self._end_var = end_var
        self._total_seconds = 0.0
        self._start_sec = 0.0
        self._end_sec = 0.0
        self._dragging = None  # "start" | "end" | None
        self._suppress_var_update = False  # prevent feedback loops

        self.canvas = tk.Canvas(self, bg=self._BG, highlightthickness=0,
                                height=self._CANVAS_H, borderwidth=0)
        self.canvas.pack(fill="x", expand=True, padx=4, pady=4)

        # Draw once after layout is ready
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

        # Listen for external var changes
        self._start_var.trace_add("write", self._on_start_var_changed)
        self._end_var.trace_add("write", self._on_end_var_changed)

    # ---- Public API ----

    def set_duration(self, total_seconds):
        """Set the total duration of the timeline."""
        self._total_seconds = max(0.0, float(total_seconds))
        self._start_sec = 0.0
        self._end_sec = self._total_seconds
        self._push_vars()
        self._redraw()

    def clear(self):
        """Reset to empty state."""
        self._total_seconds = 0.0
        self._start_sec = 0.0
        self._end_sec = 0.0
        self.canvas.delete("all")
        self._draw_empty()

    # ---- Coordinate helpers ----

    def _bar_left(self):
        return self._PAD_X

    def _bar_right(self):
        return max(self.canvas.winfo_width() - self._PAD_X, self._PAD_X + 50)

    def _bar_width(self):
        return self._bar_right() - self._bar_left()

    def _sec_to_x(self, sec):
        if self._total_seconds <= 0:
            return self._bar_left()
        frac = sec / self._total_seconds
        return self._bar_left() + frac * self._bar_width()

    def _x_to_sec(self, x):
        if self._bar_width() <= 0 or self._total_seconds <= 0:
            return 0.0
        frac = (x - self._bar_left()) / self._bar_width()
        frac = max(0.0, min(1.0, frac))
        return frac * self._total_seconds

    # ---- Drawing ----

    def _draw_empty(self):
        """Draw a placeholder when no file is loaded."""
        self.canvas.delete("all")
        cw = self.canvas.winfo_width() or 400
        ch = self._CANVAS_H
        self.canvas.create_text(cw // 2, ch // 2, text="Load a file to see the timeline",
                                fill=self._LABEL_COLOR, font=("Segoe UI", 9))

    def _redraw(self):
        """Redraw the full timeline."""
        self.canvas.delete("all")
        if self._total_seconds <= 0:
            self._draw_empty()
            return

        cw = self.canvas.winfo_width() or 400
        bl = self._bar_left()
        br = self._bar_right()
        bar_top = 30
        bar_bot = bar_top + self._BAR_H

        # Background bar
        self.canvas.create_rectangle(bl, bar_top, br, bar_bot,
                                     fill=self._BAR_BG, outline="", width=0)

        # Selected region fill
        sx = self._sec_to_x(self._start_sec)
        ex = self._sec_to_x(self._end_sec)
        self.canvas.create_rectangle(sx, bar_top, ex, bar_bot,
                                     fill=self._SELECTED, outline="", width=0)

        # Tick marks and time labels
        self._draw_ticks(bl, br, bar_bot)

        # Total duration label (top-right)
        self.canvas.create_text(br, 12, text=_seconds_to_hms(self._total_seconds),
                                fill=self._LABEL_COLOR, font=("Consolas", 8), anchor="e")
        # "Duration" label (top-left)
        self.canvas.create_text(bl, 12, text="Timeline",
                                fill=self._LABEL_COLOR, font=("Segoe UI", 8, "bold"), anchor="w")

        # Handles
        self._draw_handle(sx, bar_top, bar_bot, "start")
        self._draw_handle(ex, bar_top, bar_bot, "end")

        # Time labels under handles
        self.canvas.create_text(sx, bar_bot + 22, text=_seconds_to_hms(self._start_sec),
                                fill=self._HANDLE_START, font=("Consolas", 9, "bold"),
                                anchor="center", tags="label_start")
        self.canvas.create_text(ex, bar_bot + 22, text=_seconds_to_hms(self._end_sec),
                                fill=self._HANDLE_END, font=("Consolas", 9, "bold"),
                                anchor="center", tags="label_end")

    def _draw_ticks(self, bl, br, bar_bot):
        """Draw evenly spaced tick marks below the bar."""
        total = self._total_seconds
        if total <= 0:
            return
        # Choose a nice tick interval
        for interval in (5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600):
            num_ticks = total / interval
            if num_ticks <= 20:
                break
        else:
            interval = 3600

        t = interval
        while t < total:
            x = self._sec_to_x(t)
            # Minor tick
            self.canvas.create_line(x, bar_bot, x, bar_bot + self._TICK_H,
                                    fill=self._TICK_COLOR, width=1)
            # Label every other tick or if there's room
            label = _seconds_to_hms(t)
            self.canvas.create_text(x, bar_bot + self._TICK_H + 10, text=label,
                                    fill=self._TICK_COLOR, font=("Consolas", 7),
                                    anchor="center")
            t += interval

    def _draw_handle(self, x, bar_top, bar_bot, which):
        """Draw a single handle (triangle-topped vertical bar)."""
        color = self._HANDLE_START if which == "start" else self._HANDLE_END
        hw = self._HANDLE_W
        # Vertical line
        self.canvas.create_line(x, bar_top - 4, x, bar_bot + 4,
                                fill=color, width=3, tags=f"handle_{which}")
        # Triangle grip at top
        pts = [x - hw, bar_top - 10, x + hw, bar_top - 10, x, bar_top - 2]
        self.canvas.create_polygon(pts, fill=color, outline="", tags=f"handle_{which}")

    # ---- Interaction ----

    def _on_resize(self, _event):
        self._redraw()

    def _hit_test(self, x):
        """Return 'start', 'end', or None depending on what's near *x*."""
        sx = self._sec_to_x(self._start_sec)
        ex = self._sec_to_x(self._end_sec)
        threshold = 14
        d_start = abs(x - sx)
        d_end = abs(x - ex)
        if d_start <= threshold and d_start <= d_end:
            return "start"
        if d_end <= threshold:
            return "end"
        # Click in the bar area but not on a handle → move the nearest
        if d_start < d_end:
            return "start"
        return "end"

    def _on_press(self, event):
        if self._total_seconds <= 0:
            return
        self._dragging = self._hit_test(event.x)
        self._apply_drag(event.x)

    def _on_drag(self, event):
        if self._dragging and self._total_seconds > 0:
            self._apply_drag(event.x)

    def _on_release(self, _event):
        self._dragging = None

    def _apply_drag(self, x):
        sec = self._x_to_sec(x)
        sec = max(0.0, min(self._total_seconds, sec))
        
        if self._dragging == "start":
            self._start_sec = min(sec, self._end_sec - 1)
            self._start_sec = max(0.0, self._start_sec)
        elif self._dragging == "end":
            self._end_sec = max(sec, self._start_sec + 1)
            self._end_sec = min(self._total_seconds, self._end_sec)

        self._push_vars()
        self._redraw()

    # ---- Var sync ----

    def _push_vars(self):
        """Push current handle positions to the external StringVars."""
        self._suppress_var_update = True
        self._start_var.set(_seconds_to_hms(self._start_sec))
        self._end_var.set(_seconds_to_hms(self._end_sec))
        self._suppress_var_update = False

    def _on_start_var_changed(self, *_args):
        if self._suppress_var_update or self._total_seconds <= 0:
            return
        sec = parse_time_to_seconds(self._start_var.get())
        if sec is not None:
            self._start_sec = max(0.0, min(sec, self._total_seconds))
            self._redraw()

    def _on_end_var_changed(self, *_args):
        if self._suppress_var_update or self._total_seconds <= 0:
            return
        sec = parse_time_to_seconds(self._end_var.get())
        if sec is not None:
            self._end_sec = max(0.0, min(sec, self._total_seconds))
            self._redraw()


class LogPanel(tk.Frame):
    """Scrollable log / console output panel."""
    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG_DARK, **kw)
        self.text = tk.Text(self, wrap="word", height=8, bg=BG_PANEL,
                    fg=FG_TEXT, insertbackground=FG_TEXT,
                            font=("Consolas", 9), relief="flat",
                            borderwidth=0, state="disabled", padx=8, pady=6)
        sb = ttk.Scrollbar(self, command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)

    def append(self, msg):
        self.text.configure(state="normal")
        self.text.insert("end", msg)
        self.text.see("end")
        self.text.configure(state="disabled")

    def clear(self):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")


class FileInfoPanel(tk.Frame):
    """
    Card-style file metadata display (#13).
    Uses per-line colored labels with icons and font hierarchy (#6, #7).
    """
    _CARD_BG = BG_PANEL
    _CARD_BORDER = "#bfcccc"

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG_DARK, **kw)
        # Outer border frame to fake rounded-corner card
        self._border = tk.Frame(self, bg=self._CARD_BORDER, padx=1, pady=1)
        self._border.pack(fill="x", padx=2, pady=2)
        self._inner = tk.Frame(self._border, bg=self._CARD_BG)
        self._inner.pack(fill="x", padx=0, pady=0)
        # Placeholder
        self._placeholder = tk.Label(
            self._inner, text="No file loaded", bg=self._CARD_BG,
            fg=FG_DIM, font=("Segoe UI", 9), anchor="w", padx=12, pady=10)
        self._placeholder.pack(fill="x")
        self._lines: list[tk.Widget] = [self._placeholder]

    def _clear_lines(self):
        for w in self._lines:
            w.destroy()
        self._lines.clear()

    def _add_line(self, icon, text, fg_color, bold_part=None, light_part=None, flag=None):
        """Add one info row.  If bold_part+light_part given, uses font hierarchy (#6)."""
        row = tk.Frame(self._inner, bg=self._CARD_BG)
        row.pack(fill="x", padx=12, pady=(2, 2))
        if flag:
            tk.Label(row, text=flag, bg="#fff0d2", fg=FG_YELLOW,
                     font=("Segoe UI", 9, "bold"), padx=6, pady=1).pack(side="right")
        # Icon
        tk.Label(row, text=icon, bg=self._CARD_BG, fg=fg_color,
                 font=("Segoe UI", 10)).pack(side="left", padx=(0, 6))
        if bold_part is not None and light_part is not None:
            tk.Label(row, text=bold_part, bg=self._CARD_BG, fg=fg_color,
                     font=("Segoe UI", 9, "bold")).pack(side="left")
            tk.Label(row, text=light_part, bg=self._CARD_BG, fg=FG_DIM,
                     font=("Segoe UI", 9)).pack(side="left", padx=(4, 0))
        else:
            tk.Label(row, text=text, bg=self._CARD_BG, fg=fg_color,
                     font=("Segoe UI", 9)).pack(side="left")
        self._lines.append(row)

    def update_info(self, info, filepath):
        self._clear_lines()
        fmt = info.get("format", {})
        streams = info.get("streams", [])
        vids = [s for s in streams if s["codec_type"] == "video"]
        auds = [s for s in streams if s["codec_type"] == "audio"]
        subs = [s for s in streams if s["codec_type"] == "subtitle"]

        fname = Path(filepath).name
        size = human_size(fmt.get("size", 0))
        duration = format_duration(fmt.get("duration"))
        self._add_line("📁", None, FG_TEXT,
                       bold_part=fname, light_part=f"  {size}  •  {duration}")

        if vids:
            v = vids[0]
            vcodec = codec_display(v.get("codec_name", "?"))
            res = f"{v.get('width', '?')}×{v.get('height', '?')}"
            hdr = "  HDR" if v.get("color_transfer") in ("smpte2084", "arib-std-b67") else ""
            self._add_line("🎬", None, COLOR_VIDEO,
                           bold_part=f"{vcodec}  {res}{hdr}", light_part="")

        for i, a in enumerate(auds):
            acodec = codec_display(a.get("codec_name", "?"))
            ch = channel_layout(a)
            lang = get_language(a)
            title = get_title(a)
            dflt = " ★" if a.get("disposition", {}).get("default") else ""
            bold = f"[{i}] {acodec} {ch}{dflt}"
            light = f"  {lang}"
            if title:
                light += f"  «{title}»"
            self._add_line("🎧", None, COLOR_AUDIO,
                           bold_part=bold, light_part=light,
                           flag="EAC3 candidate" if "dts" in a.get("codec_name", "") or
                           a.get("codec_name") in ("truehd", "flac", "opus") else None)

        for i, s in enumerate(subs):
            lang = get_language(s)
            scodec = codec_display(s.get("codec_name", "?"))
            title = get_title(s)
            self._add_line("💬", None, COLOR_SUBTITLE,
                           bold_part=f"[{i}] {scodec}",
                           light_part=f"{lang}" + (f"  «{title}»" if title else ""),
                           flag="Convert to SRT" if s.get("codec_name") in _ASS_CODECS else None)

    def clear(self):
        self._clear_lines()
        self._placeholder = tk.Label(
            self._inner, text="No file loaded", bg=self._CARD_BG,
            fg=FG_DIM, font=("Segoe UI", 9), anchor="w", padx=12, pady=10)
        self._placeholder.pack(fill="x")
        self._lines.append(self._placeholder)


# ═══════════════════════════════════════════════════════════
# GUI — Main Application
# ═══════════════════════════════════════════════════════════

class MKVToolkitApp:
    def _select_file(self):
        paths = filedialog.askopenfilenames(
            filetypes=[("MKV files", "*.mkv"), ("All video", "*.mkv;*.mp4;*.avi;*.ts")],
            title="Select one or more video files")
        if paths:
            self._set_files(paths)

    def _set_files(self, paths):
        files = list(paths)
        self.jobs = []
        self.audio_files = files
        self.subtitle_files = files
        self.combined_files = files
        for item in self.job_list.get_children():
            self.job_list.delete(item)
        for index, path in enumerate(files):
            self.job_list.insert("", "end", iid=str(index), text=Path(path).name,
                                 values=("", "", "Selected"), tags=("Selected",))
        first = Path(files[0])
        summary = first.name if len(files) == 1 else f"{first.name}  +{len(files) - 1} more"
        self._load_file(first)
        self.file_label.config(text=summary, fg=FG_TEXT)
        self.file_count.config(text=f"{len(files)} file{'s' if len(files) != 1 else ''}")
        self.file_tooltip.text = "\n".join(str(path) for path in files)
        self.file_info_scroll.configure(height=116 if len(files) == 1 else 84)
        if len(files) == 1:
            self.queue_frame.pack_forget()
            self.job_detail_label.pack_forget()
        else:
            self.job_list.configure(height=1)
            self.queue_frame.pack(fill="x", padx=16, pady=(6, 2), before=self.notebook)
            self.job_detail_label.pack_forget()

    def _toggle_file_details(self):
        if self.file_info_scroll.winfo_manager():
            self.file_info_scroll.pack_forget()
            self.btn_details.configure(text="Details ▾")
        else:
            anchor = self.queue_frame if self.queue_frame.winfo_manager() else self.notebook
            self.file_info_scroll.pack(fill="x", padx=16, pady=(2, 6), before=anchor)
            self.btn_details.configure(text="Details ▴")

    def __init__(self):
        # Use TkinterDnD root if available, else standard Tk
        if _HAS_DND:
            self.root = tkinterdnd2.TkinterDnD.Tk()
        else:
            self.root = tk.Tk()
        self.root.title("MKV Toolkit")
        self.root.geometry("820x780")
        self.root.minsize(700, 650)
        self.root.configure(bg=BG_DARK)
        self._configure_styles()

        # Shared state
        self.current_file = None  # Path
        self.current_info = None  # probe result
        self.processing = False
        self._proc_holder = [None]  # mutable holder for subprocess.Popen
        self._cmd_holder = [""]     # mutable holder for last command string
        self._cancelled = False
        self.audio_files = []
        self.subtitle_files = []
        self.combined_files = []
        self.jobs = []
        self.active_job_index = 0

        self._build_ui()
        self._setup_drag_and_drop()

    # -------- Styles --------
    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", background=BG_DARK, foreground=FG_TEXT,
                         font=("Segoe UI", 10))
        style.configure("TNotebook", background=BG_DARK, borderwidth=0,
                         tabmargins=[0, 0, 0, 0])
        style.configure("TNotebook.Tab", background=BG_DARK, foreground=FG_DIM,
                         padding=[15, 8], font=("Segoe UI", 10, "bold"),
                         focuscolor=BG_DARK)
        style.map("TNotebook.Tab",
                   background=[("selected", BG_PANEL), ("active", BG_INPUT)],
                   foreground=[("selected", FG_ACCENT), ("active", FG_TEXT)],
                   focuscolor=[("selected", BG_PANEL)])
        style.configure("TFrame", background=BG_DARK)
        style.configure("TLabel", background=BG_DARK, foreground=FG_TEXT)
        style.configure("TLabelframe", background=BG_DARK, foreground=FG_ACCENT)
        style.configure("TLabelframe.Label", background=BG_DARK, foreground=FG_ACCENT,
                         font=("Segoe UI", 10, "bold"))
        style.configure("TRadiobutton", background=BG_DARK, foreground=FG_TEXT,
                         font=("Segoe UI", 10))
        style.map("TRadiobutton", background=[("active", BG_PANEL)])
        style.configure("TCheckbutton", background=BG_DARK, foreground=FG_TEXT,
                         font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", BG_PANEL)])
        style.configure("TEntry", fieldbackground=BG_INPUT, foreground=FG_TEXT,
                         insertcolor=FG_TEXT)
        style.configure("TButton", background=BG_INPUT, foreground=FG_TEXT,
                 font=("Segoe UI", 9), padding=[11, 6],
                 borderwidth=0, relief="flat")
        style.map("TButton", background=[("active", ROW_BG_HOVER), ("disabled", BG_PANEL)],
              foreground=[("disabled", FG_DIM)])
        style.configure("Treeview", background=BG_PANEL, fieldbackground=BG_PANEL,
                 foreground=FG_TEXT, rowheight=28, borderwidth=0,
                 font=("Segoe UI", 9))
        style.configure("Treeview.Heading", background=BG_INPUT, foreground=FG_DIM,
                font=("Segoe UI", 9, "bold"), padding=[8, 6], relief="flat")
        style.map("Treeview", background=[("selected", ACCENT)],
              foreground=[("selected", "#ffffff")])
        style.configure("Accent.TButton", background=BTN_GREEN,
                         foreground="#ffffff", font=("Segoe UI", 11, "bold"),
                         padding=[16, 8])
        style.map("Accent.TButton",
               background=[("active", BTN_GREEN_HOVER), ("disabled", BG_INPUT)],
               foreground=[("disabled", FG_DIM)])
        style.configure("Cancel.TButton", background=BG_INPUT,
                         foreground=FG_RED, font=("Segoe UI", 10, "bold"),
                         padding=[12, 8])
        style.map("Cancel.TButton",
                   background=[("active", "#f2dce0"), ("disabled", BG_INPUT)],
                   foreground=[("disabled", FG_DIM)])
        style.configure("Secondary.TButton", background=BG_INPUT,
                         foreground=FG_ACCENT, font=("Segoe UI", 10, "bold"),
                         padding=[10, 5])
        style.map("Secondary.TButton",
                   background=[("active", ROW_BG_HOVER), ("disabled", BG_PANEL)])
        # Progress bar styles (#10 — blue in-progress, green complete, red error)
        for pname, pcolor in [("Blue", PROGRESS_BLUE), ("Green", PROGRESS_GREEN), ("Red", PROGRESS_RED)]:
            style.configure(f"{pname}.Horizontal.TProgressbar",
                             troughcolor=BG_INPUT, background=pcolor,
                             darkcolor=pcolor, lightcolor=pcolor,
                             bordercolor=BG_DARK, thickness=18)

    # -------- Build UI --------
    def _build_ui(self):
        root = self.root

        # — Header —
        header = tk.Frame(root, bg=BG_PANEL)
        header.pack(fill="x", pady=(0, 8))
        tk.Frame(header, bg=FG_ACCENT, width=3).pack(side="left", fill="y", padx=(16, 12), pady=12)
        tk.Label(header, text="MKV Toolkit", bg=BG_PANEL, fg=FG_TEXT,
             font=("Bahnschrift SemiBold", 17)).pack(side="left", pady=12)

        # — File selection —
        file_frame = tk.Frame(root, bg=BG_DARK)
        file_frame.pack(fill="x", padx=16, pady=(2, 4))

        self.btn_open = ttk.Button(file_frame, text="📂  Browse Files",
                                   command=self._select_file, style="Secondary.TButton")
        self.btn_open.pack(side="left")
        ToolTip(self.btn_open, "Select one or more video files")

        settings_button = ttk.Button(file_frame, text="⚙", width=3, command=self._build_settings_tab)
        settings_button.pack(side="right")
        ToolTip(settings_button, "Settings")
        self.btn_details = ttk.Button(file_frame, text="Details ▾",
                          command=self._toggle_file_details)
        self.btn_details.pack(side="right", padx=(8, 0))
        self.file_count = ttk.Label(file_frame, text="", foreground=FG_DIM)
        self.file_count.pack(side="right", padx=(8, 0))
        self.file_label = tk.Label(file_frame, text="No file selected", bg=BG_DARK,
                       fg=FG_DIM, font=("Consolas", 9),
                       anchor="w", width=1)
        self.file_label.pack(side="left", padx=(12, 0), fill="x", expand=True)
        self.file_tooltip = ToolTip(self.file_label, "No file selected")

        # — Expandable file details —
        self.file_info_scroll = ScrollableFrame(root, height=116)
        self.file_info_scroll.pack_propagate(False)
        self.file_info = FileInfoPanel(self.file_info_scroll.interior)
        self.file_info.pack(fill="x")
        self.file_info_scroll.pack(fill="x", padx=16, pady=(2, 6))
        self.btn_details.configure(text="Details ▴")

        queue_frame = ttk.Frame(root)
        queue_frame.pack(fill="x", padx=16, pady=(6, 2))
        self.queue_frame = queue_frame
        ttk.Label(queue_frame, text="FILES", foreground=FG_DIM,
              font=("Bahnschrift SemiBold", 10)).pack(anchor="w", pady=(0, 5))
        self.job_list = ttk.Treeview(queue_frame, columns=("streams", "output", "state"),
                         show="tree headings", height=3, selectmode="browse")
        self.job_list.heading("#0", text="Source")
        self.job_list.heading("streams", text="Tracks")
        self.job_list.heading("output", text="Output")
        self.job_list.heading("state", text="Status")
        self.job_list.column("#0", width=235, minwidth=100)
        self.job_list.column("streams", width=125, minwidth=90, stretch=False)
        self.job_list.column("output", width=235, minwidth=100)
        self.job_list.column("state", width=110, minwidth=85, stretch=False)
        self.job_list.pack(side="left", fill="x", expand=True)
        for state, color in (("Selected", FG_DIM), ("Ready", FG_TEXT),
                             ("Running", FG_ACCENT), ("Previewed", FG_GREEN),
                             ("Completed", FG_GREEN), ("Skipped", FG_YELLOW),
                             ("Failed", FG_RED), ("Cancelled", FG_RED)):
            self.job_list.tag_configure(state, foreground=color)
        queue_scroll = ttk.Scrollbar(queue_frame, orient="vertical", command=self.job_list.yview)
        queue_scroll.pack(side="right", fill="y")
        self.job_list.configure(yscrollcommand=queue_scroll.set)
        self.job_detail = tk.StringVar(value="")
        self.job_detail_label = ttk.Label(root, textvariable=self.job_detail, foreground=FG_DIM,
                          wraplength=650)
        self.job_list.bind("<<TreeviewSelect>>", self._show_job_detail)

        # — Notebook (tabs) —
        self.notebook = ttk.Notebook(root, takefocus=False)

        self._build_audio_tab()
        self._build_crop_tab()
        self._build_subtitle_tab()
        self._build_combined_tab()
        self.notebook.bind("<<NotebookTabChanged>>", self._update_process_label)

        result_frame = ttk.Frame(root)
        ttk.Label(result_frame, text="RESULT", foreground=FG_DIM,
              font=("Bahnschrift SemiBold", 10)).pack(anchor="w", pady=(0, 5))
        self.result_text = tk.Text(result_frame, height=5, wrap="word", state="disabled",
                       bg=BG_PANEL, fg=FG_TEXT, font=("Segoe UI", 9),
                       relief="flat", padx=10, pady=6, highlightthickness=1,
                       highlightbackground="#bfcccc", highlightcolor=FG_ACCENT,
                       selectbackground="#b8d9ce", selectforeground=FG_TEXT)
        for tag, color in (("detail", FG_ACCENT), ("warning", FG_YELLOW),
                           ("remove", FG_RED), ("muted", FG_DIM)):
            self.result_text.tag_configure(tag, foreground=color,
                                           font=("Segoe UI", 9, "bold"))
        self.result_text.pack(side="left", fill="x", expand=True)
        result_scroll = ttk.Scrollbar(result_frame, orient="vertical", command=self.result_text.yview)
        result_scroll.pack(side="right", fill="y")
        self.result_text.configure(yscrollcommand=result_scroll.set)

        # — Task bar —
        bottom = tk.Frame(root, bg=BG_DARK)

        self.dry_run_var = tk.BooleanVar()
        ttk.Checkbutton(bottom, text="Dry Run (preview command only)",
                variable=self.dry_run_var).pack(anchor="w", pady=(0, 4))

        actions = tk.Frame(bottom, bg=BG_DARK)
        actions.pack(fill="x")

        self.btn_cancel = ttk.Button(actions, text="⏹  Cancel",
                                     command=self._cancel, style="Cancel.TButton")
        self.btn_cancel.pack(side="right", padx=(8, 0))
        self.btn_cancel.state(["disabled"])
        ToolTip(self.btn_cancel, "Stop the running FFmpeg process")

        self.btn_process = ttk.Button(actions, text="▶  Convert audio",
                                      command=self._process, style="Accent.TButton")
        self.btn_process.pack(side="right")
        ToolTip(self.btn_process, "Run the selected operation on the loaded file")

        # — Copy Command button —
        self.btn_copy_cmd = ttk.Button(actions, text="📋  Copy Command",
                                       command=self._copy_command)
        self.btn_copy_cmd.pack(side="right", padx=(4, 0))
        self.btn_copy_cmd.state(["disabled"])  # enabled when a command is logged
        ToolTip(self.btn_copy_cmd, "Copy the last FFmpeg command to clipboard")

        self.btn_log = ttk.Button(actions, text="Show console ▾", command=self._toggle_log)
        self.btn_log.pack(side="right", padx=(4, 0))

        # — Progress bar —
        self.progress_frame = tk.Frame(root, bg=BG_DARK)

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_bar = ttk.Progressbar(
            self.progress_frame, variable=self.progress_var,
            maximum=100, mode="determinate",
            style="Blue.Horizontal.TProgressbar")
        self.progress_bar.pack(side="left", fill="x", expand=True)

        self.progress_label = tk.Label(self.progress_frame, text="0 %", bg=BG_DARK,
                                       fg=FG_DIM, font=("Segoe UI", 9, "bold"),
                                       width=13, anchor="e")
        self.progress_label.pack(side="right", padx=(6, 0))

        # — Log panel —
        self.log_label = tk.Label(root, text="Console Output", bg=BG_DARK, fg=FG_DIM,
                      font=("Segoe UI", 9, "bold"), anchor="w")
        self.log = LogPanel(root)

        # — Status bar —
        self.status_var = tk.StringVar(value="Ready")
        dnd_hint = "   (drag & drop MKV files onto this window)" if _HAS_DND else ""
        self.status_bar = tk.Label(root, text=f"Ready{dnd_hint}", bg=BG_PANEL,
                       fg=FG_DIM, font=("Segoe UI", 9), anchor="w", padx=10)
        self.status_bar.pack(fill="x", side="bottom")
        # Re-bind status_var so it updates this label
        self.status_var.trace_add("write", lambda *_: self.status_bar.config(text=self.status_var.get()))
        bottom.pack(fill="x", side="bottom", padx=16, pady=(0, 4))
        result_frame.pack(fill="x", side="bottom", padx=16, pady=(2, 6))
        self.notebook.pack(fill="both", expand=True, padx=16, pady=(4, 4))

        for variable in (self.audio_action, self.audio_track_var,
                         self.subtitle_action, self.subtitle_track_var,
                         self.subtitle_burn_track_var, self.combined_audio_action,
                         self.combined_audio_track_var, self.combined_subtitle_action,
                         self.combined_subtitle_track_var, self.combined_subtitle_burn_track_var,
                         self.crop_start, self.crop_end, self.dry_run_var):
            variable.trace_add("write", self._update_result)
        self._update_result()

    def _update_process_label(self, _event=None):
        if not self.processing:
            labels = ("Convert audio", "Crop file", "Convert subtitles", "Process combined")
            active_tab = self.notebook.index(self.notebook.select())
            self.btn_process.configure(text=f"▶  {labels[active_tab]}")
            if self.audio_files and _event is not None and active_tab != getattr(self, "active_tab", active_tab):
                self.jobs = []
                for index in range(len(self.audio_files)):
                    state = "Not in crop" if active_tab == 1 and index else "Selected"
                    self.job_list.item(str(index), values=("", "", state), tags=("Selected",))
                self._show_job_detail()
            self._update_result()

    def _update_result(self, *_args):
        if self.processing:
            return
        text = self._result_summary()
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", text)
        for line_number, line in enumerate(text.splitlines(), start=1):
            label, separator, _ = line.partition(":")
            if separator:
                tag = ("warning" if label == "Warning" else
                       "remove" if label == "Remove" else
                       "muted" if label == "Dry run" else "detail")
                self.result_text.tag_add(tag, f"{line_number}.0",
                                         f"{line_number}.{len(label) + 1}")
        self.result_text.configure(state="disabled")

    def _result_summary(self):
        if not self.current_info or not self.current_file:
            return "Open a video file to see the planned result."
        tab = self.notebook.index(self.notebook.select())
        streams = self.current_info["streams"]
        audio = [stream for stream in streams if stream["codec_type"] == "audio"]
        subtitles = [stream for stream in streams if stream["codec_type"] == "subtitle"]
        lines = []
        if tab == 1:
            selected = {index for index, enabled in self.crop_stream_vars if enabled.get()}
            lines.append("Video: copy without re-encoding" if any(
                stream["codec_type"] == "video" and stream["index"] in selected for stream in streams)
                else "Video: not included")
            kept = [f"{stream['codec_type'][0].upper()}{stream['index']} "
                    f"{codec_display(stream.get('codec_name', '?'))}" for stream in streams
                    if stream["index"] in selected]
            removed = [f"{stream['codec_type'][0].upper()}{stream['index']} "
                       f"{codec_display(stream.get('codec_name', '?'))}" for stream in streams
                       if stream["index"] not in selected]
            lines.append("Keep: " + (", ".join(kept) if kept else "select at least one track"))
            if removed:
                lines.append("Remove: " + ", ".join(removed))
            start = parse_time_to_seconds(self.crop_start.get())
            end = parse_time_to_seconds(self.crop_end.get())
            duration = self._get_total_seconds()
            valid_range = start is not None and end is not None and end > start
            if valid_range and duration is not None and end > duration:
                valid_range = False
                lines.append("Range: end exceeds source duration")
            else:
                lines.append(f"Range: {self.crop_start.get()} to {self.crop_end.get()}" if
                             valid_range else "Range: set a valid start and end time")
        else:
            sub_action = (self.subtitle_action.get() if tab == 2 else
                          self.combined_subtitle_action.get() if tab == 3 else "copy")
            lines.append("Video: re-encode HEVC (NVENC)" if sub_action == "burn" else
                         "Video: not included (subtitle extraction)" if sub_action == "extract" else
                         "Video: copy without re-encoding")
            if tab in (0, 3):
                choice = self.audio_action.get() if tab == 0 else self.combined_audio_action.get()
                selected = self.audio_track_var.get() if tab == 0 else self.combined_audio_track_var.get()
                if choice in ("5", "7") and not 0 <= selected < len(audio):
                    lines.append("Audio: select a track to " + ("convert" if choice == "7" else "keep"))
                elif tab == 0 and choice in ("1", "2", "3", "4", "6") and not any(
                        "dts" in stream.get("codec_name", "") or
                        stream.get("codec_name") in ("truehd", "flac", "opus") for stream in audio):
                    lines.append("Audio: no eligible tracks; this file will be skipped")
                else:
                    plan_choice = ({"mode": "convert_one" if choice == "7" else "keep_one",
                                    "track_idx": selected} if choice in ("5", "7") else choice)
                    lines.extend(self._audio_result(audio, plan_choice))
            elif sub_action != "extract":
                lines.append(f"Audio: keep {len(audio)} track(s)")
            if tab == 0:
                lines.extend(self._subtitle_result(subtitles, "copy"))
            elif tab in (2, 3):
                selected = (self.subtitle_burn_track_var.get() if tab == 2 else
                            self.combined_subtitle_burn_track_var.get()) if sub_action == "burn" else (
                            self.subtitle_track_var.get() if tab == 2 else
                            self.combined_subtitle_track_var.get())
                lines.extend(self._subtitle_result(subtitles, sub_action, selected))
                if sub_action == "burn" and any(
                        "dovi" in item.get("side_data_type", "").lower()
                        for stream in streams if stream["codec_type"] == "video"
                        for item in stream.get("side_data_list", [])):
                    lines.append("Warning: Dolby Vision RPU will not be preserved")
        outputs = self._result_outputs(self.current_file, tab, subtitles)
        if tab == 1 and not valid_range:
            lines.append("Output: set a valid range first")
        else:
            lines.append("Output: " + (", ".join(str(path) for path in outputs) or "none"))
            if not self.dry_run_var.get() and any(path.exists() for path in outputs):
                lines.append("Warning: output already exists; this file will be skipped")
        if self.dry_run_var.get():
            lines.append("Dry run: preview only; no output will be written")
        return "\n".join(lines)

    def _subtitle_result(self, subtitle_streams, action, selected=-1):
        if action == "extract":
            outputs = self._result_outputs(self.current_file, 2, subtitle_streams)
            return ["Extract: " + ", ".join(
                f"S{index} {codec_display(stream.get('codec_name', '?'))} → {output.name}"
                for index, (stream, output) in enumerate(zip(subtitle_streams, outputs)))] if outputs else [
                    "Subtitles: none to extract"]
        if action == "burn":
            track = (f"S{selected} {codec_display(subtitle_streams[selected].get('codec_name', '?'))}"
                     if 0 <= selected < len(subtitle_streams) else "select a subtitle track")
            return [f"Burn: {track} into video", f"Remove: all {len(subtitle_streams)} subtitle stream(s)"]
        if action == "keep_one" and not 0 <= selected < len(subtitle_streams):
            return ["Subtitles: select a track to keep"]
        plan = plan_subtitle_streams(subtitle_streams, action, selected)
        groups = {"Keep": [], "Convert": [], "Remove": []}
        for index, stream in enumerate(subtitle_streams):
            label = f"S{index} {codec_display(stream.get('codec_name', '?'))} ({get_language(stream)})"
            target = next((item for item in plan if item["map"] == index), None)
            if target is None:
                groups["Remove"].append(label)
            elif target["codec"] != "copy":
                groups["Convert"].append(f"{label} → SRT")
            else:
                groups["Keep"].append(label)
        return [f"{action}: {', '.join(labels)}" for action, labels in groups.items() if labels] or [
            "Subtitles: none"]

    def _toggle_log(self):
        if self.log.winfo_manager():
            self.log.pack_forget()
            self.log_label.pack_forget()
            self.btn_log.configure(text="Show console ▾")
        else:
            self.log_label.pack(fill="x", padx=16, pady=(4, 0), before=self.status_bar)
            self.log.pack(fill="both", padx=16, pady=(0, 10), before=self.status_bar)
            self.btn_log.configure(text="Hide console ▴")

    def _audio_result(self, audio_streams, choice):
        plan = plan_audio_streams(audio_streams, choice)
        groups = {"Keep": [], "Convert": [], "Add": [], "Remove": []}
        for index, stream in enumerate(audio_streams):
            label = f"A{index} {codec_display(stream.get('codec_name', '?'))} ({get_language(stream)})"
            copies = any(item["map"] == index and item["codec"] == "copy" for item in plan)
            encodes = any(item["map"] == index and item["codec"] != "copy" for item in plan)
            if copies:
                groups["Keep"].append(label)
            if encodes:
                groups["Add" if copies else "Convert"].append(f"{label} → EAC3")
            if not copies and not encodes:
                groups["Remove"].append(label)
        return [f"{action}: {', '.join(labels)}" for action, labels in groups.items() if labels]

    def _result_outputs(self, path, active_tab, subtitle_streams):
        path = Path(path)
        if active_tab == 2 and self.subtitle_action.get() == "extract":
            return [output for _, output in build_subtitle_extract_commands(path, subtitle_streams)]
        if active_tab == 0:
            suffix = ".fixed.mkv"
        elif active_tab == 1:
            suffix = (f".crop_{self.crop_start.get().replace(':', '-')}_"
                      f"{self.crop_end.get().replace(':', '-')}.mkv")
        elif active_tab == 2:
            suffix = {"remove_all": ".nosubs.mkv", "burn": ".burned.mkv"}.get(
                self.subtitle_action.get(), ".subsfix.mkv")
        else:
            suffix = (".av.burned.mkv" if self.combined_subtitle_action.get() == "burn"
                      else ".av.mkv")
        return [path.with_name(path.stem + suffix)]

    # -------- Audio Tab --------
    def _build_audio_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  🎧  Audio Tool  ")

        # Scrollable wrapper (#1)
        scroll = ScrollableFrame(tab)
        scroll.pack(fill="both", expand=True)
        inner = scroll.interior

        desc = tk.Label(inner, text="Convert, replace, or remove DTS audio tracks in MKV files.",
                        bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 9), anchor="w")
        desc.pack(anchor="w", padx=12, pady=(10, 6))

        # Action choices
        action_frame = tk.LabelFrame(inner, text="Action", bg=BG_DARK, fg=FG_ACCENT,
                                     font=("Segoe UI", 10, "bold"), padx=8, pady=4)
        action_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.audio_action = tk.StringVar(value="1")

        actions = [
            ("1", "Add EAC3 alongside original tracks",
             "Keeps original DTS, TrueHD, FLAC, and OPUS tracks and adds a new E-AC-3 640 kbps track for each"),
            ("2", "Replace supported audio with EAC3",
             "Removes DTS, TrueHD, FLAC, and OPUS tracks, replaces them with E-AC-3 640 kbps"),
            ("3", "Add EAC3 and make it default",
             "Keeps DTS, TrueHD, FLAC, and OPUS tracks, adds E-AC-3 and marks it as default for playback"),
            ("4", "Remove supported audio tracks",
             "Strips DTS, TrueHD, FLAC, and OPUS tracks entirely, keeps everything else"),
            ("5", "Keep only one audio track",
             "Select a single audio track to keep, discard the rest"),
            ("6", "Keep converted EAC3 tracks only",
             "Converts DTS, TrueHD, FLAC, and OPUS to E-AC-3, drops all other audio"),
            ("7", "Convert one track to EAC3, remove other audio",
             "Convert the selected audio track to E-AC-3 640 kbps and remove all other audio tracks"),
        ]

        for idx, (val, label, tip_text) in enumerate(actions):
            row_bg = ROW_BG_EVEN
            row = tk.Frame(action_frame, bg=row_bg, padx=4, pady=2)
            row.pack(fill="x")
            rb = tk.Radiobutton(row, text=label,
                                variable=self.audio_action, value=val,
                                command=self._on_audio_action_change,
                                bg=row_bg, fg=FG_TEXT, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 10), anchor="w",
                                indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            ToolTip(rb, tip_text)

        self.audio_track_frame = tk.LabelFrame(inner, text="Select Audio Track",
                                               bg=BG_DARK, fg=FG_ACCENT,
                                               font=("Segoe UI", 10, "bold"))
        self.audio_track_var = tk.IntVar(value=-1)
        self.audio_track_widgets = []
        self._audio_inner = inner  # keep ref for track picker packing

    def _on_audio_action_change(self):
        if self.audio_action.get() in ("5", "7") and self.current_info:
            self._show_audio_track_picker()
        else:
            self.audio_track_frame.pack_forget()

    def _show_audio_track_picker(self):
        for w in self.audio_track_widgets:
            w.destroy()
        self.audio_track_widgets.clear()
        self.audio_track_var.set(-1)

        if not self.current_info:
            return

        audio_streams = [s for s in self.current_info["streams"]
                         if s["codec_type"] == "audio"]
        if not audio_streams:
            return

        for i, a in enumerate(audio_streams):
            acodec = codec_display(a.get("codec_name", "?"))
            ch = channel_layout(a)
            lang = get_language(a)
            title = get_title(a)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.audio_track_frame, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            # Bold codec, light metadata (#6)
            label_bold = f"[{i}] {acodec}  {ch}"
            label_light = f"  {lang}"
            if title:
                label_light += f"  «{title}»"
            rb = tk.Radiobutton(row, text=label_bold + label_light,
                                variable=self.audio_track_var, value=i,
                                bg=row_bg, fg=COLOR_AUDIO, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.audio_track_widgets.append(row)

        self.audio_track_frame.pack(fill="x", padx=12, pady=(0, 6),
                                    in_=self._audio_inner)

    # -------- Settings Tab --------
    # -------- Combined Tab --------
    def _build_combined_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  🎬  Combined  ")

        scroll = ScrollableFrame(tab)
        scroll.pack(fill="both", expand=True)
        inner = scroll.interior
        self._combined_inner = inner

        desc = tk.Label(inner,
                        text="Fix audio and convert subtitles in a single FFmpeg pass.",
                        bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 9), anchor="w")
        desc.pack(anchor="w", padx=12, pady=(10, 6))

        # ── Audio Action ──────────────────────────────────────────
        audio_frame = tk.LabelFrame(inner, text="Audio Action", bg=BG_DARK, fg=COLOR_AUDIO,
                                    font=("Segoe UI", 10, "bold"), padx=8, pady=4)
        audio_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.combined_audio_action = tk.StringVar(value="1")
        audio_actions = [
            ("1", "Add EAC3 alongside original tracks",
             "Keeps original DTS, TrueHD, FLAC, and OPUS tracks and adds a new E-AC-3 640 kbps track for each"),
            ("2", "Replace supported audio with EAC3",
             "Removes DTS, TrueHD, FLAC, and OPUS tracks, replaces them with E-AC-3 640 kbps"),
            ("3", "Add EAC3 and make it default",
             "Keeps DTS, TrueHD, FLAC, and OPUS tracks, adds E-AC-3 and marks it as default for playback"),
            ("4", "Remove supported audio tracks",
             "Strips DTS, TrueHD, FLAC, and OPUS tracks entirely, keeps everything else"),
            ("5", "Keep only one audio track",
             "Select a single audio track to keep, discard the rest"),
            ("6", "Keep converted EAC3 tracks only",
             "Converts DTS, TrueHD, FLAC, and OPUS to E-AC-3, drops all other audio"),
            ("7", "Convert one track to EAC3, remove other audio",
             "Convert the selected audio track to E-AC-3 640 kbps and remove all other audio tracks"),
        ]
        for i, (val, label, tip_text) in enumerate(audio_actions):
            row_bg = ROW_BG_EVEN
            row = tk.Frame(audio_frame, bg=row_bg, padx=4, pady=2)
            row.pack(fill="x")
            rb = tk.Radiobutton(row, text=label,
                                variable=self.combined_audio_action, value=val,
                                command=self._on_combined_audio_action_change,
                                bg=row_bg, fg=FG_TEXT, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 10), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            ToolTip(rb, tip_text)

        self.combined_audio_track_frame = tk.LabelFrame(inner, text="Select Audio Track",
                                                        bg=BG_DARK, fg=FG_ACCENT,
                                                        font=("Segoe UI", 10, "bold"))
        self.combined_audio_track_var = tk.IntVar(value=-1)
        self.combined_audio_track_widgets = []

        # ── Subtitle Action ───────────────────────────────────────
        sub_frame = tk.LabelFrame(inner, text="Subtitle Action", bg=BG_DARK, fg=COLOR_SUBTITLE,
                                  font=("Segoe UI", 10, "bold"), padx=8, pady=4)
        sub_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.combined_subtitle_action = tk.StringVar(value="copy")
        sub_actions = [
            ("copy",
             "Keep all subtitle tracks unchanged",
             "Copies all subtitle streams to the output without modification"),
            ("ass_to_srt",
             "Convert ASS/SSA to SRT",
             "Converts ASS and SSA text subtitle streams to SRT; PGS tracks are copied unchanged"),
            ("text_to_srt",
             "Convert text subtitles to SRT",
             "Converts all text-based subtitle streams to SRT; PGS tracks are copied unchanged"),
            ("keep_one",
             "Keep only one subtitle track",
             "Select a single subtitle track to retain; all others are discarded"),
            ("burn",
             "Burn a subtitle into video",
             "Permanently renders the subtitle into video frames. "
             "Re-encodes with HEVC NVENC. HDR10 metadata is preserved; "
             "Dolby Vision RPU cannot be preserved during re-encode."),
            ("remove_all",
             "Remove all subtitle tracks",
             "Strips every subtitle stream from the output MKV"),
        ]
        for i, (val, label, tip_text) in enumerate(sub_actions):
            row_bg = ROW_BG_EVEN
            row = tk.Frame(sub_frame, bg=row_bg, padx=4, pady=2)
            row.pack(fill="x")
            rb = tk.Radiobutton(row, text=label,
                                variable=self.combined_subtitle_action, value=val,
                                command=self._on_combined_subtitle_action_change,
                                bg=row_bg, fg=FG_TEXT, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 10), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            ToolTip(rb, tip_text)

        # Subtitle track picker — shown only when action == "keep_one"
        self.combined_subtitle_track_frame = tk.LabelFrame(inner, text="Select Subtitle Track",
                                                           bg=BG_DARK, fg=FG_ACCENT,
                                                           font=("Segoe UI", 10, "bold"))
        self.combined_subtitle_track_var = tk.IntVar(value=-1)
        self.combined_subtitle_track_widgets = []

        # Burn controls frame — shown only when action == "burn"
        self.combined_subtitle_burn_frame = tk.LabelFrame(inner, text="Burn Settings",
                                                          bg=BG_DARK, fg=FG_ACCENT,
                                                          font=("Segoe UI", 10, "bold"),
                                                          padx=8, pady=4)
        crf_row2 = tk.Frame(self.combined_subtitle_burn_frame, bg=BG_DARK)
        crf_row2.pack(fill="x", pady=(4, 2))
        tk.Label(crf_row2, text="Video quality (CQ):", bg=BG_DARK, fg=FG_TEXT,
                 font=("Segoe UI", 9)).pack(side="left")
        self.combined_subtitle_burn_crf_var = tk.StringVar(value="15")
        crf_entry2 = tk.Entry(crf_row2, textvariable=self.combined_subtitle_burn_crf_var,
                              width=4, bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT,
                              font=("Consolas", 9), relief="flat", borderwidth=4)
        crf_entry2.pack(side="left", padx=(6, 8))
        ToolTip(crf_entry2, "NVENC CQ: lower values prioritize quality and larger files")
        tk.Label(crf_row2, text="Lower = higher quality / larger file",
                 bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 8)).pack(side="left")
        tk.Label(self.combined_subtitle_burn_frame,
                 text="ℹ  HDR10 metadata preserved.  Dolby Vision RPU cannot be preserved during re-encode.",
                 bg=BG_DARK, fg=FG_YELLOW, font=("Segoe UI", 8), anchor="w",
                 wraplength=560).pack(anchor="w", pady=(0, 4))
        tk.Label(self.combined_subtitle_burn_frame, text="Select subtitle track to burn:",
                 bg=BG_DARK, fg=FG_ACCENT, font=("Segoe UI", 9, "bold"),
                 anchor="w").pack(anchor="w", pady=(4, 2))
        self.combined_subtitle_burn_track_var = tk.IntVar(value=-1)
        self.combined_subtitle_burn_track_widgets = []
        self.combined_subtitle_burn_track_container = tk.Frame(
            self.combined_subtitle_burn_frame, bg=BG_DARK)
        self.combined_subtitle_burn_track_container.pack(fill="x")

    def _on_combined_audio_action_change(self):
        if self.combined_audio_action.get() in ("5", "7") and self.current_info:
            self._show_combined_audio_track_picker()
        else:
            self.combined_audio_track_frame.pack_forget()

    def _on_combined_subtitle_action_change(self):
        action = self.combined_subtitle_action.get()
        if action == "keep_one" and self.current_info:
            self._show_combined_subtitle_track_picker()
        else:
            self.combined_subtitle_track_frame.pack_forget()
        if action == "burn" and self.current_info:
            self._show_combined_subtitle_burn_controls()
        else:
            self.combined_subtitle_burn_frame.pack_forget()

    def _show_combined_audio_track_picker(self):
        for w in self.combined_audio_track_widgets:
            w.destroy()
        self.combined_audio_track_widgets.clear()
        self.combined_audio_track_var.set(-1)
        if not self.current_info:
            return
        audio_streams = [s for s in self.current_info["streams"]
                         if s["codec_type"] == "audio"]
        if not audio_streams:
            return
        for i, a in enumerate(audio_streams):
            acodec = codec_display(a.get("codec_name", "?"))
            ch = channel_layout(a)
            lang = get_language(a)
            title = get_title(a)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.combined_audio_track_frame, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            label_text = f"[{i}] {acodec}  {ch}  {lang}"
            if title:
                label_text += f"  «{title}»"
            rb = tk.Radiobutton(row, text=label_text,
                                variable=self.combined_audio_track_var, value=i,
                                bg=row_bg, fg=COLOR_AUDIO, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.combined_audio_track_widgets.append(row)
        self.combined_audio_track_frame.pack(fill="x", padx=12, pady=(0, 6),
                                             in_=self._combined_inner)

    def _show_combined_subtitle_track_picker(self):
        for w in self.combined_subtitle_track_widgets:
            w.destroy()
        self.combined_subtitle_track_widgets.clear()
        self.combined_subtitle_track_var.set(-1)
        if not self.current_info:
            return
        sub_streams = [s for s in self.current_info["streams"]
                       if s["codec_type"] == "subtitle"]
        if not sub_streams:
            return
        for i, s in enumerate(sub_streams):
            scodec = codec_display(s.get("codec_name", "?"))
            lang = get_language(s)
            title = get_title(s)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.combined_subtitle_track_frame, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            label_text = f"[{i}] {scodec}  {lang}"
            if title:
                label_text += f"  «{title}»"
            rb = tk.Radiobutton(row, text=label_text,
                                variable=self.combined_subtitle_track_var, value=i,
                                bg=row_bg, fg=COLOR_SUBTITLE, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.combined_subtitle_track_widgets.append(row)
        self.combined_subtitle_track_frame.pack(fill="x", padx=12, pady=(0, 6),
                                                in_=self._combined_inner)

    def _show_combined_subtitle_burn_controls(self):
        for w in self.combined_subtitle_burn_track_widgets:
            w.destroy()
        self.combined_subtitle_burn_track_widgets.clear()
        self.combined_subtitle_burn_track_var.set(-1)
        if not self.current_info:
            return
        sub_streams = [s for s in self.current_info["streams"]
                       if s["codec_type"] == "subtitle"]
        if not sub_streams:
            return
        for i, s in enumerate(sub_streams):
            scodec = codec_display(s.get("codec_name", "?"))
            lang = get_language(s)
            title = get_title(s)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.combined_subtitle_burn_track_container, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            label_text = f"[{i}] {scodec}  {lang}"
            if title:
                label_text += f"  \u00ab{title}\u00bb"
            rb = tk.Radiobutton(row, text=label_text,
                                variable=self.combined_subtitle_burn_track_var, value=i,
                                bg=row_bg, fg=COLOR_SUBTITLE, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.combined_subtitle_burn_track_widgets.append(row)
        self.combined_subtitle_burn_frame.pack(fill="x", padx=12, pady=(0, 6),
                                               in_=self._combined_inner)

    def _build_settings_tab(self):
        if hasattr(self, "settings_window") and self.settings_window.winfo_exists():
            self.settings_window.lift()
            return
        tab = self.settings_window = tk.Toplevel(self.root)
        tab.title("Settings · MKV Toolkit")
        tab.configure(bg=BG_DARK)
        tab.geometry("670x300")
        tab.minsize(560, 260)
        tab.transient(self.root)

        desc = ttk.Label(tab, text="Configure tool paths. Changes are saved automatically.",
                         foreground=FG_DIM, font=("Segoe UI", 9))
        desc.pack(anchor="w", padx=12, pady=(10, 6))

        paths_frame = ttk.LabelFrame(tab, text="Tool Paths")
        paths_frame.pack(fill="x", padx=12, pady=(0, 6))

        # FFmpeg path (monospace for paths #5)
        row_ff = ttk.Frame(paths_frame)
        row_ff.pack(fill="x", padx=16, pady=(8, 4))
        ttk.Label(row_ff, text="FFmpeg:", width=10).pack(side="left")
        self.settings_ffmpeg = tk.StringVar(value=FFMPEG)
        e_ff = tk.Entry(row_ff, textvariable=self.settings_ffmpeg, width=50,
                        bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT,
                        font=("Consolas", 9), relief="flat", borderwidth=4)
        e_ff.pack(side="left", padx=(4, 6), fill="x", expand=True)
        ttk.Button(row_ff, text="Browse…",
                   command=lambda: self._browse_exe(self.settings_ffmpeg)).pack(side="left")

        # FFprobe path (monospace for paths #5)
        row_fp = ttk.Frame(paths_frame)
        row_fp.pack(fill="x", padx=16, pady=(4, 8))
        ttk.Label(row_fp, text="FFprobe:", width=10).pack(side="left")
        self.settings_ffprobe = tk.StringVar(value=FFPROBE)
        e_fp = tk.Entry(row_fp, textvariable=self.settings_ffprobe, width=50,
                        bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT,
                        font=("Consolas", 9), relief="flat", borderwidth=4)
        e_fp.pack(side="left", padx=(4, 6), fill="x", expand=True)
        ttk.Button(row_fp, text="Browse…",
                   command=lambda: self._browse_exe(self.settings_ffprobe)).pack(side="left")

        # Save / validate buttons
        btn_row = ttk.Frame(paths_frame)
        btn_row.pack(fill="x", padx=16, pady=(0, 10))
        ttk.Button(btn_row, text="Save & Apply",
                   command=self._save_settings, style="Secondary.TButton").pack(side="left")
        ttk.Button(btn_row, text="Verify Paths",
                   command=self._verify_paths).pack(side="left", padx=(10, 0))
        ttk.Button(btn_row, text="Reset to Defaults",
                   command=self._reset_settings).pack(side="left", padx=(10, 0))

        self.settings_status = ttk.Label(tab, text="", foreground=FG_DIM)
        self.settings_status.pack(anchor="w", padx=12, pady=(4, 6))

        # Info about drag-and-drop
        dnd_frame = ttk.LabelFrame(tab, text="Drag & Drop")
        dnd_frame.pack(fill="x", padx=12, pady=(0, 6))
        if _HAS_DND:
            ttk.Label(dnd_frame, text="✅  tkinterdnd2 detected — drag & drop is enabled.",
                      foreground=FG_GREEN).pack(anchor="w", padx=16, pady=8)
        else:
            ttk.Label(dnd_frame, text="ℹ  Install tkinterdnd2 (pip install tkinterdnd2) for drag & drop support.",
                      foreground=FG_YELLOW).pack(anchor="w", padx=16, pady=8)

    def _browse_exe(self, var):
        path = filedialog.askopenfilename(
            filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
            title="Select executable")
        if path:
            var.set(path)

    def _save_settings(self):
        global FFMPEG, FFPROBE
        ff = self.settings_ffmpeg.get().strip()
        fp = self.settings_ffprobe.get().strip()
        if not ff or not fp:
            self.settings_status.config(text="⚠ Paths cannot be empty.", foreground=FG_RED)
            return
        FFMPEG = ff
        FFPROBE = fp
        _save_config({"ffmpeg": ff, "ffprobe": fp})
        self.settings_status.config(text="✅ Settings saved.", foreground=FG_GREEN)

    def _verify_paths(self):
        ff = self.settings_ffmpeg.get().strip()
        fp = self.settings_ffprobe.get().strip()
        issues = []
        if not Path(ff).is_file():
            issues.append(f"FFmpeg not found: {ff}")
        if not Path(fp).is_file():
            issues.append(f"FFprobe not found: {fp}")
        if issues:
            self.settings_status.config(text="❌  " + "; ".join(issues), foreground=FG_RED)
        else:
            self.settings_status.config(text="✅ Both paths are valid.", foreground=FG_GREEN)

    def _reset_settings(self):
        self.settings_ffmpeg.set(_DEFAULT_FFMPEG)
        self.settings_ffprobe.set(_DEFAULT_FFPROBE)
        self._save_settings()
        self.settings_status.config(text="✅ Reset to defaults and saved.", foreground=FG_GREEN)

    # -------- Drag & Drop --------
    def _setup_drag_and_drop(self):
        """Register drag-and-drop handler if tkinterdnd2 is available."""
        if not _HAS_DND:
            return
        try:
            self.root.drop_target_register(tkinterdnd2.DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass  # graceful fallback if DnD init fails

    def _on_drop(self, event):
        """Handle a file dropped onto the window."""
        if self.processing:
            return
        raw = event.data
        # tkdnd wraps paths with spaces in braces: {C:\path with spaces\file.mkv}
        if raw.startswith("{"):
            path = raw.strip("{} ")
        else:
            path = raw.strip()
        # Take the first file if multiple were dropped
        if "\n" in path:
            path = path.split("\n")[0].strip()
        if not path.lower().endswith((".mkv", ".mp4", ".avi", ".ts")):
            self.status_var.set("Dropped file is not a supported video format.")
            return
        self._set_files([path])

    # -------- Crop Tab --------
    def _build_crop_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  ✂  Crop Tool  ")

        # Scrollable wrapper (#1)
        scroll = ScrollableFrame(tab)
        scroll.pack(fill="both", expand=True)
        inner = scroll.interior

        desc = tk.Label(inner, text="Extract a time range from an MKV file without re-encoding.",
                        bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 9), anchor="w")
        desc.pack(anchor="w", padx=12, pady=(10, 6))

        time_frame = tk.LabelFrame(inner, text="Time Range", bg=BG_DARK, fg=FG_ACCENT,
                                    font=("Segoe UI", 10, "bold"), padx=8, pady=4)
        time_frame.pack(fill="x", padx=12, pady=(0, 6))

        row1 = ttk.Frame(time_frame)
        row1.pack(fill="x", padx=16, pady=(8, 4))
        ttk.Label(row1, text="Start Time:").pack(side="left")
        self.crop_start = tk.StringVar()
        e1 = ttk.Entry(row1, textvariable=self.crop_start, width=14)
        e1.pack(side="left", padx=(8, 20))
        ToolTip(e1, "Format: HH:MM:SS  or  MM:SS  or  seconds")

        ttk.Label(row1, text="End Time:").pack(side="left")
        self.crop_end = tk.StringVar()
        e2 = ttk.Entry(row1, textvariable=self.crop_end, width=14)
        e2.pack(side="left", padx=(8, 0))
        ToolTip(e2, "Format: HH:MM:SS  or  MM:SS  or  seconds")

        self.crop_duration_label = ttk.Label(time_frame, text="", foreground=FG_DIM)
        self.crop_duration_label.pack(anchor="w", padx=16, pady=(0, 8))

        # Bind changes to recalc duration
        self.crop_start.trace_add("write", self._update_crop_duration)
        self.crop_end.trace_add("write", self._update_crop_duration)

        # Timeline widget
        tl_frame = tk.LabelFrame(inner, text="Timeline", bg=BG_DARK, fg=FG_ACCENT,
                                  font=("Segoe UI", 10, "bold"), padx=4, pady=4)
        tl_frame.pack(fill="x", padx=12, pady=(0, 6))
        self.timeline = TimelineWidget(tl_frame, self.crop_start, self.crop_end)
        self.timeline.pack(fill="x")

        # Stream selection
        self.crop_streams_frame = tk.LabelFrame(inner, text="Streams to Include",
                                                 bg=BG_DARK, fg=FG_ACCENT,
                                                 font=("Segoe UI", 10, "bold"),
                                                 padx=8, pady=4)
        self.crop_streams_frame.pack(fill="x", padx=12, pady=(0, 6))
        self.crop_stream_vars = []   # list of (index, BooleanVar)
        self.crop_stream_widgets = []

        self._populate_crop_streams()

    def _update_crop_duration(self, *_args):
        s = parse_time_to_seconds(self.crop_start.get())
        e = parse_time_to_seconds(self.crop_end.get())
        if s is not None and e is not None and e > s:
            dur = format_duration(e - s)
            self.crop_duration_label.config(text=f"Segment duration: {dur}",
                                            foreground=FG_GREEN)
        elif s is not None and e is not None and e <= s:
            self.crop_duration_label.config(text="⚠ End must be after start",
                                            foreground=FG_RED)
        else:
            self.crop_duration_label.config(text="", foreground=FG_DIM)

    def _populate_crop_streams(self):
        for w in self.crop_stream_widgets:
            w.destroy()
        self.crop_stream_widgets.clear()
        self.crop_stream_vars.clear()

        if not self.current_info:
            lbl = tk.Label(self.crop_streams_frame,
                           text="Load a file to see available streams.",
                           bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 9))
            lbl.pack(anchor="w", padx=16, pady=6)
            self.crop_stream_widgets.append(lbl)
            return

        for row_idx, s in enumerate(self.current_info["streams"]):
            idx = s["index"]
            stype = s["codec_type"]
            codec = codec_display(s.get("codec_name", "?"))
            lang = s.get("tags", {}).get("language", "und")
            title = s.get("tags", {}).get("title", "")
            ch_info = ""
            if stype == "audio":
                ch_info = f"  {channel_layout(s)}"
            elif stype == "video":
                ch_info = f"  {s.get('width', '?')}×{s.get('height', '?')}"

            # Color per stream type (#7)
            fg = {"video": COLOR_VIDEO, "audio": COLOR_AUDIO,
                  "subtitle": COLOR_SUBTITLE}.get(stype, FG_TEXT)

            # Alternating row (#9)
            row_bg = ROW_BG_EVEN if row_idx % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.crop_streams_frame, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")

            var = tk.BooleanVar(value=True)
            var.trace_add("write", self._update_result)
            # Bold codec, light metadata (#6)
            bold_text = f"[{idx}] {stype.upper()}  {codec}{ch_info}"
            light_text = f"  {lang}"
            if title:
                light_text += f"  «{title}»"

            cb = tk.Checkbutton(row, text=bold_text + light_text, variable=var,
                                bg=row_bg, fg=fg, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w",
                                indicatoron=True)
            cb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)

            self.crop_stream_vars.append((idx, var))
            self.crop_stream_widgets.append(row)

    # -------- Subtitle Tab --------
    def _build_subtitle_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text="  💬  Subtitle Tool  ")

        scroll = ScrollableFrame(tab)
        scroll.pack(fill="both", expand=True)
        inner = scroll.interior

        desc = tk.Label(inner,
                        text="Convert ASS/SSA subtitle tracks to SRT, extract tracks, or strip subs from MKV files.",
                        bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 9), anchor="w")
        desc.pack(anchor="w", padx=12, pady=(10, 6))

        # Action choices
        action_frame = tk.LabelFrame(inner, text="Action", bg=BG_DARK, fg=FG_ACCENT,
                                     font=("Segoe UI", 10, "bold"), padx=8, pady=4)
        action_frame.pack(fill="x", padx=12, pady=(0, 6))

        self.subtitle_action = tk.StringVar(value="ass_to_srt")

        sub_actions = [
            ("ass_to_srt",
             "Convert ASS/SSA to SRT",
             "Converts ASS and SSA text subtitle streams to SRT format; "
             "PGS image-based tracks and other formats are copied unchanged"),
            ("text_to_srt",
             "Convert text subtitles to SRT",
             "Converts all text-based subtitle streams (ASS, SSA, WebVTT, …) to SRT; "
             "PGS image-based tracks are copied unchanged"),
            ("extract",
             "Extract subtitles to files",
             "Saves each subtitle stream as a separate file alongside the MKV: "
             "text tracks become .srt, PGS tracks become .sup"),
            ("keep_one",
             "Keep only one subtitle track",
             "Select a single subtitle track to retain; all others are discarded"),
            ("burn",
             "Burn a subtitle into video",
             "Permanently renders the subtitle graphics/text into the video frames. "
             "Re-encodes with HEVC NVENC. HDR10 metadata is preserved; "
             "Dolby Vision RPU cannot be preserved during re-encode."),
            ("remove_all",
             "Remove all subtitle tracks",
             "Strips every subtitle stream from the output MKV"),
        ]

        for idx, (val, label, tip_text) in enumerate(sub_actions):
            row_bg = ROW_BG_EVEN
            row = tk.Frame(action_frame, bg=row_bg, padx=4, pady=2)
            row.pack(fill="x")
            rb = tk.Radiobutton(row, text=label,
                                variable=self.subtitle_action, value=val,
                                command=self._on_subtitle_action_change,
                                bg=row_bg, fg=FG_TEXT, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 10), anchor="w",
                                indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            ToolTip(rb, tip_text)

        # Track selection frame (for "keep_one" action — shown on demand)
        self.subtitle_track_frame = tk.LabelFrame(inner, text="Select Subtitle Track",
                                                  bg=BG_DARK, fg=FG_ACCENT,
                                                  font=("Segoe UI", 10, "bold"))
        self.subtitle_track_var = tk.IntVar(value=-1)
        self.subtitle_track_widgets = []

        # Burn controls frame (for "burn" action — shown on demand)
        self.subtitle_burn_frame = tk.LabelFrame(inner, text="Burn Settings",
                                                 bg=BG_DARK, fg=FG_ACCENT,
                                                 font=("Segoe UI", 10, "bold"),
                                                 padx=8, pady=4)
        crf_row = tk.Frame(self.subtitle_burn_frame, bg=BG_DARK)
        crf_row.pack(fill="x", pady=(4, 2))
        tk.Label(crf_row, text="Video quality (CQ):", bg=BG_DARK, fg=FG_TEXT,
                 font=("Segoe UI", 9)).pack(side="left")
        self.subtitle_burn_crf_var = tk.StringVar(value="15")
        crf_entry = tk.Entry(crf_row, textvariable=self.subtitle_burn_crf_var, width=4,
                             bg=BG_INPUT, fg=FG_TEXT, insertbackground=FG_TEXT,
                             font=("Consolas", 9), relief="flat", borderwidth=4)
        crf_entry.pack(side="left", padx=(6, 8))
        ToolTip(crf_entry, "NVENC CQ: lower values prioritize quality and larger files")
        tk.Label(crf_row, text="Lower = higher quality / larger file",
                 bg=BG_DARK, fg=FG_DIM, font=("Segoe UI", 8)).pack(side="left")
        tk.Label(self.subtitle_burn_frame,
                 text="ℹ  HDR10 metadata preserved.  Dolby Vision RPU cannot be preserved during re-encode.",
                 bg=BG_DARK, fg=FG_YELLOW, font=("Segoe UI", 8), anchor="w",
                 wraplength=560).pack(anchor="w", pady=(0, 4))
        tk.Label(self.subtitle_burn_frame, text="Select subtitle track to burn:",
                 bg=BG_DARK, fg=FG_ACCENT, font=("Segoe UI", 9, "bold"),
                 anchor="w").pack(anchor="w", pady=(4, 2))
        self.subtitle_burn_track_var = tk.IntVar(value=-1)
        self.subtitle_burn_track_widgets = []
        self.subtitle_burn_track_container = tk.Frame(self.subtitle_burn_frame, bg=BG_DARK)
        self.subtitle_burn_track_container.pack(fill="x")

        self._subtitle_inner = inner

    def _on_subtitle_action_change(self):
        action = self.subtitle_action.get()
        if action == "keep_one" and self.current_info:
            self._show_subtitle_track_picker()
        else:
            self.subtitle_track_frame.pack_forget()
        if action == "burn" and self.current_info:
            self._show_subtitle_burn_controls()
        else:
            self.subtitle_burn_frame.pack_forget()

    def _show_subtitle_track_picker(self):
        for w in self.subtitle_track_widgets:
            w.destroy()
        self.subtitle_track_widgets.clear()
        self.subtitle_track_var.set(-1)

        if not self.current_info:
            return

        sub_streams = [s for s in self.current_info["streams"]
                       if s["codec_type"] == "subtitle"]
        if not sub_streams:
            return

        for i, s in enumerate(sub_streams):
            scodec = codec_display(s.get("codec_name", "?"))
            lang = get_language(s)
            title = get_title(s)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.subtitle_track_frame, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            label_text = f"[{i}] {scodec}  {lang}"
            if title:
                label_text += f"  «{title}»"
            rb = tk.Radiobutton(row, text=label_text,
                                variable=self.subtitle_track_var, value=i,
                                bg=row_bg, fg=COLOR_SUBTITLE, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.subtitle_track_widgets.append(row)

        self.subtitle_track_frame.pack(fill="x", padx=12, pady=(0, 6),
                                       in_=self._subtitle_inner)

    def _show_subtitle_burn_controls(self):
        for w in self.subtitle_burn_track_widgets:
            w.destroy()
        self.subtitle_burn_track_widgets.clear()
        self.subtitle_burn_track_var.set(-1)
        if not self.current_info:
            return
        sub_streams = [s for s in self.current_info["streams"]
                       if s["codec_type"] == "subtitle"]
        if not sub_streams:
            return
        for i, s in enumerate(sub_streams):
            scodec = codec_display(s.get("codec_name", "?"))
            lang = get_language(s)
            title = get_title(s)
            row_bg = ROW_BG_EVEN if i % 2 == 0 else ROW_BG_ODD
            row = tk.Frame(self.subtitle_burn_track_container, bg=row_bg, padx=4, pady=1)
            row.pack(fill="x")
            label_text = f"[{i}] {scodec}  {lang}"
            if title:
                label_text += f"  \u00ab{title}\u00bb"
            rb = tk.Radiobutton(row, text=label_text,
                                variable=self.subtitle_burn_track_var, value=i,
                                bg=row_bg, fg=COLOR_SUBTITLE, selectcolor=BG_INPUT,
                                activebackground=ROW_BG_HOVER, activeforeground=FG_TEXT,
                                font=("Segoe UI", 9), anchor="w", indicatoron=True)
            rb.pack(fill="x", anchor="w")
            _make_hoverable_row(row, row_bg)
            self.subtitle_burn_track_widgets.append(row)
        self.subtitle_burn_frame.pack(fill="x", padx=12, pady=(0, 6),
                                      in_=self._subtitle_inner)

    # -------- File Selection --------
    def _load_file(self, path):
        """Common handler for both file-dialog and drag-and-drop."""
        self.current_file = Path(path)
        self.file_label.config(text=str(self.current_file), fg=FG_ACCENT)
        self.status_var.set(f"Probing {self.current_file.name} …")
        self.root.update_idletasks()

        try:
            self.current_info = probe_mkv(self.current_file)
        except Exception as e:
            self.current_info = None
            self.file_info.clear()
            self.file_info_scroll.canvas.yview_moveto(0)
            self._update_result()
            messagebox.showerror("Probe Error",
                                 f"Could not read file:\n{e}")
            self.status_var.set("Error probing file")
            return

        self.file_info.update_info(self.current_info, str(self.current_file))
        self.file_info_scroll.canvas.yview_moveto(0)
        self.status_var.set("File loaded — ready")

        # Reset progress bar
        self.progress_var.set(0)
        self.progress_label.config(text="0 %")
        self.progress_bar.configure(style="Blue.Horizontal.TProgressbar",
                                    mode="determinate")

        # Refresh sub-panels
        self._populate_crop_streams()
        self._refresh_timeline()
        if self.audio_action.get() in ("5", "7"):
            self._show_audio_track_picker()
        if hasattr(self, "subtitle_action"):
            if self.subtitle_action.get() == "keep_one":
                self._show_subtitle_track_picker()
            elif self.subtitle_action.get() == "burn":
                self._show_subtitle_burn_controls()
        if hasattr(self, "combined_audio_action") and self.combined_audio_action.get() in ("5", "7"):
            self._show_combined_audio_track_picker()
        if hasattr(self, "combined_subtitle_action"):
            if self.combined_subtitle_action.get() == "keep_one":
                self._show_combined_subtitle_track_picker()
            elif self.combined_subtitle_action.get() == "burn":
                self._show_combined_subtitle_burn_controls()
        self._update_result()

    def _refresh_timeline(self):
        """Update the crop timeline with the loaded file's duration."""
        total = self._get_total_seconds()
        if total and total > 0:
            self.timeline.set_duration(total)
        else:
            self.timeline.clear()

    # -------- Processing --------
    def _get_total_seconds(self):
        """Return total file duration in seconds from probed info."""
        try:
            return float(self.current_info["format"]["duration"])
        except (KeyError, ValueError, TypeError):
            return None

    def _progress(self, pct):
        """Thread-safe progress update."""
        self.root.after(0, self._set_progress, pct)

    def _set_progress(self, pct):
        pct = max(0.0, min(pct, 100.0))
        self.progress_var.set(pct)
        self.progress_label.config(text=f"{self.active_job_index + 1}/{len(self.jobs)} · {pct:.0f} %")

    def _mark_job(self, index, state, reason=""):
        job = self.jobs[index]
        job["state"] = state
        if reason:
            job["reason"] = reason
        if state == "Running":
            self.root.after(0, self._set_progress, 0)
        self.root.after(0, self._render_job, index, job.get("tracks", ""),
                        job["output"], reason or state, state)

    def _render_job(self, index, tracks, output, state, tag):
        self.job_list.item(str(index), values=(tracks, output, state), tags=(tag,))
        if self.job_list.selection() == (str(index),):
            self._show_job_detail()

    def _show_job_detail(self, _event=None):
        selection = self.job_list.selection()
        if not selection:
            self.job_detail.set("")
            self.job_detail_label.pack_forget()
            return
        if self.queue_frame.winfo_manager() and not self.job_detail_label.winfo_manager():
            self.job_detail_label.pack(fill="x", padx=16, pady=(0, 2), before=self.notebook)
        index = int(selection[0])
        if index < len(self.jobs):
            job = self.jobs[index]
            detail = job["reason"] or job.get("warning", job["state"])
            self.job_detail.set(f"{job['path']}  →  {job['output']}  ·  {detail}")
        else:
            self.job_detail.set(str(self.audio_files[index]))

    def _prepare_jobs(self, active_tab):
        files = [self.current_file] if active_tab == 1 else self.audio_files
        jobs = []
        for index, path in enumerate(files):
            job = {"path": Path(path), "state": "Ready", "reason": "", "output": ""}
            try:
                info = self.current_info if index == 0 else probe_mkv(path)
                streams = info["streams"]
                audio = [stream for stream in streams if stream["codec_type"] == "audio"]
                subs = [stream for stream in streams if stream["codec_type"] == "subtitle"]
                video = [stream for stream in streams if stream["codec_type"] == "video"]
                duration = format_duration(info.get("format", {}).get("duration"))
                job["tracks"] = f"{duration}  A:{len(audio)} S:{len(subs)}"
                if active_tab in (0, 3):
                    choice = self.audio_action.get() if active_tab == 0 else self.combined_audio_action.get()
                    chosen = self.audio_track_var.get() if active_tab == 0 else self.combined_audio_track_var.get()
                    if choice in ("5", "7"):
                        first_audio = [s for s in self.current_info["streams"] if s["codec_type"] == "audio"]
                        if not self._matching_track(first_audio, audio, chosen):
                            job["reason"] = "Selected audio track differs from the preview"
                    elif active_tab == 0 and not any(
                            "dts" in s.get("codec_name", "") or s.get("codec_name") in ("truehd", "flac", "opus")
                            for s in audio):
                        job["reason"] = "No supported audio tracks"
                    elif not plan_audio_streams(audio, {"mode": "keep_one", "track_idx": chosen} if choice == "5" else choice):
                        job["reason"] = "No audio tracks in output"
                if active_tab in (2, 3):
                    action = self.subtitle_action.get() if active_tab == 2 else self.combined_subtitle_action.get()
                    chosen = (self.subtitle_track_var.get() if active_tab == 2 else self.combined_subtitle_track_var.get())
                    burn_index = (self.subtitle_burn_track_var.get() if active_tab == 2
                                  else self.combined_subtitle_burn_track_var.get())
                    first_subs = [s for s in self.current_info["streams"] if s["codec_type"] == "subtitle"]
                    if action in ("keep_one", "burn") and not self._matching_track(
                            first_subs, subs, burn_index if action == "burn" else chosen):
                        job["reason"] = "Selected subtitle track differs from the preview"
                    elif action == "burn" and not video:
                        job["reason"] = "No video stream to burn subtitles into"
                    elif active_tab == 2 and action != "remove_all" and not subs:
                        job["reason"] = "No subtitle tracks"
                    elif active_tab == 2 and action == "ass_to_srt" and not any(
                            s.get("codec_name") in _ASS_CODECS for s in subs):
                        job["reason"] = "No ASS/SSA subtitles"
                    elif active_tab == 2 and action == "text_to_srt" and not any(
                            s.get("codec_name") in _TEXT_CODECS for s in subs):
                        job["reason"] = "No text subtitles"
                    if action == "burn" and video and any(
                            "dovi" in sd.get("side_data_type", "").lower()
                            for sd in video[0].get("side_data_list", [])):
                        job["warning"] = "Dolby Vision RPU will not be preserved"
                if active_tab == 1:
                    start = parse_time_to_seconds(self.crop_start.get().strip())
                    end = parse_time_to_seconds(self.crop_end.get().strip())
                    selected = [stream for stream in streams if any(
                        stream["index"] == selected_idx and enabled.get()
                        for selected_idx, enabled in self.crop_stream_vars)]
                    if start is None or end is None or end <= start:
                        job["reason"] = "Choose a valid start and end time"
                    elif not selected:
                        job["reason"] = "Select at least one stream"
                    elif end > float(info.get("format", {}).get("duration") or 0):
                        job["reason"] = "End time exceeds file duration"
                outputs = self._result_outputs(path, active_tab, subs)
                if active_tab == 2 and self.subtitle_action.get() == "extract" and not outputs and not job["reason"]:
                    job["reason"] = "No extractable subtitles"
                job["output"] = ", ".join(output.name for output in outputs)
                if not job["reason"] and not self.dry_run_var.get() and any(output.exists() for output in outputs):
                    job["reason"] = "Output already exists"
            except Exception as error:
                job["reason"] = f"Cannot inspect file: {error}"
                job.setdefault("tracks", "")
            if job["reason"]:
                job["state"] = "Skipped"
            jobs.append(job)
            self.job_list.item(str(index), values=(job["tracks"], job["output"],
                                                   job["reason"] or job["state"]),
                               tags=(job["state"],))
        if active_tab == 1:
            for index in range(1, len(self.audio_files)):
                self.job_list.item(str(index), values=("", "", "Not in crop"), tags=("Selected",))
        return jobs

    @staticmethod
    def _matching_track(first_streams, streams, index):
        if index < 0 or index >= len(first_streams) or index >= len(streams):
            return False
        def identity(stream):
            return (stream.get("codec_name"), get_language(stream), get_title(stream),
                    stream.get("channels"))
        return identity(first_streams[index]) == identity(streams[index])

    def _review_jobs(self, jobs):
        ready = sum(job["state"] == "Ready" for job in jobs)
        if not ready:
            messagebox.showwarning("No ready files", "No files can run. Review the reasons in the file queue.")
            return False
        dialog = tk.Toplevel(self.root)
        dialog.title("Review jobs · MKV Toolkit")
        dialog.configure(bg=BG_DARK)
        dialog.geometry("820x390")
        dialog.minsize(700, 340)
        dialog.transient(self.root)
        heading = f"{ready} ready · {len(jobs) - ready} skipped"
        if self.notebook.index(self.notebook.select()) == 1 and len(self.audio_files) > 1:
            heading += f" · Crop uses only the first of {len(self.audio_files)} selected files"
        ttk.Label(dialog, text=heading,
                  font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=16, pady=(12, 8))
        review = ttk.Treeview(dialog, columns=("output", "status"), show="tree headings")
        review.heading("#0", text="Source")
        review.heading("output", text="Planned output")
        review.heading("status", text="Status / reason")
        review.column("#0", width=220)
        review.column("output", width=240)
        review.column("status", width=300)
        review.pack(fill="both", expand=True, padx=16)
        for job in jobs:
            review.insert("", "end", text=job["path"].name,
                          values=(job["output"], job["reason"] or job.get("warning", "Ready")))
        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", padx=16, pady=12)
        approved = [False]

        def confirm():
            approved[0] = True
            dialog.destroy()

        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(buttons, text=f"▶  Run {ready} file{'s' if ready != 1 else ''}",
                   command=confirm, style="Accent.TButton").pack(side="right")
        dialog.grab_set()
        self.root.wait_window(dialog)
        return approved[0]

    def _process(self):
        if self.processing:
            return
        if not self.current_file or not self.current_info:
            messagebox.showwarning("No file", "Please open an MKV file first.")
            return

        active_tab = self.notebook.index(self.notebook.select())
        jobs = self._prepare_jobs(active_tab)
        self.jobs = jobs
        self.active_tab = active_tab
        self._show_job_detail()
        if not self._review_jobs(jobs):
            return
        self.run_options = {
            "dry": self.dry_run_var.get(),
            "audio_action": self.audio_action.get(),
            "audio_track": self.audio_track_var.get(),
            "subtitle_action": self.subtitle_action.get(),
            "subtitle_track": self.subtitle_track_var.get(),
            "subtitle_burn_track": self.subtitle_burn_track_var.get(),
            "subtitle_crf": self.subtitle_burn_crf_var.get(),
            "combined_audio_action": self.combined_audio_action.get(),
            "combined_audio_track": self.combined_audio_track_var.get(),
            "combined_subtitle_action": self.combined_subtitle_action.get(),
            "combined_subtitle_track": self.combined_subtitle_track_var.get(),
            "combined_burn_track": self.combined_subtitle_burn_track_var.get(),
            "combined_crf": self.combined_subtitle_burn_crf_var.get(),
            "crop_start": self.crop_start.get().strip(),
            "crop_end": self.crop_end.get().strip(),
            "crop_streams": [idx for idx, enabled in self.crop_stream_vars if enabled.get()],
        }
        self.log.clear()
        self.processing = True
        self._cancelled = False
        self._proc_holder[0] = None
        self._cmd_holder[0] = ""
        self.progress_var.set(0)
        self.progress_label.config(text=f"1/{len(jobs)} · 0 %")
        self.progress_bar.configure(style="Blue.Horizontal.TProgressbar",
                                    mode="determinate")
        self.btn_process.configure(text="⏳  Processing…")  # (#14)
        self.btn_process.state(["disabled"])
        self.btn_open.state(["disabled"])
        self.btn_cancel.state(["!disabled"])
        self.btn_copy_cmd.state(["disabled"])
        self.progress_frame.pack(fill="x", padx=16, pady=(2, 0),
                                 before=self.log_label if self.log_label.winfo_manager() else self.status_bar)
        if self.run_options["dry"] and not self.log.winfo_manager():
            self._toggle_log()
        self.status_var.set("Processing …")

        if active_tab == 0:
            threading.Thread(target=self._run_audio, daemon=True).start()
        elif active_tab == 1:
            threading.Thread(target=self._run_crop, daemon=True).start()
        elif active_tab == 2:
            threading.Thread(target=self._run_subtitle, daemon=True).start()
        else:
            threading.Thread(target=self._run_combined, daemon=True).start()

    def _cancel(self):
        """Kill the running FFmpeg process."""
        if not self.processing:
            return
        self._cancelled = True
        proc = self._proc_holder[0]
        if proc and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        self.status_var.set("Cancelling …")

    def _finish(self, success, msg):
        """Called on the main thread when processing finishes."""
        if self._cancelled:
            for index, job in enumerate(self.jobs):
                if job["state"] == "Running":
                    self._mark_job(index, "Cancelled")
                elif job["state"] == "Ready":
                    self._mark_job(index, "Skipped", "Not run")
        if self.jobs and not self._cancelled:
            for index, job in enumerate(self.jobs):
                if job["state"] == "Running":
                    self._mark_job(index, "Failed", msg)
                elif job["state"] == "Ready":
                    self._mark_job(index, "Skipped", "Not run")
            done = sum(job["state"] in ("Completed", "Previewed") for job in self.jobs)
            skipped = sum(job["state"] == "Skipped" for job in self.jobs)
            failed = sum(job["state"] == "Failed" for job in self.jobs)
            success = not failed and bool(done)
            label = ("Audio", "Crop", "Subtitles", "Combined")[self.active_tab]
            msg = f"{label}: {done} {'previewed' if self.run_options['dry'] else 'completed'}, {skipped} skipped, {failed} failed."
        self.processing = False
        self._proc_holder[0] = None
        self._update_process_label()
        self.btn_process.state(["!disabled"])
        self.btn_open.state(["!disabled"])
        self.btn_cancel.state(["disabled"])
        if self._cmd_holder[0]:
            self.btn_copy_cmd.state(["!disabled"])
        self.progress_frame.pack_forget()
        if self._cancelled:
            done = sum(job["state"] in ("Completed", "Previewed") for job in self.jobs)
            self.status_var.set(f"Cancelled · {done} completed, {len(self.jobs) - done} not completed")
            self.log.append("\n⚠ Operation cancelled by user.\n")
            self.progress_bar.configure(style="Red.Horizontal.TProgressbar")  # (#10)
            self.progress_label.config(text="—")
            if not self.log.winfo_manager():
                self._toggle_log()
            return
        if success:
            self.status_var.set(msg)
            self.log.append(f"\n✅ {msg}\n")
            self.progress_bar.configure(style="Green.Horizontal.TProgressbar")  # (#10)
            self.progress_var.set(100)
            self.progress_label.config(text="100 %")
            # Brief green flash on button (#14)
            self.btn_process.configure(text="✅  Done!")
            self.root.after(2000, self._update_process_label)
        else:
            self.status_var.set(f"Error: {msg}")
            self.log.append(f"\n❌ Error: {msg}\n")
            self.progress_bar.configure(style="Red.Horizontal.TProgressbar")  # (#10)
            if not self.log.winfo_manager():
                self._toggle_log()

    def _log(self, msg):
        """Thread-safe log append."""
        self.root.after(0, self.log.append, msg)

    def _copy_command(self):
        """Copy the last FFmpeg command to clipboard."""
        cmd = self._cmd_holder[0]
        if cmd:
            self.root.clipboard_clear()
            self.root.clipboard_append(cmd)
            self.root.update()
            # Brief visual feedback
            self.btn_copy_cmd.config(text="✅  Copied!")
            self.root.after(1500, lambda: self.btn_copy_cmd.config(text="📋  Copy Command"))
        else:
            messagebox.showinfo("No Command", "No FFmpeg command has been generated yet.\nProcess a file first.")

    def _enable_copy_button(self):
        """Enable the copy command button (called when a command is logged)."""
        self.btn_copy_cmd.state(["!disabled"])

    # ---- Audio Processing ----
    def _run_audio(self):
        files = self.audio_files if getattr(self, "audio_files", None) else [self.current_file]
        total_files = len(files)
        completed = skipped = failed = 0
        for idx, file_path in enumerate(files):
            if self._cancelled:
                self.root.after(0, self._finish, False, "Cancelled")
                return
            if self.jobs and self.jobs[idx]["state"] == "Skipped":
                skipped += 1
                continue
            if self.jobs:
                self.active_job_index = idx
                self._mark_job(idx, "Running")
            try:
                # Probe file for duration and streams
                info = probe_mkv(file_path)
                streams = info["streams"]
                audio_streams = [s for s in streams if s["codec_type"] == "audio"]
                subtitle_streams = [s for s in streams if s["codec_type"] == "subtitle"]
                try:
                    total = float(info["format"]["duration"])
                except (KeyError, ValueError, TypeError):
                    total = None

                choice = self.run_options["audio_action"]
                if choice in ("5", "7"):
                    idx_track = self.run_options["audio_track"]
                    if idx_track < 0 or idx_track >= len(audio_streams):
                        self.root.after(0, self._finish, False,
                                        "Please select an audio track.")
                        return
                    audio_choice = {"mode": "convert_one" if choice == "7" else "keep_one",
                                    "track_idx": idx_track}
                else:
                    audio_choice = choice

                # Warn if no DTS or TrueHD for actions that target them
                if choice in ("1", "2", "3", "4", "6"):
                    has_convert = any(("dts" in s["codec_name"] or s["codec_name"] in ("truehd", "flac", "opus")) for s in audio_streams)
                    if not has_convert:
                        self._log(f"[{idx+1}/{total_files}] ⚠ No DTS, TrueHD, FLAC, or OPUS audio tracks found — nothing to convert.\n")
                        skipped += 1
                        if self.jobs:
                            self._mark_job(idx, "Skipped", "No supported audio tracks")
                        continue

                audio_plan = plan_audio_streams(audio_streams, audio_choice)
                if not audio_plan:
                    self._log(f"[{idx+1}/{total_files}] ⚠ Resulting plan has no audio tracks. Skipping.\n")
                    skipped += 1
                    if self.jobs:
                        self._mark_job(idx, "Skipped", "No audio tracks in output")
                    continue

                out = Path(file_path).with_name(Path(file_path).stem + ".fixed.mkv")
                cmd = build_audio_command(file_path, out, audio_plan, subtitle_streams)

                dry = self.run_options["dry"]
                self.root.after(0, self.status_var.set,
                                f"Processing file {idx+1} of {total_files}: {Path(file_path).name}")
                self._log(f"\n=== [{idx+1}/{total_files}] Processing: {Path(file_path).name} ===\n")
                run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                           progress_callback=self._progress,
                           total_seconds=total,
                           proc_holder=self._proc_holder,
                           command_holder=self._cmd_holder)

                if self._cancelled:
                    self.root.after(0, self._finish, False, "Cancelled")
                    return

                suffix = " (dry run)" if dry else ""
                # Size comparison
                if not dry:
                    size_info = size_diff_str(file_path, str(out))
                    if size_info:
                        self._log(f"{size_info}\n")
                self._log(f"[{idx+1}/{total_files}] Audio processing complete!{suffix}\n")
                self._log(f"Output: {out}\n")
                completed += 1
                if self.jobs:
                    self._mark_job(idx, "Previewed" if dry else "Completed")
            except subprocess.CalledProcessError:
                if self._cancelled:
                    self.root.after(0, self._finish, False, "Cancelled")
                    return
                else:
                    self._log(f"[{idx+1}/{total_files}] FFmpeg exited with an error. Check the log.\n")
                    failed += 1
                    if self.jobs:
                        self._mark_job(idx, "Failed", "FFmpeg error")
            except Exception as e:
                self._log(f"[{idx+1}/{total_files}] Error: {e}\n")
                failed += 1
                if self.jobs:
                    self._mark_job(idx, "Failed", str(e))
        # All done
        self.root.after(0, self._finish, not failed and bool(completed),
                f"Audio: {completed} completed, {skipped} skipped, {failed} failed.")

    # ---- Subtitle Processing ----
    def _run_subtitle(self):
        files = self.subtitle_files if getattr(self, "subtitle_files", None) else [self.current_file]
        action = self.run_options["subtitle_action"]
        total_files = len(files)

        for idx, file_path in enumerate(files):
            if self._cancelled:
                self.root.after(0, self._finish, False, "Cancelled")
                return
            if self.jobs[idx]["state"] == "Skipped":
                continue
            self.active_job_index = idx
            self._mark_job(idx, "Running")
            try:
                info = probe_mkv(file_path)
                sub_streams = [s for s in info["streams"]
                               if s["codec_type"] == "subtitle"]

                if not sub_streams and action != "remove_all":
                    self._log(f"[{idx+1}/{total_files}] ⚠ No subtitle streams found — skipping.\n")
                    self._mark_job(idx, "Skipped", "No subtitle tracks")
                    continue

                try:
                    total = float(info["format"]["duration"])
                except (KeyError, ValueError, TypeError):
                    total = None

                self.root.after(0, self.status_var.set,
                                f"Processing file {idx+1} of {total_files}: {Path(file_path).name}")
                self._log(
                    f"\n=== [{idx+1}/{total_files}] Processing: {Path(file_path).name} ===\n")

                dry = self.run_options["dry"]

                if action == "extract":
                    commands = build_subtitle_extract_commands(file_path, sub_streams)
                    for i, (cmd, out_file) in enumerate(commands):
                        self._log(f"  Extracting track {i} → {out_file.name}\n")
                        run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                                   proc_holder=self._proc_holder,
                                   command_holder=self._cmd_holder)
                        if self._cancelled:
                            self.root.after(0, self._finish, False, "Cancelled")
                            return
                        # Size comparison for extracted file
                        if not dry:
                            size_info = size_diff_str(file_path, str(out_file))
                            if size_info:
                                self._log(f"{size_info}\n")
                    suffix = f" — {len(commands)} file(s)" if not dry else " (dry run)"
                    self._log(f"[{idx+1}/{total_files}] Extraction complete!{suffix}\n")

                elif action == "remove_all":
                    out = Path(file_path).with_name(Path(file_path).stem + ".nosubs.mkv")
                    cmd = build_subtitle_remove_command(file_path, out)
                    run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                               progress_callback=self._progress,
                               total_seconds=total,
                               proc_holder=self._proc_holder,
                               command_holder=self._cmd_holder)
                    if self._cancelled:
                        self.root.after(0, self._finish, False, "Cancelled")
                        return
                    suffix = " (dry run)" if dry else ""
                    if not dry:
                        size_info = size_diff_str(file_path, str(out))
                        if size_info:
                            self._log(f"{size_info}\n")
                    self._log(f"[{idx+1}/{total_files}] Done!{suffix}\n")
                    if not dry:
                        self._log(f"Output: {out}\n")

                elif action == "burn":
                    selected_idx = self.run_options["subtitle_burn_track"]
                    if selected_idx < 0 or selected_idx >= len(sub_streams):
                        self.root.after(0, self._finish, False,
                                        "Please select a subtitle track to burn.")
                        return
                    video_streams = [s for s in info["streams"]
                                     if s["codec_type"] == "video"]
                    if not video_streams:
                        self.root.after(0, self._finish, False,
                                        "No video stream found in this file.")
                        return
                    try:
                        crf = max(0, min(51, int(self.run_options["subtitle_crf"])))
                    except ValueError:
                        crf = 15
                    vs = video_streams[0]
                    has_dv = any("dovi" in sd.get("side_data_type", "").lower()
                                 for sd in vs.get("side_data_list", []))
                    if has_dv:
                        self._log(f"[{idx+1}/{total_files}] ⚠ Dolby Vision RPU detected — "
                                  f"it will NOT be preserved during re-encode.\n")
                    sub_codec = sub_streams[selected_idx]["codec_name"]
                    out = Path(file_path).with_name(
                        Path(file_path).stem + ".burned.mkv")
                    cmd = build_subtitle_burn_command(
                        file_path, out, selected_idx, sub_codec, vs, crf)
                    run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                               progress_callback=self._progress,
                               total_seconds=total,
                               proc_holder=self._proc_holder,
                               command_holder=self._cmd_holder)
                    if self._cancelled:
                        self.root.after(0, self._finish, False, "Cancelled")
                        return
                    suffix = " (dry run)" if dry else ""
                    if not dry:
                        size_info = size_diff_str(file_path, str(out))
                        if size_info:
                            self._log(f"{size_info}\n")
                    self._log(f"[{idx+1}/{total_files}] Burn complete!{suffix}\n")
                    if not dry:
                        self._log(f"Output: {out}\n")

                else:
                    selected_idx = None
                    if action == "keep_one":
                        selected_idx = self.run_options["subtitle_track"]
                        if selected_idx < 0 or selected_idx >= len(sub_streams):
                            self.root.after(0, self._finish, False,
                                            "Please select a subtitle track to keep.")
                            return

                    if action == "ass_to_srt":
                        if not any(s["codec_name"] in _ASS_CODECS for s in sub_streams):
                            self._log(f"[{idx+1}/{total_files}] ⚠ No ASS/SSA tracks found — nothing to convert.\n")
                            self._mark_job(idx, "Skipped", "No ASS/SSA subtitles")
                            continue
                    elif action == "text_to_srt":
                        if not any(s["codec_name"] in _TEXT_CODECS for s in sub_streams):
                            self._log(f"[{idx+1}/{total_files}] ⚠ No text-based subtitle tracks found — nothing to convert.\n")
                            self._mark_job(idx, "Skipped", "No text subtitles")
                            continue

                    plan = plan_subtitle_streams(sub_streams, action, selected_idx)
                    if not plan:
                        self._log(f"[{idx+1}/{total_files}] ⚠ Resulting subtitle plan is empty — skipping.\n")
                        self._mark_job(idx, "Skipped", "No subtitles in output")
                        continue

                    out = Path(file_path).with_name(Path(file_path).stem + ".subsfix.mkv")
                    cmd = build_subtitle_command(file_path, out, plan)
                    run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                               progress_callback=self._progress,
                               total_seconds=total,
                               proc_holder=self._proc_holder,
                               command_holder=self._cmd_holder)
                    if self._cancelled:
                        self.root.after(0, self._finish, False, "Cancelled")
                        return
                    suffix = " (dry run)" if dry else f"\nOutput: {out}"
                    self._log(f"[{idx+1}/{total_files}] Done!{suffix}\n")

                self._mark_job(idx, "Previewed" if dry else "Completed")

            except subprocess.CalledProcessError:
                if self._cancelled:
                    self.root.after(0, self._finish, False, "Cancelled")
                    return
                else:
                    self._log(f"[{idx+1}/{total_files}] FFmpeg exited with an error. Check the log.\n")
                    self._mark_job(idx, "Failed", "FFmpeg error")
            except Exception as e:
                self._log(f"[{idx+1}/{total_files}] Error: {e}\n")
                self._mark_job(idx, "Failed", str(e))

        self.root.after(0, self._finish, True,
                        f"Subtitle processing complete! {total_files} file(s) processed.")

    # ---- Combined Processing ----
    def _run_combined(self):
        files = self.combined_files if getattr(self, "combined_files", None) else [self.current_file]
        total_files = len(files)
        audio_choice = self.run_options["combined_audio_action"]
        sub_action = self.run_options["combined_subtitle_action"]

        for idx, file_path in enumerate(files):
            if self._cancelled:
                self.root.after(0, self._finish, False, "Cancelled")
                return
            if self.jobs[idx]["state"] == "Skipped":
                continue
            self.active_job_index = idx
            self._mark_job(idx, "Running")
            try:
                info = probe_mkv(file_path)
                streams = info["streams"]
                audio_streams = [s for s in streams if s["codec_type"] == "audio"]
                sub_streams = [s for s in streams if s["codec_type"] == "subtitle"]
                try:
                    total = float(info["format"]["duration"])
                except (KeyError, ValueError, TypeError):
                    total = None

                # ── Audio plan ──────────────────────────────────────────
                if audio_choice in ("5", "7"):
                    a_idx = self.run_options["combined_audio_track"]
                    if a_idx < 0 or a_idx >= len(audio_streams):
                        self.root.after(0, self._finish, False,
                                        "Please select an audio track.")
                        return
                    audio_plan_choice = {"mode": "convert_one" if audio_choice == "7" else "keep_one",
                                         "track_idx": a_idx}
                else:
                    audio_plan_choice = audio_choice

                if audio_choice in ("1", "2", "3", "4", "6"):
                    has_convert = any(
                        ("dts" in s["codec_name"] or s["codec_name"] in ("truehd", "flac", "opus"))
                        for s in audio_streams
                    )
                    if not has_convert:
                        self._log(f"[{idx+1}/{total_files}] ⚠ No DTS, TrueHD, FLAC, or OPUS audio tracks found.\n")

                audio_plan = plan_audio_streams(audio_streams, audio_plan_choice)
                if not audio_plan:
                    self._log(f"[{idx+1}/{total_files}] ⚠ Audio plan is empty — skipping.\n")
                    self._mark_job(idx, "Skipped", "No audio tracks in output")
                    continue

                # ── Subtitle plan ───────────────────────────────────────
                burn_sub = False
                if sub_action == "copy":
                    subtitle_plan = None
                elif sub_action == "remove_all":
                    subtitle_plan = []
                elif sub_action == "burn":
                    burn_sub = True
                    subtitle_plan = None
                elif sub_action == "keep_one":
                    s_idx = self.run_options["combined_subtitle_track"]
                    if s_idx < 0 or s_idx >= len(sub_streams):
                        self.root.after(0, self._finish, False,
                                        "Please select a subtitle track to keep.")
                        return
                    subtitle_plan = plan_subtitle_streams(sub_streams, sub_action, s_idx)
                else:
                    subtitle_plan = plan_subtitle_streams(sub_streams, sub_action)

                out = Path(file_path).with_name(Path(file_path).stem + ".av.mkv")
                if burn_sub:
                    s_idx = self.run_options["combined_burn_track"]
                    if s_idx < 0 or s_idx >= len(sub_streams):
                        self.root.after(0, self._finish, False,
                                        "Please select a subtitle track to burn.")
                        return
                    video_streams = [s for s in info["streams"]
                                     if s["codec_type"] == "video"]
                    if not video_streams:
                        self.root.after(0, self._finish, False,
                                        "No video stream found in this file.")
                        return
                    try:
                        crf = max(0, min(51, int(self.run_options["combined_crf"])))
                    except ValueError:
                        crf = 15
                    vs = video_streams[0]
                    has_dv = any("dovi" in sd.get("side_data_type", "").lower()
                                 for sd in vs.get("side_data_list", []))
                    if has_dv:
                        self._log(f"[{idx+1}/{total_files}] ⚠ Dolby Vision RPU detected — "
                                  f"it will NOT be preserved during re-encode.\n")
                    sub_codec = sub_streams[s_idx]["codec_name"]
                    out = Path(file_path).with_name(
                        Path(file_path).stem + ".av.burned.mkv")
                    cmd = build_combined_burn_command(
                        file_path, out, audio_plan, s_idx, sub_codec, vs, crf)
                else:
                    cmd = build_combined_command(file_path, out, audio_plan, subtitle_plan)

                dry = self.run_options["dry"]
                self.root.after(0, self.status_var.set,
                                f"Processing file {idx+1} of {total_files}: {Path(file_path).name}")
                self._log(
                    f"\n=== [{idx+1}/{total_files}] Processing: {Path(file_path).name} ===\n")
                run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                           progress_callback=self._progress,
                           total_seconds=total,
                           proc_holder=self._proc_holder,
                           command_holder=self._cmd_holder)

                if self._cancelled:
                    self.root.after(0, self._finish, False, "Cancelled")
                    return

                suffix = " (dry run)" if dry else f"\nOutput: {out}"
                self._log(f"[{idx+1}/{total_files}] Combined processing complete!{suffix}\n")
                self._mark_job(idx, "Previewed" if dry else "Completed")

            except subprocess.CalledProcessError:
                if self._cancelled:
                    self.root.after(0, self._finish, False, "Cancelled")
                    return
                else:
                    self._log(f"[{idx+1}/{total_files}] FFmpeg exited with an error. Check the log.\n")
                    self._mark_job(idx, "Failed", "FFmpeg error")
            except Exception as e:
                self._log(f"[{idx+1}/{total_files}] Error: {e}\n")
                self._mark_job(idx, "Failed", str(e))

        self.root.after(0, self._finish, True,
                        f"Combined processing complete! {total_files} file(s) processed.")

    # ---- Crop Processing ----
    def _run_crop(self):
        self.active_job_index = 0
        self._mark_job(0, "Running")
        try:
            start = self.run_options["crop_start"]
            end = self.run_options["crop_end"]

            if not start or not end:
                self.root.after(0, self._finish, False,
                                "Please enter both start and end times.")
                return

            s_sec = parse_time_to_seconds(start)
            e_sec = parse_time_to_seconds(end)
            if s_sec is None or e_sec is None:
                self.root.after(0, self._finish, False,
                                "Invalid time format. Use HH:MM:SS, MM:SS, or seconds.")
                return
            if e_sec <= s_sec:
                self.root.after(0, self._finish, False,
                                "End time must be after start time.")
                return

            selected = self.run_options["crop_streams"]
            if not selected:
                self.root.after(0, self._finish, False,
                                "Select at least one stream to include.")
                return

            safe_start = start.replace(":", "-")
            safe_end = end.replace(":", "-")
            out = self.current_file.with_name(
                self.current_file.stem + f".crop_{safe_start}_{safe_end}.mkv")

            cmd = build_crop_command(self.current_file, out, start, end, selected)

            dry = self.run_options["dry"]
            # For crop, the progress total is the segment length, not full file
            segment_total = e_sec - s_sec
            run_ffmpeg(cmd, log_callback=self._log, dry_run=dry,
                       progress_callback=self._progress,
                       total_seconds=segment_total,
                       proc_holder=self._proc_holder,
                       command_holder=self._cmd_holder)

            if self._cancelled:
                self.root.after(0, self._finish, False, "Cancelled")
                return

            suffix = " (dry run)" if dry else f"\nOutput: {out}"
            self._mark_job(0, "Previewed" if dry else "Completed")
            self.root.after(0, self._finish, True, f"Crop complete!{suffix}")

        except subprocess.CalledProcessError:
            if self._cancelled:
                self.root.after(0, self._finish, False, "Cancelled")
            else:
                self._mark_job(0, "Failed", "FFmpeg error")
                self.root.after(0, self._finish, False, "FFmpeg exited with an error. Check the log.")
        except Exception as e:
            self._mark_job(0, "Failed", str(e))
            self.root.after(0, self._finish, False, str(e))

    # -------- Run --------
    def run(self):
        self.root.mainloop()


# ═══════════════════════════════════════════════════════════
# CLI helpers (kept for backward compat)
# ═══════════════════════════════════════════════════════════

def cli_audio(args):
    mkv = Path(args.mkv)
    if not mkv.exists():
        print("❌ File not found"); sys.exit(1)

    info = probe_mkv(mkv)
    streams = info["streams"]
    audio_streams = [s for s in streams if s["codec_type"] == "audio"]
    subtitle_streams = [s for s in streams if s["codec_type"] == "subtitle"]

    print("\n🎧 Audio Tracks:")
    for i, s in enumerate(audio_streams):
        dflt = "DEFAULT" if s.get("disposition", {}).get("default") else ""
        codec = s["codec_name"].upper()
        ch = s.get("channels", "?")
        print(f"  [{i}] {codec:10} {ch}ch {dflt}")

    if not any(("dts" in s["codec_name"] or s["codec_name"] in ("truehd", "flac", "opus")) for s in audio_streams):
        print("\n✅ No DTS, TrueHD, FLAC, or OPUS audio found."); sys.exit(0)

    print("\n⚠ DTS / TrueHD / FLAC / OPUS detected — choose action:")
    print("  1) Add EAC3 (keep DTS-HD MA / TrueHD / FLAC / OPUS)")
    print("  2) Replace DTS-HD MA / TrueHD / FLAC / OPUS with EAC3")
    print("  3) Add EAC3 and make it DEFAULT")
    print("  4) Remove DTS, TrueHD, FLAC, and OPUS track(s)")
    print("  5) Keep only selected audio track")
    print("  6) Replace DTS/TrueHD/FLAC/OPUS with EAC3 only (remove others)")
    print("  0) Exit")
    choice = input("> ").strip()
    if choice == "0": sys.exit(0)
    if choice not in ("1","2","3","4","5","6"):
        print("❌ Invalid choice"); sys.exit(1)

    if choice == "5":
        print("\nAvailable audio tracks:")
        for i, s in enumerate(audio_streams):
            print(f"  [{i}] {s['codec_name'].upper()} {s.get('channels','?')}ch "
                  f"{get_language(s)} {get_title(s)}")
        idx = int(input("Track index to keep: ").strip())
        audio_choice = {"mode": "keep_one", "track_idx": idx}
    else:
        audio_choice = choice

    out = mkv.with_name(mkv.stem + ".fixed.mkv")
    plan = plan_audio_streams(audio_streams, audio_choice)
    cmd = build_audio_command(mkv, out, plan, subtitle_streams)
    run_ffmpeg(cmd, log_callback=print, dry_run=args.dry_run)
    print(f"\n✅ Done  →  {out}" if not args.dry_run else "\n✅ Dry run complete.")


def cli_crop(args):
    mkv = Path(args.mkv)
    if not mkv.exists():
        print("❌ File not found"); sys.exit(1)
    safe = lambda t: t.replace(":", "-")
    out = mkv.with_name(mkv.stem + f".crop_{safe(args.start)}_{safe(args.end)}.mkv")
    cmd = build_crop_command(mkv, out, args.start, args.end)
    run_ffmpeg(cmd, log_callback=print, dry_run=args.dry_run)
    print(f"\n✅ Done  →  {out}" if not args.dry_run else "\n✅ Dry run complete.")


# ═══════════════════════════════════════════════════════════
# Entry Point
# ═══════════════════════════════════════════════════════════

def main():
    if len(sys.argv) == 1:
        # No arguments → launch GUI
        app = MKVToolkitApp()
        app.run()
        return

    parser = argparse.ArgumentParser(
        description="MKV Toolkit — Audio Fixer + Crop Tool"
    )
    sub = parser.add_subparsers(dest="command")

    # audio sub-command
    a = sub.add_parser("audio", help="Fix audio tracks in an MKV file")
    a.add_argument("mkv", help="Path to MKV file")
    a.add_argument("-n", "--dry-run", action="store_true")

    # crop sub-command
    c = sub.add_parser("crop", help="Crop (trim) an MKV file by time range")
    c.add_argument("mkv", help="Path to MKV file")
    c.add_argument("start", help="Start time (HH:MM:SS)")
    c.add_argument("end", help="End time (HH:MM:SS)")
    c.add_argument("-n", "--dry-run", action="store_true")

    args = parser.parse_args()

    if args.command == "audio":
        cli_audio(args)
    elif args.command == "crop":
        cli_crop(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
