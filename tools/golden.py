"""Build the golden data by calling the Python original.

Run:  python tools/golden.py [--write]
It imports reference/mkvtoolkit.py without a window, calls its functions on
fixed fixtures, and writes media/golden_data_tests.blood.  Nothing here reads
the owner's files, .mkvtoolkit_config.json, the clock or the current folder.
"""
import copy
import dis
import inspect
import io
import json
import math
import os
import pathlib
import subprocess
import sys
import types
from contextlib import contextmanager, nullcontext, redirect_stderr, redirect_stdout

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True

ROOT = pathlib.Path(__file__).resolve().parent.parent
ORIGINAL = ROOT / "reference" / "mkvtoolkit.py"
OUT = ROOT / "media" / "golden_data_tests.blood"

# py:37-38
FFMPEG = r"E:\DoVi Scripts\tools\ffmpeg.exe"
FFPROBE = r"E:\DoVi Scripts\tools\ffprobe.exe"

_spec = __import__("importlib.util").util.spec_from_file_location("orig", ORIGINAL)
o = __import__("importlib.util").util.module_from_spec(_spec)
_spec.loader.exec_module(o)
# Importing the original read .mkvtoolkit_config.json if one was beside it.
# Golden data must not depend on that.
o.FFMPEG = FFMPEG
o.FFPROBE = FFPROBE
assert o._DEFAULT_FFMPEG == FFMPEG and o._DEFAULT_FFPROBE == FFPROBE

MISSING = object()


def st(index, kind, codec=MISSING, **kw):
    """One ffprobe stream.  MISSING omits codec_name (D11 fixtures)."""
    d = {"index": index, "codec_type": kind}
    if codec is not MISSING:
        d["codec_name"] = codec
    for k, v in kw.items():
        if v is not MISSING:
            d[k] = v
    return d


def probe(streams, duration=MISSING, size=MISSING, fmt_extra=None):
    fmt = {}
    if duration is not MISSING:
        fmt["duration"] = duration
    if size is not MISSING:
        fmt["size"] = size
    if fmt_extra:
        fmt.update(fmt_extra)
    return {"streams": streams, "format": fmt}


def tags(language=MISSING, title=MISSING):
    d = {}
    if language is not MISSING:
        d["language"] = language
    if title is not MISSING:
        d["title"] = title
    return d


def video(index=0, codec="hevc", width=1920, height=1080, **kw):
    kw.setdefault("pix_fmt", "yuv420p")
    return st(index, "video", codec, width=width, height=height, **kw)


def audio(index, codec, channels=6, language="eng", title=MISSING, **kw):
    t = tags()
    if language is not MISSING:
        t["language"] = language
    if title is not MISSING:
        t["title"] = title
    return st(index, "audio", codec, channels=channels, tags=t, **kw)


def sub(index, codec, language="eng", title=MISSING, **kw):
    t = tags()
    if language is not MISSING:
        t["language"] = language
    if title is not MISSING:
        t["title"] = title
    return st(index, "subtitle", codec, tags=t, **kw)


def mastering(red_x="13250/50000", red_y="34500/50000",
              green_x="26500/50000", green_y="69000/50000",
              blue_x="7500/50000", blue_y="3000/50000",
              white_point_x="15635/50000", white_point_y="16450/50000",
              max_luminance="10000000/10000", min_luminance="1/10000"):
    return {
        "side_data_type": "Mastering display metadata",
        "red_x": red_x, "red_y": red_y,
        "green_x": green_x, "green_y": green_y,
        "blue_x": blue_x, "blue_y": blue_y,
        "white_point_x": white_point_x, "white_point_y": white_point_y,
        "max_luminance": max_luminance, "min_luminance": min_luminance,
    }


def cll(max_content=1000, max_average=400):
    return {
        "side_data_type": "Content light level metadata",
        "max_content": max_content,
        "max_average": max_average,
    }


def dovi():
    return {
        "side_data_type": "DOVI configuration record",
        "dv_profile": 8,
        "dv_level": 6,
        "rpu_present_flag": 0,
        "el_present_flag": 0,
        "bl_present_flag": 0,
    }


# ---- The probe fixtures.  Every branch of M1-M8 has one or more. ----
FIXTURES = {}

FIXTURES["empty"] = probe([], duration=MISSING, size=MISSING)

FIXTURES["no_audio"] = probe([
    video(0, "hevc"),
    sub(1, "ass", "eng", "Signs"),
], duration="60.0", size="123456")

FIXTURES["no_video"] = probe([
    audio(0, "ac3", 6, "eng", "Main"),
    sub(1, "subrip", "eng"),
], duration="75.5", size="654321")

FIXTURES["no_subs"] = probe([
    video(0, "h264"),
    audio(1, "aac", 2, "eng"),
], duration="90.25", size="777")

FIXTURES["subs_only"] = probe([
    sub(0, "ass", "eng", "Opening"),
    sub(1, "hdmv_pgs_subtitle", "jpn", "Kanji"),
], duration="42.0", size="111")

FIXTURES["mixed_basic"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc"),
    audio(1, "dts", 6, "eng", "DTS-HD MA 5.1"),
    audio(2, "truehd", 8, "eng", "TrueHD Atmos"),
    audio(3, "ac3", 6, "eng", MISSING),
    sub(4, "ass", "jpn", "  Signs & Songs  "),
], duration="3725.5", size="123456789")

FIXTURES["convert_all"] = probe([
    video(0, "h264"),
    audio(1, "dts", 6, "eng", "DTS 5.1", disposition={"default": 1}),
    audio(2, "truehd", 8, "eng", "Atmos"),
    audio(3, "flac", 2, "jpn", "Stereo"),
    audio(4, "opus", 2, "eng", MISSING),
], duration="120.0", size="5000")

FIXTURES["all_non_convert"] = probe([
    video(0, "h264"),
    audio(1, "ac3", 6, "eng", "AC3"),
    audio(2, "eac3", 6, "eng", "DD+"),
    audio(3, "aac", 2, "eng", "AAC"),
    sub(4, "subrip", "eng"),
], duration="180.0", size="9000")

FIXTURES["audio_only_convertible"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le"),
    audio(1, "truehd", 8, "eng", "TrueHD 7.1"),
], duration="60.0", size="100")

FIXTURES["audio_7_1"] = probe([
    video(0, "hevc", 3840, 2160),
    audio(1, "dts", 8, "eng", "DTS-HD MA 7.1"),
    audio(2, "truehd", 8, "eng", "TrueHD 7.1"),
    audio(3, "dts_hd_ma", 6, "eng", "dts extra"),
], duration="300.0", size="222")

FIXTURES["audio_channels"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 1, "eng", "Mono"),
    audio(2, "ac3", 2, "eng", "Stereo"),
    audio(3, "ac3", 3, "eng", "Three"),
    audio(4, "ac3", 4, "eng", "Four"),
    audio(5, "ac3", 5, "eng", "Five"),
    audio(6, "ac3", 6, "eng", "FiveOne"),
    audio(7, "ac3", 7, "eng", "Seven"),
    audio(8, "ac3", 8, "eng", "SevenOne"),
    audio(9, "ac3", 0, "eng", "Zero"),
    audio(10, "ac3", MISSING, "eng", "Missing"),
    audio(11, "ac3", None, "eng", "Null"),
], duration="10.0", size="333")

FIXTURES["languages_titles"] = probe([
    video(0, "hevc"),
    st(1, "audio", "dts", channels=6),
    audio(2, "dts", 6, "", "  DTS-HD MA 5.1  "),
    audio(3, "truehd", 8, "jpn", "He said \"hi\" $HOME «テスト»"),
    audio(4, "flac", 2, "eng", "Director's commentary"),
    audio(5, "opus", 2, "und", "Comment track"),
    audio(6, "ac3", 2, "eng", "AC3"),
    audio(7, "truehd", 8, "eng", "TrueHD Atmos"),
    sub(8, "ass", "und", "  «日本語» $x  "),
    sub(9, "subrip", "", "Quote \" ' [,] ;"),
], duration="500.0", size="4444")

FIXTURES["subtitle_codecs"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "ass", "eng", "ASS"),
    sub(3, "ssa", "jpn", "SSA"),
    sub(4, "subrip", "eng", "SRT"),
    sub(5, "srt", "jpn", MISSING),
    sub(6, "webvtt", "eng", "VTT"),
    sub(7, "mov_text", "eng", "Mov"),
    sub(8, "text", "eng", "Text"),
    sub(9, "hdmv_pgs_subtitle", "jpn", "PGS"),
    sub(10, "dvb_subtitle", "eng", "DVB"),
    sub(11, "dvd_subtitle", "eng", "DVD"),
    sub(12, "unknown_sub", "und", "Odd"),
    sub(13, "ass", "und", MISSING),
], duration="240.0", size="55555")

FIXTURES["subtitle_ass_only"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
    sub(2, "ass", "eng", "Dialogue"),
    sub(3, "ssa", "jpn", "Signs"),
], duration="100.0", size="666")

FIXTURES["subtitle_text_only"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "subrip", "eng", "English"),
    sub(3, "webvtt", "jpn", "Japanese"),
    sub(4, "mov_text", "eng", "Mov"),
    sub(5, "text", "eng", "Plain"),
], duration="100.0", size="667")

FIXTURES["subtitle_image_only"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "hdmv_pgs_subtitle", "jpn", "PGS"),
    sub(3, "dvb_subtitle", "eng", "DVB"),
    sub(4, "dvd_subtitle", "eng", "DVD"),
    sub(5, "unknown_sub", "und", "Odd"),
], duration="100.0", size="668")

FIXTURES["subtitle_none"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
], duration="100.0", size="669")

FIXTURES["hdr10_mastering"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[mastering(), cll()]),
    audio(1, "truehd", 8, "eng", "TrueHD Atmos"),
    sub(2, "ass", "eng", "English"),
], duration="120.0", size="700")

FIXTURES["hdr10_no_mastering"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc"),
    audio(1, "dts", 6, "eng", "DTS"),
    sub(2, "subrip", "eng"),
], duration="60.0", size="701")

FIXTURES["hdr10_fractions"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[
              mastering(
                  red_x="26345/50000", red_y="17000/50000",
                  green_x="13250/50000", green_y="34500/50000",
                  blue_x="7500/50000", blue_y="3000/50000",
                  white_point_x="15635/50000", white_point_y="16450/50000",
                  max_luminance="10000000/10000", min_luminance="1/10000"),
              cll("1000", "400")]),
    audio(1, "ac3", 6, "eng"),
], duration="60.0", size="702")

FIXTURES["hdr10_numbers"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[
              mastering(red_x=0.708, red_y=0.292,
                        green_x=0.17, green_y=0.797,
                        blue_x=0.131, blue_y=0.046,
                        white_point_x=0.3127, white_point_y=0.329,
                        max_luminance=1000, min_luminance=0.0001),
              cll(1000, 400)]),
    audio(1, "flac", 2, "eng"),
    sub(2, "subrip", "eng"),
], duration="60.0", size="703")

FIXTURES["hdr10_missing"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[
              {"side_data_type": "Mastering display metadata",
               "red_x": "1/2", "red_y": "1/2", "green_x": "1/2"},
              cll(0, 0)]),
    audio(1, "ac3", 6, "eng"),
], duration="60.0", size="704")

FIXTURES["hdr10_broken"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[
              mastering(red_x="abc", red_y="", green_x="1/2/3",
                        max_luminance="x", min_luminance=None),
              {"side_data_type": "Content light level metadata",
               "max_content": "notint", "max_average": 1},
          ]),
    audio(1, "opus", 2, "eng"),
    sub(2, "ass", "jpn"),
], duration="60.0", size="705")

FIXTURES["hdr10_zero_denom"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[
              mastering(red_x="1/0", red_y="2/0"),
              cll(500, 200)]),
    audio(1, "ac3", 6, "eng"),
], duration="60.0", size="706")

FIXTURES["hdr10_no_side_data"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc"),
    audio(1, "dts", 6, "eng"),
], duration="60.0", size="707")

FIXTURES["hdr_hlg"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="arib-std-b67", color_primaries="bt2020",
          color_space="bt2020nc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "subrip", "eng"),
], duration="60.0", size="708")

FIXTURES["hdr_unknown_values"] = probe([
    video(0, "hevc", 1920, 1080, pix_fmt="yuv420p",
          color_transfer="unknown", color_primaries="unspecified",
          color_space="reserved"),
    audio(1, "ac3", 6, "eng"),
], duration="60.0", size="709")

FIXTURES["hdr_partial_values"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt709",
          color_space="bt2020nc"),
    audio(1, "ac3", 6, "eng"),
], duration="60.0", size="710")

FIXTURES["dovi_hdr10"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc",
          side_data_list=[dovi(), mastering(), cll()]),
    audio(1, "truehd", 8, "eng", "TrueHD Atmos"),
    sub(2, "ass", "eng", "English"),
], duration="120.0", size="711")

FIXTURES["sdr_8bit"] = probe([
    video(0, "hevc", 1920, 1080, pix_fmt="yuv420p",
          color_transfer="bt709", color_primaries="bt709",
          color_space="bt709"),
    audio(1, "dts", 6, "eng", "DTS"),
    sub(2, "ass", "eng", "English"),
], duration="5.0", size="712")

FIXTURES["dovi_no_hdr"] = probe([
    video(0, "hevc", 1920, 1080, pix_fmt="yuv420p",
          color_transfer="bt709", color_primaries="bt709",
          color_space="bt709", side_data_list=[dovi()]),
    audio(1, "ac3", 6, "eng"),
    sub(2, "subrip", "eng"),
], duration="30.0", size="713")

FIXTURES["dovi_clean"] = probe([
    video(0, "hevc", 3840, 2160, pix_fmt="yuv420p10le",
          color_transfer="smpte2084", color_primaries="bt2020",
          color_space="bt2020nc", side_data_list=[dovi()]),
    audio(1, "truehd", 8, "eng", "TrueHD Atmos"),
    sub(2, "ass", "eng", "English"),
], duration="120.0", size="716")

FIXTURES["missing_codec"] = probe([
    video(0, "hevc"),
    st(1, "audio", MISSING, channels=6, tags=tags("eng", "Mystery audio")),
    st(2, "subtitle", MISSING, tags=tags("eng", "Mystery sub")),
], duration="30.0", size="714")

FIXTURES["null_codec"] = probe([
    video(0, "hevc"),
    st(1, "audio", None, channels=2, tags=tags("eng", "Null audio")),
    st(2, "subtitle", None, tags=tags("eng", "Null sub")),
], duration="30.0", size="715")

FIXTURES["missing_audio_codec"] = probe([
    video(0, "hevc"),
    st(1, "audio", MISSING, channels=2, tags=tags("eng", "Missing audio")),
    sub(2, "subrip", "eng", "Normal sub"),
], duration="30.0", size="719")

FIXTURES["missing_subtitle_codec"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng", "Normal audio"),
    st(2, "subtitle", MISSING, tags=tags("eng", "Missing sub")),
], duration="30.0", size="720")

FIXTURES["mixed_subtitle_codec"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng", "DTS"),
    st(2, "subtitle", MISSING, tags=tags("eng", "Missing first")),
    sub(3, "subrip", "jpn", "Kept second"),
], duration="30.0", size="721")

FIXTURES["mixed_subtitle_codec_last"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng", "DTS"),
    sub(2, "ass", "eng", "First kept"),
    st(3, "subtitle", MISSING, tags=tags("eng", "Missing second")),
], duration="30.0", size="722")

FIXTURES["sub_duration_missing"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "ass", "eng", "Signs"),
], duration=MISSING, size="723")

FIXTURES["sub_duration_nonnumeric"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng"),
    sub(2, "ass", "eng", "Signs"),
], duration="abc", size="724")

FIXTURES["mixed_missing_codec"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng", "DTS 5.1"),
    st(2, "audio", MISSING, channels=6, tags=tags("eng", "Mystery audio")),
    st(3, "subtitle", MISSING, tags=tags("eng", "Mystery sub")),
], duration="30.0", size="717")

FIXTURES["mixed_null_codec"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng", "DTS 5.1"),
    st(2, "audio", None, channels=2, tags=tags("eng", "Null audio")),
    st(3, "subtitle", None, tags=tags("eng", "Null sub")),
], duration="30.0", size="718")

FIXTURES["duration_missing"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
], duration=MISSING, size=MISSING)

FIXTURES["duration_empty"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
], duration="", size="")

FIXTURES["duration_nonnumeric"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
], duration="abc", size="notanumber")

FIXTURES["duration_fraction"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
    sub(2, "ass", "eng"),
], duration="12.9", size="800")

FIXTURES["duration_zero"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
], duration="0", size="0")

FIXTURES["duration_negative"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng"),
], duration="-5.5", size="-1")

FIXTURES["attachments"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng", "Main"),
    sub(2, "ass", "eng", "Signs"),
    st(3, "attachment", "ttf", tags=tags("eng", "Font"), filename="font.ttf"),
    st(4, "data", "bin_data", tags=tags()),
], duration="88.0", size="123")

FIXTURES["cover_film"] = probe([
    video(0, "hevc"),
    audio(1, "ac3", 6, "eng", "Main"),
    st(2, "video", "png", width=600, height=800,
       disposition={"attached_pic": 1}, tags={"language": "und", "title": "cover.png"}),
    sub(3, "ass", "eng", "Dialogue"),
], duration="120.0", size="800")

FIXTURES["font_attachment"] = probe([
    video(0, "hevc"),
    audio(1, "dts", 6, "eng", "DTS"),
    sub(2, "ass", "eng", "Dialogue"),
    st(3, "attachment", "ttf",
       tags={"language": "eng", "title": "Arial", "filename": "arial.ttf"},
       filename="arial.ttf"),
], duration="120.0", size="801")

PROBE_ORDER = list(FIXTURES.keys())


# ---- JSON helpers ----
def jin(x):
    """Make a value JSON-safe; non-finite floats are written as their name (D13 old result)."""
    if isinstance(x, float):
        if math.isnan(x):
            return "NaN"
        if math.isinf(x):
            return "Infinity" if x > 0 else "-Infinity"
        return x
    if isinstance(x, pathlib.Path):
        return str(x)
    if isinstance(x, tuple):
        return [jin(v) for v in x]
    if isinstance(x, list):
        return [jin(v) for v in x]
    if isinstance(x, dict):
        return {str(k): jin(v) for k, v in x.items()}
    return x


def jdump(x):
    return json.dumps(jin(x), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def err_of(e):
    return {"error": f"{type(e).__name__}: {e}"}


def attempt(fn):
    try:
        return fn()
    except Exception as e:
        return err_of(e)


def probe_copy(name):
    return copy.deepcopy(FIXTURES[name])


def d11_normalize(p):
    """D11 wanted: a stream without codec_name is shown as '?' and copied.
    Missing and null codec_name become the codec text '?' before re-running the
    original, so plans and metadata commands copy it.  Extract has its own rule
    (see _d11_extract_builder): streams without codec_name are left out."""
    q = copy.deepcopy(p)
    for s in q.get("streams", []):
        if "codec_name" not in s or s["codec_name"] is None:
            s["codec_name"] = "?"
    return q


_ORIG_BUILD_EXTRACT = o.build_subtitle_extract_commands


def _has_no_codec(s):
    return "codec_name" not in s or s.get("codec_name") is None


def _d19_codec(codec):
    return codec in ("dvd_subtitle", "dvb_subtitle")


def _dep_extract_entries(mkv, subtitle_streams, drop_missing=False, d19=False):
    """Extract commands with departures applied on top of the original:
    D11 drops streams without a codec (after filling '?' so the original runs);
    D19 writes DVD/DVB subtitles as .mks with `-f matroska` (PGS stays .sup)."""
    missing = [i for i, s in enumerate(subtitle_streams) if _has_no_codec(s)]
    if not missing and not d19:
        return _ORIG_BUILD_EXTRACT(mkv, subtitle_streams)
    norm = []
    for s in subtitle_streams:
        t = copy.deepcopy(s)
        if _has_no_codec(t):
            t["codec_name"] = "?"
        norm.append(t)
    full = _ORIG_BUILD_EXTRACT(mkv, norm)
    out = []
    for i, (cmd, out_file) in enumerate(full):
        if drop_missing and i in missing:
            continue
        codec = norm[i].get("codec_name")
        if d19 and _d19_codec(codec):
            new_out = out_file.with_suffix(".mks")
            args = [str(x) for x in cmd]
            assert args[-1] == str(out_file)
            args = args[:-1] + ["-f", "matroska", str(new_out)]
            out.append((args, new_out))
        else:
            out.append((cmd, out_file))
    return out


def _d11_extract_builder(mkv, subtitle_streams):
    return [entry for entry in _dep_extract_entries(mkv, subtitle_streams, True, False)]


@contextmanager
def extract_dep_patch(drop_missing=False, d19=False):
    saved = o.build_subtitle_extract_commands
    if drop_missing or d19:
        o.build_subtitle_extract_commands = (
            lambda mkv, subs: _dep_extract_entries(mkv, subs, drop_missing, d19))
    try:
        yield
    finally:
        o.build_subtitle_extract_commands = saved


@contextmanager
def d11_extract_patch():
    with extract_dep_patch(True, False):
        yield


_ORIG_SMART_TITLE = o.smart_title


# Words of a title that are true of the source only: its codec and its channels.
_D20_WORDS = {"dts-hd", "dts:x", "dts-x", "dts", "truehd", "atmos", "flac", "opus", "aac", "pcm", "lpcm",
              "ac3", "ac-3", "eac3", "e-ac3", "e-ac-3", "dd", "dd+", "ddp"}


def _d20_title(title):
    kept, dropped, after_hd = [], False, False
    for word in title.split(" "):
        w = word.strip("()[],").lower()
        layout = len(w) == 3 and w[0] in "1234567890" and w[1] == "." and w[2] in "1234567890"
        if w in _D20_WORDS or layout or (w == "ma" and after_hd):
            dropped = True
            after_hd = w == "dts-hd"
        else:
            after_hd = False
            if word:
                kept.append(word)
    return " ".join(kept).strip(" -|/,:") if dropped else title


def _d20_smart_title(stream, target_codec):
    """D20 wanted: the name of a converted track says nothing of the source's codec and channels, and
    says 5.1 when there are more than two, since `-ac 6` makes the new track 5.1.  The original does the rest."""
    title = o.get_title(stream)
    if target_codec != "eac3" or o.is_commentary(title):
        return _ORIG_SMART_TITLE(stream, target_codec)
    q = copy.deepcopy(stream)
    ch = q.get("channels")
    if isinstance(ch, int) and not isinstance(ch, bool) and ch > 2:
        q["channels"] = 6
    if title:
        q["tags"]["title"] = _d20_title(title)
    return _ORIG_SMART_TITLE(q, target_codec)


@contextmanager
def d20_patch():
    saved = o.smart_title
    o.smart_title = _d20_smart_title
    try:
        yield
    finally:
        o.smart_title = saved


_D21_BUILDERS = ("build_audio_command", "build_combined_command", "build_combined_burn_command")


@contextmanager
def d21_patch():
    """D21 wanted: converted mono and stereo tracks keep their channels.  The original plans get a
    `channels` for those, and the original commands that number behind `-ac:a:<n>` in place of 6."""
    plan_orig = o.plan_audio_streams
    builders = {n: getattr(o, n) for n in _D21_BUILDERS}

    def plan(streams, choice):
        out = plan_orig(streams, choice)
        for a in out:
            ch = streams[a["map"]].get("channels")
            if a["codec"] == "eac3" and ch in (1, 2):
                a["channels"] = ch
        return out

    def patched(build):
        def run(*args, **kw):
            cmd = build(*args, **kw)
            # The audio plan is the third argument of all three.
            for i, a in enumerate(args[2]):
                if "channels" in a:
                    at = cmd.index(f"-ac:a:{i}")
                    assert cmd[at + 1] == "6"
                    cmd[at + 1] = str(a["channels"])
            return cmd
        return run

    o.plan_audio_streams = plan
    for n, b in builders.items():
        setattr(o, n, patched(b))
    try:
        yield
    finally:
        o.plan_audio_streams = plan_orig
        for n, b in builders.items():
            setattr(o, n, b)


def _made_channels(stream):
    ch = stream.get("channels")
    return ch if ch in (1, 2) else 6


def _eac3_bitrate(ch):
    if ch == 1:
        return "128k"
    if ch == 2:
        return "256k"
    return "640k"


@contextmanager
def d23_patch():
    """D23 wanted: E-AC-3 bitrate follows the made channel count (128k, 256k, 640k)."""
    saved = o.plan_audio_streams

    def plan(streams, choice):
        out = saved(streams, choice)
        for a in out:
            if a["codec"] == "eac3":
                ch = a.get("channels")
                if ch not in (1, 2):
                    ch = _made_channels(streams[a["map"]])
                a["bitrate"] = _eac3_bitrate(ch)
        return out

    o.plan_audio_streams = plan
    try:
        yield
    finally:
        o.plan_audio_streams = saved


def d23_plan(plan, streams):
    """Copy an audio plan with the D21 made channels and D23 bitrate for the command case."""
    out = copy.deepcopy(plan)
    changed = False
    for a in out:
        if a["codec"] == "eac3":
            ch = _made_channels(streams[a["map"]])
            if ch in (1, 2):
                a["channels"] = ch
            bitrate = _eac3_bitrate(ch)
            if a.get("bitrate") != bitrate:
                changed = True
                a["bitrate"] = bitrate
    return out, changed


def d25_args(args):
    """D25: every -map 0:v becomes 0:V; a film command that maps subtitles also maps fonts."""
    out = []
    i = 0
    n = len(args)
    while i < n:
        if args[i] == "-map" and i + 1 < n and args[i + 1] == "0:v":
            out.append("-map")
            out.append("0:V")
            i += 2
        else:
            out.append(args[i])
            i += 1
    has_video = any(out[j] == "-map" and j + 1 < len(out) and out[j + 1] == "0:V"
                    for j in range(len(out) - 1))
    maps_subs = any(
        out[j] == "-map" and j + 1 < len(out) and
        (out[j + 1] == "0:s?" or out[j + 1].startswith("0:s:"))
        for j in range(len(out) - 1)
    )
    if has_video and maps_subs:
        out = out[:-1] + ["-map", "0:t?", "-c:t", "copy"] + out[-1:]
    return out


_D25_BUILDERS = ("build_audio_command", "build_combined_command",
                 "build_subtitle_command", "build_subtitle_remove_command")


@contextmanager
def d25_patch():
    saved = {n: getattr(o, n) for n in _D25_BUILDERS}

    def wrap(build):
        def run(*args, **kw):
            return d25_args([str(x) for x in build(*args, **kw)])
        return run

    for n, b in saved.items():
        setattr(o, n, wrap(b))
    try:
        yield
    finally:
        for n, b in saved.items():
            setattr(o, n, b)


def _f8_marked(stream):
    t = o.get_title(stream).lower()
    if "commentary" in t or "comment" in t:
        return True
    if stream.get("codec_type") == "subtitle":
        return "forced" in t or "signs" in t
    return False


def _f8_ch_diff(a, b):
    ca = a.get("channels")
    cb = b.get("channels")
    if ca is None and cb is None:
        return 0
    if ca is None or cb is None:
        return 1000000
    try:
        return abs(int(ca) - int(cb))
    except (TypeError, ValueError):
        return 1000000


def f8_find_track(first, here, track):
    """D24 departure: the selected track in another file, by language and best match (F8)."""
    if track is None or track < 0:
        return None
    if o.MKVToolkitApp._matching_track(first, here, track):
        return track
    if track >= len(first):
        return None
    f = first[track]
    lang = o.get_language(f)
    if lang in ("und", ""):
        return None
    best = None
    best_key = None
    for j, s in enumerate(here):
        if o.get_language(s) != lang or _f8_marked(s) != _f8_marked(f):
            continue
        key = (o.get_title(s) == o.get_title(f),
               s.get("codec_name") == f.get("codec_name"),
               -_f8_ch_diff(s, f))
        if best is None or key > best_key:
            best = j
            best_key = key
    return best


def _f8_track_message(stream):
    lang = o.get_language(stream)
    if lang == "":
        lang = "und"
    return f"No track like the chosen one ({lang})"


def _f8_prepare_jobs(self, active_tab):
    """The original _prepare_jobs with only F8's find_track departure."""
    files = [self.current_file] if active_tab == 1 else self.audio_files
    jobs = []
    for index, path in enumerate(files):
        job = {"path": pathlib.Path(path), "state": "Ready", "reason": "", "output": ""}
        try:
            info = self.current_info if index == 0 else o.probe_mkv(path)
            streams = info["streams"]
            audio = [stream for stream in streams if stream["codec_type"] == "audio"]
            subs = [stream for stream in streams if stream["codec_type"] == "subtitle"]
            video = [stream for stream in streams if stream["codec_type"] == "video"]
            duration = o.format_duration(info.get("format", {}).get("duration"))
            job["tracks"] = f"{duration}  A:{len(audio)} S:{len(subs)}"
            if active_tab in (0, 3):
                choice = self.audio_action.get() if active_tab == 0 else self.combined_audio_action.get()
                chosen = self.audio_track_var.get() if active_tab == 0 else self.combined_audio_track_var.get()
                if choice in ("5", "7"):
                    first_audio = [s for s in self.current_info["streams"] if s["codec_type"] == "audio"]
                    found = f8_find_track(first_audio, audio, chosen)
                    if found is None:
                        if 0 <= chosen < len(first_audio):
                            job["reason"] = _f8_track_message(first_audio[chosen])
                        else:
                            job["reason"] = "Selected audio track differs from the preview"
                    else:
                        job["_audio_track"] = found
                elif active_tab == 0 and not any(
                        "dts" in s.get("codec_name", "") or s.get("codec_name") in ("truehd", "flac", "opus")
                        for s in audio):
                    job["reason"] = "No supported audio tracks"
                elif not o.plan_audio_streams(audio, {"mode": "keep_one", "track_idx": chosen} if choice == "5" else choice):
                    job["reason"] = "No audio tracks in output"
            if active_tab in (2, 3):
                action = self.subtitle_action.get() if active_tab == 2 else self.combined_subtitle_action.get()
                chosen = (self.subtitle_track_var.get() if active_tab == 2
                          else self.combined_subtitle_track_var.get())
                burn_index = (self.subtitle_burn_track_var.get() if active_tab == 2
                              else self.combined_subtitle_burn_track_var.get())
                first_subs = [s for s in self.current_info["streams"] if s["codec_type"] == "subtitle"]
                skip_chain = False
                if action in ("keep_one", "burn"):
                    wanted_idx = burn_index if action == "burn" else chosen
                    found = f8_find_track(first_subs, subs, wanted_idx)
                    if found is None:
                        skip_chain = True
                        if 0 <= wanted_idx < len(first_subs):
                            job["reason"] = _f8_track_message(first_subs[wanted_idx])
                        else:
                            job["reason"] = "Selected subtitle track differs from the preview"
                    else:
                        job["_sub_track"] = found
                if not skip_chain:
                    if action == "burn" and not video:
                        job["reason"] = "No video stream to burn subtitles into"
                    elif active_tab == 2 and action != "remove_all" and not subs:
                        job["reason"] = "No subtitle tracks"
                    elif active_tab == 2 and action == "ass_to_srt" and not any(
                            s.get("codec_name") in o._ASS_CODECS for s in subs):
                        job["reason"] = "No ASS/SSA subtitles"
                    elif active_tab == 2 and action == "text_to_srt" and not any(
                            s.get("codec_name") in o._TEXT_CODECS for s in subs):
                        job["reason"] = "No text subtitles"
                if action == "burn" and video and any(
                        "dovi" in sd.get("side_data_type", "").lower()
                        for sd in video[0].get("side_data_list", [])):
                    job["warning"] = "Dolby Vision RPU will not be preserved"
            if active_tab == 1:
                start = o.parse_time_to_seconds(self.crop_start.get().strip())
                end = o.parse_time_to_seconds(self.crop_end.get().strip())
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


def add_d(existing, new):
    if existing is None:
        return new
    if isinstance(existing, list):
        if new in existing:
            return existing
        return existing + [new]
    if existing == new:
        return existing
    return [existing, new]


def plan_audio_with(p, action, track, d11=False, d21=False, d23=False):
    p2 = d11_normalize(p) if d11 else p
    with d20_patch(), (d21_patch() if d21 else nullcontext()), (d23_patch() if d23 else nullcontext()):
        return plan_audio_for(p2, action, track)


# ---- Stand-ins for the original's widgets ----
class Var:
    def __init__(self, v):
        self.v = v
    def get(self):
        return self.v
    def set(self, v):
        self.v = v


class Any:
    def __getattr__(self, n):
        return lambda *a, **k: None


class ItemList:
    def __init__(self, sink=None):
        self.sink = sink
    def item(self, item, values=None, tags=None):
        if values is not None and self.sink is not None:
            self.sink.append({
                "type": "job",
                "index": int(item),
                "tracks": values[0],
                "output": values[1],
                "status": values[2],
                "tag": tags[0] if tags else "",
            })
    def selection(self):
        return ()
    def __getattr__(self, n):
        return lambda *a, **k: None


class LogSink:
    def __init__(self, events):
        self.events = events
        self.visible = False
    def append(self, text):
        self.events.append({"type": "log", "text": text})
    def clear(self):
        pass
    def winfo_manager(self):
        return "pack" if self.visible else ""
    def pack(self, *a, **k):
        self.visible = True
    def pack_forget(self):
        self.visible = False
    def __getattr__(self, n):
        return lambda *a, **k: None


OPTION_DEFAULTS = {
    "tab": 0,
    "dry": False,
    "audio_action": "1",
    "audio_track": -1,
    "subtitle_action": "ass_to_srt",
    "subtitle_track": -1,
    "subtitle_burn_track": -1,
    "subtitle_crf": "15",
    "combined_audio_action": "1",
    "combined_audio_track": -1,
    "combined_subtitle_action": "copy",
    "combined_subtitle_track": -1,
    "combined_burn_track": -1,
    "combined_crf": "15",
    "crop_start": "00:00:00",
    "crop_end": "00:01:00",
    "crop_streams": None,
}


def norm_options(opts, probe_obj):
    d = dict(OPTION_DEFAULTS)
    d.update(opts)
    if d["crop_streams"] is None:
        d["crop_streams"] = [s["index"] for s in probe_obj.get("streams", [])]
    d["crop_streams"] = list(d["crop_streams"])
    return d


def make_app(info, tab, files, opts, probe_map=None, events=None, notebook=None):
    """An MKVToolkitApp stand-in like spec/harness.py."""
    a = object.__new__(o.MKVToolkitApp)
    opts = norm_options(opts, info)
    a.audio_action = Var(opts["audio_action"])
    a.audio_track_var = Var(opts["audio_track"])
    a.subtitle_action = Var(opts["subtitle_action"])
    a.subtitle_track_var = Var(opts["subtitle_track"])
    a.subtitle_burn_track_var = Var(opts["subtitle_burn_track"])
    a.subtitle_burn_crf_var = Var(opts["subtitle_crf"])
    a.combined_audio_action = Var(opts["combined_audio_action"])
    a.combined_audio_track_var = Var(opts["combined_audio_track"])
    a.combined_subtitle_action = Var(opts["combined_subtitle_action"])
    a.combined_subtitle_track_var = Var(opts["combined_subtitle_track"])
    a.combined_subtitle_burn_track_var = Var(opts["combined_burn_track"])
    a.combined_subtitle_burn_crf_var = Var(opts["combined_crf"])
    a.crop_start = Var(opts["crop_start"])
    a.crop_end = Var(opts["crop_end"])
    a.dry_run_var = Var(opts["dry"])
    a.current_info = info
    a.current_file = pathlib.Path(files[0]) if files else None
    a.audio_files = list(files)
    a.subtitle_files = list(files)
    a.combined_files = list(files)
    a.crop_stream_vars = [(s["index"], Var(s["index"] in opts["crop_streams"]))
                          for s in info.get("streams", [])]
    if events is None:
        events = []
    a.job_list = ItemList(events)
    a.log = LogSink(events)
    a.log_label = Any()
    a.btn_log = Any()
    a.btn_process = Any()
    a.btn_open = Any()
    a.btn_cancel = Any()
    a.btn_copy_cmd = Any()
    a.progress_frame = Any()
    a.progress_bar = Any()
    a.progress_var = Any()
    a.progress_label = Any()
    a.status_var = types.SimpleNamespace(set=lambda t: events.append({"type": "status", "text": t}))
    a.notebook = notebook if notebook is not None else types.SimpleNamespace(select=lambda: 0, index=lambda _: tab)
    a.jobs = []
    a.active_job_index = 0
    a.active_tab = tab
    a.processing = False
    a._cancelled = False
    a._proc_holder = [None]
    a._cmd_holder = [""]
    a.result_text = Any()
    def root_after(ms, f, *args):
        if ms == 0:
            return f(*args)
        return None
    a.root = types.SimpleNamespace(after=root_after)
    return a, opts, events


# ---- Deterministic Path.exists for the original ----
_EXISTING = set()

def _patched_exists(self):
    return str(self) in _EXISTING

_ORIG_PATH_CLASS = pathlib.Path
pathlib.Path.exists = _patched_exists

_ORIG_SIZE_DIFF = o.size_diff_str
_SIZE_MAP = {}
_SIZE_FIX = False

def _patched_size_diff(inp, out):
    # D3 wanted: the original _run_* passes paths where real sizes belong.
    # Map each path to the virtual byte size in the case and let the original
    # size_diff_str format the line.
    if _SIZE_FIX:
        try:
            a = _SIZE_MAP[str(inp)]
            b = _SIZE_MAP[str(out)]
        except KeyError:
            return None
        return _ORIG_SIZE_DIFF(a, b)
    return _ORIG_SIZE_DIFF(inp, out)

o.size_diff_str = _patched_size_diff


def with_existing(paths):
    _EXISTING.clear()
    _EXISTING.update(paths)


_ORIG_PARSE_TIME = o.parse_time_to_seconds


def _d13_parse(text):
    """D13 wanted: nan, inf and digit-group underscores are not a time.
    Re-run the original with this wrapper so the rest (output paths, reasons)
    still comes from the original functions."""
    if any("_" in part for part in text.strip().split(":")):
        return None
    v = _ORIG_PARSE_TIME(text)
    if v is None:
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


def run_options_of(opts):
    return {
        "dry": opts["dry"],
        "audio_action": opts["audio_action"],
        "audio_track": opts["audio_track"],
        "subtitle_action": opts["subtitle_action"],
        "subtitle_track": opts["subtitle_track"],
        "subtitle_burn_track": opts["subtitle_burn_track"],
        "subtitle_crf": opts["subtitle_crf"],
        "combined_audio_action": opts["combined_audio_action"],
        "combined_audio_track": opts["combined_audio_track"],
        "combined_subtitle_action": opts["combined_subtitle_action"],
        "combined_subtitle_track": opts["combined_subtitle_track"],
        "combined_burn_track": opts["combined_burn_track"],
        "combined_crf": opts["combined_crf"],
        "crop_start": opts["crop_start"],
        "crop_end": opts["crop_end"],
        "crop_streams": list(opts["crop_streams"]),
    }


# =====================================================================
# Group: text  (M1)
# =====================================================================
def build_text():
    C = []

    def add(name, kind, fields, result, d=None, wanted=None):
        c = {"name": name, "kind": kind}
        c.update(fields)
        c["result"] = result
        if d is not None:
            c["d"] = d
            c["wanted"] = wanted
        C.append(c)

    # format_duration(Option<str>) -- port format_duration
    fd = [
        ("duration_none", None, None),
        ("duration_zero", "0", None),
        ("duration_frac_under_one", "59.9", None),
        ("duration_minute", "60", None),
        ("duration_3725", "3725.5", None),
        ("duration_day", "86400", None),
        ("duration_day_plus", "90061", None),
        ("duration_bad", "abc", None),
        ("duration_empty", "", None),
        ("duration_nan", "nan", None),
        ("duration_plus", "+12", None),
        ("duration_spaces", "  12  ", None),
        ("duration_exp", "1e3", None),
        ("duration_negative_small", "-0.5", None),
        ("duration_negative", "-1", None),
        ("duration_negative_day", "-90061", None),
    ]
    for name, seconds, _ in fd:
        add(name, "format_duration", {"seconds": seconds}, o.format_duration(seconds))

    # format_seconds(f64) -- same original function with a number
    for name, seconds in [
        ("format_seconds_zero", 0.0), ("format_seconds_59", 59.9),
        ("format_seconds_60", 60.0), ("format_seconds_3600", 3600.0),
        ("format_seconds_3725", 3725.5), ("format_seconds_day", 86400.0),
        ("format_seconds_negative", -1.0),
    ]:
        add(name, "format_seconds", {"seconds": seconds}, o.format_duration(seconds))

    # parse_time_to_seconds -- port parse_time
    pt = [
        ("parse_hms", "1:02:05"),
        ("parse_ms", "02:05"),
        ("parse_seconds", "125"),
        ("parse_spaces", " 1:02:05 "),
        ("parse_fraction", "1:2:3.5"),
        ("parse_too_many", "1:2:3:4"),
        ("parse_bad", "abc"),
        ("parse_empty", ""),
        ("parse_bad_part", "1:abc"),
        ("parse_negative", "-1:00"),
        ("parse_sixty", "1:60"),
        ("parse_decimal", "0.5"),
        ("parse_decimal_parts", "1.5:2.5"),
        ("parse_empty_part", "1::2"),
        ("parse_leading_dot", ".5"),
        ("parse_exponent", "1e2"),
        ("parse_plus", "+5"),
    ]
    for name, text in pt:
        add(name, "parse_time", {"text": text}, o.parse_time_to_seconds(text))

    # D13: nan, inf and Python digit-group underscores are not a time in the port.
    for name, text, wanted in [
        ("parse_nan", "nan", None),
        ("parse_inf", "inf", None),
        ("parse_neg_inf", "-inf", None),
        ("parse_underscore", "1_0", None),
        ("parse_underscore_hms", "1_0:30", None),
    ]:
        add(name, "parse_time", {"text": text}, o.parse_time_to_seconds(text), d="D13", wanted=wanted)

    # human_size
    for name, n in [
        ("size_none", None), ("size_empty", ""), ("size_bad", "nope"),
        ("size_zero", "0"), ("size_1023", "1023"), ("size_1024", "1024"),
        ("size_1280", "1280"), ("size_1536", "1536"), ("size_1048576", "1048576"),
        ("size_1073741823", "1073741823"), ("size_1073741824", "1073741824"),
        ("size_tb", "1099511627776"), ("size_pb", "1125899906842624"),
        ("size_eb_wraps_pb", "1152921504606846976"),
        ("size_negative", "-1024"), ("size_float_string", "1024.9"),
    ]:
        add(name, "human_size", {"bytes": n}, o.human_size(n))

    # size_diff_str -- port size_line(before, after)
    for name, a, b in [
        ("diff_smaller", "1000", "800"),
        ("diff_larger", "1000", "1500"),
        ("diff_equal", "1000", "1000"),
        ("diff_zero_in", "0", "100"),
        ("diff_negative_in", "-5", "100"),
        ("diff_bad_in", "abc", "100"),
        ("diff_bad_out", "100", "abc"),
        ("diff_none_in", None, "100"),
        ("diff_round_33", "3", "4"),
        ("diff_round_neg33", "3", "2"),
        ("diff_half_even_0", "200", "201"),
        ("diff_half_even_2", "200", "203"),
        ("diff_2_5", "200", "205"),
    ]:
        add(name, "size_diff", {"before": a, "after": b}, o.size_diff_str(a, b))

    # codec_display -- port codec_label(Option<str>)
    for codec in ["hevc", "h264", "h265", "av1", "vp9", "aac", "ac3", "eac3",
                  "dts", "truehd", "flac", "opus", "pcm_s16le", "pcm_s24le",
                  "subrip", "ass", "hdmv_pgs_subtitle", "vp8", "mov_text",
                  "dvd_subtitle", "HEVC", "?", ""]:
        add("codec_" + (codec or "empty").replace("?", "question"),
            "codec_label", {"codec": codec}, o.codec_display(codec))
    add("codec_none", "codec_label", {"codec": None}, attempt(lambda: o.codec_display(None)),
        d="D11", wanted="?")

    # get_language / get_title / channel_layout
    lang_cases = [
        ("lang_missing_tags", {}),
        ("lang_empty_tags", {"tags": {}}),
        ("lang_eng", {"tags": {"language": "eng"}}),
        ("lang_empty", {"tags": {"language": ""}}),
        ("lang_jpn_other", {"tags": {"language": "jpn", "title": "x"}}),
    ]
    for name, stream in lang_cases:
        add(name, "language", {"stream": stream}, o.get_language(stream))

    title_cases = [
        ("title_missing_tags", {}),
        ("title_empty_tags", {"tags": {}}),
        ("title_empty", {"tags": {"title": ""}}),
        ("title_spaces", {"tags": {"title": "  TrueHD Atmos  "}}),
        ("title_inner_spaces", {"tags": {"title": "  A  B  "}}),
        ("title_quotes", {"tags": {"title": "He said \"hi\" $HOME «テスト»"}}),
        ("title_japanese", {"tags": {"title": "「日本語」"}}),
    ]
    for name, stream in title_cases:
        add(name, "title", {"stream": stream}, o.get_title(stream))

    channel_cases = [
        ("layout_1", {"channels": 1}), ("layout_2", {"channels": 2}),
        ("layout_3", {"channels": 3}), ("layout_4", {"channels": 4}),
        ("layout_5", {"channels": 5}), ("layout_6", {"channels": 6}),
        ("layout_7", {"channels": 7}), ("layout_8", {"channels": 8}),
        ("layout_10", {"channels": 10}), ("layout_0", {"channels": 0}),
        ("layout_none", {"channels": None}), ("layout_missing", {}),
    ]
    for name, stream in channel_cases:
        add(name, "channel_layout", {"stream": stream}, o.channel_layout(stream))

    # smart_title (used by plan)
    smart_cases = [
        ("smart_empty_2", {"tags": {"title": ""}, "channels": 2}, "eac3"),
        ("smart_empty_8", {"tags": {"title": ""}, "channels": 8}, "eac3"),
        ("smart_empty_6", {"tags": {}, "channels": 6}, "eac3"),
        ("smart_empty_1", {"channels": 1}, "eac3"),
        ("smart_empty_3", {"channels": 3}, "eac3"),
        ("smart_no_channels", {}, "eac3"),
        ("smart_dts_hd_ma", {"tags": {"title": "DTS-HD MA 5.1"}, "channels": 6}, "eac3"),
        ("smart_dts_only", {"tags": {"title": "DTS"}, "channels": 6}, "eac3"),
        ("smart_tokens", {"tags": {"title": "  FLAC Stereo  DTS  "}, "channels": 2}, "eac3"),
        ("smart_truehd_case", {"tags": {"title": "TrueHD Atmos"}, "channels": 8}, "eac3"),
        ("smart_upper_truehd", {"tags": {"title": "TRUEHD OPUS AC3 E-AC-3 EAC3"}, "channels": 8}, "eac3"),
        ("smart_commentary", {"tags": {"title": "Director's commentary DTS"}, "channels": 6}, "eac3"),
        ("smart_comment", {"tags": {"title": "Comment track FLAC"}, "channels": 2}, "eac3"),
        ("smart_other_target", {"tags": {"title": "DTS 5.1"}, "channels": 6}, "ac3"),
        ("smart_real_ma_71", {"tags": {"title": "DTS-HD MA 7.1"}, "channels": 8}, "eac3"),
        ("smart_real_ma_51", {"tags": {"title": "English DTS-HD MA 5.1"}, "channels": 6}, "eac3"),
        ("smart_real_atmos", {"tags": {"title": "TrueHD Atmos 7.1"}, "channels": 8}, "eac3"),
        ("smart_real_dash", {"tags": {"title": "Surround 7.1 - DTS:X"}, "channels": 8}, "eac3"),
        ("smart_real_brackets", {"tags": {"title": "Français (AC-3 2.0) VFF"}, "channels": 2}, "eac3"),
        ("smart_real_ma_word", {"tags": {"title": "Ma mère FLAC"}, "channels": 2}, "eac3"),
        ("smart_real_commentary", {"tags": {"title": "Commentary DTS 5.1"}, "channels": 6}, "eac3"),
        ("smart_quotes", {"tags": {"title": "«Sound» $x DTS"}, "channels": 2}, "eac3"),
    ]
    for name, stream, target in smart_cases:
        old = o.smart_title(stream, target)
        new = _d20_smart_title(stream, target)
        add(name, "smart_title", {"stream": stream, "target_codec": target}, old,
            d=("D20" if new != old else None), wanted=(new if new != old else None))

    # _seconds_to_hms -- port hms(f64)
    for name, sec in [
        ("hms_zero", 0.0), ("hms_59", 59.9), ("hms_60", 60.0),
        ("hms_hour", 3600.0), ("hms_3725", 3725.5),
        ("hms_negative", -1.0), ("hms_big", 100000.0),
        ("hms_3599_999", 3599.999),
    ]:
        add(name, "hms", {"seconds": sec}, o._seconds_to_hms(sec))

    # _parse_ffmpeg_time -- port ffmpeg_time(str)
    for name, line in [
        ("ftime_basic", "frame= 10 time=00:12:34.56 bitrate=1.2kbits/s"),
        ("ftime_zero", "time=00:00:00.00"),
        ("ftime_none", "no time here"),
        ("ftime_short_h", "time=1:02:03.45"),
        ("ftime_high_min", "time=00:99:99.99"),
        ("ftime_one_cs", "time=00:00:01.5"),
        ("ftime_cr", "time=00:00:10.25\r"),
        ("ftime_extra_digits", "time=00:00:10.250"),
        ("ftime_twice", "time=00:00:01.00 x time=00:00:02.50"),
    ]:
        add(name, "ffmpeg_time", {"line": line}, o._parse_ffmpeg_time(line))

    return C


# =====================================================================
# Group: plan  (M2, M3)
# =====================================================================
def audio_choice_orig(action, track):
    if action in ("5", "7"):
        return {"mode": "convert_one" if action == "7" else "keep_one", "track_idx": track}
    return action


def plan_audio_for(p, action, track):
    streams = [s for s in p["streams"] if s["codec_type"] == "audio"]
    return o.plan_audio_streams(streams, audio_choice_orig(action, track))


def plan_subs_for(p, action, track):
    streams = [s for s in p["streams"] if s["codec_type"] == "subtitle"]
    return o.plan_subtitle_streams(streams, action, track)


def build_plan():
    C = []

    def add_audio(name, probe_name, action, track=None, d=None, wanted=None):
        p = probe_copy(probe_name)
        res = attempt(lambda: plan_audio_for(p, action, track))
        c = {"name": name, "kind": "audio", "probe": probe_name,
             "choice": {"action": action, "track": track}, "result": res}
        if d is not None:
            base = wanted if wanted is not None else attempt(lambda: plan_audio_for(d11_normalize(p) if d == "D11" else p, action, track))
        else:
            base = res
        # D20 changes titles, D21 the channels of mono and stereo, D23 the bitrate.
        named = attempt(lambda: plan_audio_with(p, action, track, d11=(d == "D11")))
        with_d21 = attempt(lambda: plan_audio_with(p, action, track, d11=(d == "D11"), d21=True))
        with_d23 = attempt(lambda: plan_audio_with(p, action, track, d11=(d == "D11"), d21=True, d23=True))
        if with_d23 != base:
            ids = d
            if named != base: ids = add_d(ids, "D20")
            if with_d21 != named: ids = add_d(ids, "D21")
            if with_d23 != with_d21: ids = add_d(ids, "D23")
            c["d"] = ids
            c["wanted"] = with_d23
        elif d is not None:
            c["d"] = d
            c["wanted"] = base
        C.append(c)

    # All seven actions on rich probes.
    for pn in ["mixed_basic", "convert_all", "all_non_convert", "audio_only_convertible",
               "audio_7_1", "languages_titles", "audio_channels", "no_audio",
               "empty", "subs_only", "duration_missing"]:
        for action in ["1", "2", "3", "4", "6"]:
            add_audio(f"audio_{pn}_a{action}", pn, action)
    for pn in ["mixed_basic", "convert_all", "audio_channels", "languages_titles",
               "no_audio", "empty"]:
        for action in ["5", "7"]:
            add_audio(f"audio_{pn}_a{action}_none", pn, action, None)
            add_audio(f"audio_{pn}_a{action}_0", pn, action, 0)
            add_audio(f"audio_{pn}_a{action}_1", pn, action, 1)
            add_audio(f"audio_{pn}_a{action}_last", pn, action, 99)
            add_audio(f"audio_{pn}_a{action}_neg", pn, action, -1)
    add_audio("audio_mixed_a5_track2", "mixed_basic", "5", 2)
    add_audio("audio_mixed_a7_track1", "mixed_basic", "7", 1)
    add_audio("audio_mixed_a5_track3", "mixed_basic", "5", 3)
    add_audio("audio_languages_a7_track3", "languages_titles", "7", 3)
    add_audio("audio_languages_a5_track4", "languages_titles", "5", 4)
    # D11: missing / null codec_name
    for name, pn, action, track in [
        ("audio_missing_codec_a1", "missing_codec", "1", None),
        ("audio_missing_codec_a4", "missing_codec", "4", None),
        ("audio_missing_codec_a5_0", "missing_codec", "5", 0),
        ("audio_null_codec_a1", "null_codec", "1", None),
        ("audio_null_codec_a7_0", "null_codec", "7", 0),
    ]:
        p = probe_copy(pn)
        res = attempt(lambda: plan_audio_for(p, action, track))
        add_audio(name, pn, action, track, d="D11",
                  wanted=attempt(lambda: plan_audio_for(d11_normalize(p), action, track)))

    def add_sub(name, probe_name, action, track=None, d=None, wanted=None):
        p = probe_copy(probe_name)
        res = attempt(lambda: plan_subs_for(p, action, track))
        c = {"name": name, "kind": "subtitle", "probe": probe_name,
             "action": action, "track": track, "result": res}
        if d is not None:
            c["d"] = d
            c["wanted"] = wanted if wanted is not None else attempt(lambda: plan_subs_for(d11_normalize(p) if d == "D11" else p, action, track))
        C.append(c)

    for pn in ["subtitle_codecs", "subtitle_ass_only", "subtitle_text_only",
               "subtitle_image_only", "subtitle_none", "mixed_basic",
               "languages_titles", "empty", "no_subs"]:
        for action in ["ass_to_srt", "text_to_srt", "extract", "burn", "remove_all"]:
            add_sub(f"sub_{pn}_{action}", pn, action)
        for action in ["keep_one"]:
            add_sub(f"sub_{pn}_{action}_none", pn, action, None)
            add_sub(f"sub_{pn}_{action}_0", pn, action, 0)
            add_sub(f"sub_{pn}_{action}_1", pn, action, 1)
            add_sub(f"sub_{pn}_{action}_last", pn, action, 99)
            add_sub(f"sub_{pn}_{action}_neg", pn, action, -1)
    add_sub("sub_codecs_copy", "subtitle_codecs", "copy")
    add_sub("sub_codecs_keep_8", "subtitle_codecs", "keep_one", 8)
    add_sub("sub_codecs_keep_12", "subtitle_codecs", "keep_one", 12)
    for name, pn, action, track in [
        ("sub_missing_codec_ass", "missing_codec", "ass_to_srt", None),
        ("sub_missing_codec_text", "missing_codec", "text_to_srt", None),
        ("sub_missing_codec_keep", "missing_codec", "keep_one", 0),
        ("sub_null_codec_ass", "null_codec", "ass_to_srt", None),
        ("sub_null_codec_extract", "null_codec", "extract", None),
    ]:
        p = probe_copy(pn)
        res = attempt(lambda: plan_subs_for(p, action, track))
        add_sub(name, pn, action, track, d="D11",
                wanted=attempt(lambda: plan_subs_for(d11_normalize(p), action, track)))
    return C


# =====================================================================
# Group: outputs  (M6)
# =====================================================================
def build_outputs():
    C = []

    def outputs_with(path, opts, p, subs, drop_missing=False, d19=False):
        with_existing([])
        a, _, _ = make_app(p, opts["tab"], [path], opts, events=[])
        with extract_dep_patch(drop_missing, d19):
            return attempt(lambda: [str(x) for x in a._result_outputs(pathlib.Path(path), opts["tab"], subs)])

    def add(name, path, opts, probe_name):
        p = probe_copy(probe_name)
        opts = norm_options(opts, p)
        subs = [s for s in p["streams"] if s["codec_type"] == "subtitle"]
        res = outputs_with(path, opts, p, subs)
        c = {"name": name, "path": path, "options": opts, "probe": probe_name, "result": res}
        if opts["tab"] == 2 and opts["subtitle_action"] == "extract":
            new = outputs_with(path, opts, p, subs, d19=True)
            if new != res:
                c["d"] = "D19"
                c["wanted"] = new
        C.append(c)

    # _result_outputs helper used by original: subtitle streams list
    o._as_subs = lambda p: [s for s in p["streams"] if s["codec_type"] == "subtitle"]

    paths = [
        r"C:\Videos\Plain.mkv",
        r"C:\Videos\My Movie's [Test], Part; 1.mkv",
        r"D:\日本語 folder\Épisode 2.mkv",
        r"C:\Videos\a.b.c.mkv",
        r"C:\Videos\noext",
        r"C:\Videos\.hidden",
    ]
    for i, path in enumerate(paths):
        add(f"out_audio_{i}", path, {"tab": 0}, "mixed_basic")
        add(f"out_crop_{i}", path, {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:01:30"}, "mixed_basic")
        add(f"out_sub_fix_{i}", path, {"tab": 2, "subtitle_action": "ass_to_srt"}, "subtitle_codecs")
        add(f"out_sub_remove_{i}", path, {"tab": 2, "subtitle_action": "remove_all"}, "subtitle_codecs")
        add(f"out_sub_burn_{i}", path, {"tab": 2, "subtitle_action": "burn"}, "subtitle_codecs")
        add(f"out_comb_{i}", path, {"tab": 3, "combined_subtitle_action": "copy"}, "mixed_basic")
        add(f"out_comb_burn_{i}", path, {"tab": 3, "combined_subtitle_action": "burn"}, "mixed_basic")
    for action in ["ass_to_srt", "text_to_srt", "extract", "keep_one", "burn", "remove_all", "copy"]:
        add(f"out_sub_{action}_plain", paths[0], {"tab": 2, "subtitle_action": action}, "subtitle_codecs")
    for action in ["copy", "ass_to_srt", "text_to_srt", "keep_one", "burn", "remove_all"]:
        add(f"out_comb_{action}_plain", paths[0], {"tab": 3, "combined_subtitle_action": action}, "subtitle_codecs")
    add("out_crop_colons", paths[1], {"tab": 1, "crop_start": "1:02:03.5", "crop_end": "-00:10"}, "mixed_basic")
    add("out_crop_raw_spaces", paths[1], {"tab": 1, "crop_start": " 00:00:02 ", "crop_end": "00:00:08 "}, "mixed_basic")
    add("out_extract_langs", paths[0], {"tab": 2, "subtitle_action": "extract"}, "languages_titles")
    add("out_extract_codecs", paths[0], {"tab": 2, "subtitle_action": "extract"}, "subtitle_codecs")
    add("out_extract_empty", paths[0], {"tab": 2, "subtitle_action": "extract"}, "subtitle_none")
    add("out_extract_und", paths[0], {"tab": 2, "subtitle_action": "extract"}, "languages_titles")
    # D11 Extract: streams without codec_name are left out; the rest keep i.
    for name, pn in [("out_extract_missing_codec", "missing_codec"),
                     ("out_extract_null_codec", "null_codec"),
                     ("out_extract_mixed_missing_codec", "mixed_subtitle_codec"),
                     ("out_extract_mixed_missing_codec_last", "mixed_subtitle_codec_last")]:
        p2 = probe_copy(pn)
        c = {"name": name, "path": paths[0],
             "options": norm_options({"tab": 2, "subtitle_action": "extract"}, p2),
             "probe": pn}
        subs = [s for s in p2["streams"] if s["codec_type"] == "subtitle"]
        a, _, _ = make_app(p2, 2, [paths[0]], c["options"], events=[])
        c["result"] = attempt(lambda: [str(x) for x in a._result_outputs(pathlib.Path(paths[0]), 2, subs)])
        base = outputs_with(paths[0], c["options"], p2, subs, drop_missing=True)
        all_w = outputs_with(paths[0], c["options"], p2, subs, drop_missing=True, d19=True)
        if all_w != base:
            c["d"] = ["D11", "D19"]
            c["wanted"] = all_w
        else:
            c["d"] = "D11"
            c["wanted"] = base
        C.append(c)
    return C


# =====================================================================
# Group: command  (M4)
# =====================================================================
def command_result(cmd):
    args = [str(x) for x in cmd]
    return {"args": args, "logged": " ".join(args), "copied": " ".join(args)}


def d5_wanted(result):
    # D5 wanted: Windows command-line quoting as CommandLineToArgvW undoes it.
    return {"copied": subprocess.list2cmdline(result["args"])}


def plan_from_probe(pn, action="1", track=None):
    p = probe_copy(pn)
    return plan_audio_for(p, action, track)


def subplan_from_probe(pn, action="copy", track=None):
    p = probe_copy(pn)
    return plan_subs_for(p, action, track)


def contains_space_quote_ish(args):
    return subprocess.list2cmdline(args) != " ".join(args)


def extract_entries_json(entries):
    return [{"args": [str(x) for x in cmd], "out": str(out)} for cmd, out in entries]


def build_command():
    C = []
    def add(name, fields, res_args, new_args=None):
        res = command_result(res_args)
        c = {"name": name, "ffmpeg": FFMPEG}
        c.update(fields)
        c["result"] = res
        # Every command includes the default ffmpeg path with a space, so D5 always changes copied.
        old_args = res["args"]
        new_list = [str(x) for x in new_args] if new_args is not None else None
        base_changed = new_list is not None and new_list != old_args
        base = new_list if base_changed else old_args
        final_args = d25_args(base)
        d25_changed = final_args != base
        ids = "D5"
        if base_changed:
            ids = add_d(add_d(ids, "D21"), "D23")
        if d25_changed:
            ids = add_d(ids, "D25")
        c["d"] = ids
        if base_changed or d25_changed:
            c["wanted"] = {"args": final_args, "logged": " ".join(final_args),
                           "copied": subprocess.list2cmdline(final_args)}
        else:
            c["wanted"] = d5_wanted(res)
        C.append(c)

    PO = r"C:\Videos\Plain.mkv"
    SP = r"C:\Videos\My Movie's [Test], Part; 1.mkv"
    JP = r"D:\日本語 folder\Épisode 2.mkv"
    outs = [r"C:\Videos\Plain.fixed.mkv", r"C:\Videos\My Movie's [Test], Part; 1.fixed.mkv",
            r"C:\Videos\Out ] [ ' , ;.mkv"]

    # audio_command: plan, has_subs
    audio_cases = [
        ("cmd_audio_add", "mixed_basic", "1", None, PO, outs[0], True),
        ("cmd_audio_replace", "convert_all", "2", None, SP, outs[1], True),
        ("cmd_audio_default", "audio_7_1", "3", None, JP, outs[2], False),
        ("cmd_audio_strip", "mixed_basic", "4", None, PO, outs[0], False),
        ("cmd_audio_keep_one", "mixed_basic", "5", 2, PO, outs[0], True),
        ("cmd_audio_only_converted", "convert_all", "6", None, PO, outs[0], True),
        ("cmd_audio_convert_one", "languages_titles", "7", 3, PO, outs[0], True),
        ("cmd_audio_empty_plan", "all_non_convert", "6", None, PO, outs[0], False),
    ]
    for name, pn, action, track, path, out, has_subs in audio_cases:
        p = probe_copy(pn)
        plan = attempt(lambda: plan_audio_for(p, action, track))
        if isinstance(plan, dict) and "error" in plan:
            raise RuntimeError((name, plan))
        subs = [s for s in p["streams"] if s["codec_type"] == "subtitle"]
        # What the original goes by is whether the list is empty, so that is what the case says.
        has_subs = has_subs and bool(subs)
        audios = [s for s in p["streams"] if s["codec_type"] == "audio"]
        plan_new, d23 = d23_plan(plan, audios)
        sub_arg = subs if has_subs else []
        res = o.build_audio_command(path, out, plan, sub_arg)
        if d23:
            with d21_patch():
                res_new = o.build_audio_command(path, out, plan_new, sub_arg)
        else:
            res_new = None
        add(name, {"kind": "audio", "path": path, "out": out, "plan": plan_new,
                   "has_subs": has_subs}, res, res_new)

    # combined_command: subtitle_plan None / [] / list
    comb_cases = [
        ("cmd_comb_copy_subs", "mixed_basic", "1", None, "copy", None, PO, "C:\\Videos\\a.av.mkv"),
        ("cmd_comb_remove_subs", "convert_all", "2", None, "remove_all", None, SP, "C:\\Videos\\b.av.mkv"),
        ("cmd_comb_ass_to_srt", "subtitle_codecs", "1", None, "ass_to_srt", None, PO, "C:\\Videos\\c.av.mkv"),
        ("cmd_comb_text_to_srt", "subtitle_codecs", "1", None, "text_to_srt", None, PO, "C:\\Videos\\d.av.mkv"),
        ("cmd_comb_keep_one", "languages_titles", "1", None, "keep_one", 1, JP, "C:\\Videos\\e.av.mkv"),
        ("cmd_comb_burn_action_plan", "subtitle_codecs", "1", None, "burn", None, PO, "C:\\Videos\\f.av.mkv"),
        ("cmd_comb_empty_audio_plan", "all_non_convert", "6", None, "copy", None, PO, "C:\\Videos\\g.av.mkv"),
    ]
    for name, pn, aact, atrack, sact, strack, path, out in comb_cases:
        p = probe_copy(pn)
        ap = plan_audio_for(p, aact, atrack)
        if sact == "copy":
            sp = None
        elif sact == "remove_all":
            sp = []
        else:
            sp = plan_subs_for(p, sact, strack)
        audios = [s for s in p["streams"] if s["codec_type"] == "audio"]
        ap_new, d23 = d23_plan(ap, audios)
        res = o.build_combined_command(path, out, ap, sp)
        if d23:
            with d21_patch():
                res_new = o.build_combined_command(path, out, ap_new, sp)
        else:
            res_new = None
        add(name, {"kind": "combined", "path": path, "out": out,
                   "audio_plan": ap_new, "subtitle_plan": sp}, res, res_new)

    # subtitle_command / remove_command
    sub_cases = [
        ("cmd_subs_ass", "subtitle_codecs", "ass_to_srt", None, PO, "C:\\Videos\\s.subsfix.mkv"),
        ("cmd_subs_text", "subtitle_text_only", "text_to_srt", None, SP, "C:\\Videos\\s.subsfix.mkv"),
        ("cmd_subs_keep", "languages_titles", "keep_one", 1, JP, "C:\\Videos\\s.subsfix.mkv"),
        ("cmd_subs_copy", "subtitle_codecs", "copy", None, PO, "C:\\Videos\\s.subsfix.mkv"),
    ]
    for name, pn, action, track, path, out in sub_cases:
        p = probe_copy(pn)
        sp = plan_subs_for(p, action, track)
        add(name, {"kind": "subtitle", "path": path, "out": out, "plan": sp},
            o.build_subtitle_command(path, out, sp))
    for name, path, out in [
        ("cmd_remove_plain", PO, "C:\\Videos\\s.nosubs.mkv"),
        ("cmd_remove_special", SP, "C:\\Videos\\s.nosubs.mkv"),
    ]:
        add(name, {"kind": "remove", "path": path, "out": out},
            o.build_subtitle_remove_command(path, out))

    # extract_commands
    for name, pn, path in [
        ("cmd_extract_codecs", "subtitle_codecs", PO),
        ("cmd_extract_langs", "languages_titles", SP),
        ("cmd_extract_ass", "subtitle_ass_only", JP),
        ("cmd_extract_images", "subtitle_image_only", PO),
        ("cmd_extract_none", "subtitle_none", PO),
    ]:
        p = probe_copy(pn)
        subs = [s for s in p["streams"] if s["codec_type"] == "subtitle"]
        res = attempt(lambda: extract_entries_json(o.build_subtitle_extract_commands(path, subs)))
        c = {"name": name, "ffmpeg": FFMPEG, "kind": "extract", "path": path,
             "probe": pn, "result": res}
        # extract result has pairs; D5 applies to each args
        if "error" not in res:
            new = extract_entries_json(_dep_extract_entries(path, subs, False, True))
            if new != res:
                c["d"] = ["D5", "D19"]
                c["wanted"] = {"extract": new,
                               "copied": [subprocess.list2cmdline(x["args"]) for x in new]}
            else:
                c["d"] = "D5"
                c["wanted"] = {"copied": [subprocess.list2cmdline(x["args"]) for x in res]}
        C.append(c)
    # D11 extract: streams without codec_name are dropped; kept streams keep i.
    for name, pn, path in [
        ("cmd_extract_missing_codec", "missing_codec", PO),
        ("cmd_extract_null_codec", "null_codec", PO),
        ("cmd_extract_mixed_missing_codec", "mixed_subtitle_codec", PO),
        ("cmd_extract_mixed_missing_codec_last", "mixed_subtitle_codec_last", PO),
    ]:
        p = probe_copy(pn)
        subs = [s for s in p["streams"] if s["codec_type"] == "subtitle"]
        res = attempt(lambda: extract_entries_json(o.build_subtitle_extract_commands(path, subs)))
        base = attempt(lambda: extract_entries_json(_dep_extract_entries(path, subs, True, False)))
        wanted = attempt(lambda: extract_entries_json(_dep_extract_entries(path, subs, True, True)))
        d = "D11"
        if wanted != base:
            d = ["D11", "D19"]
        else:
            wanted = base
        c = {"name": name, "ffmpeg": FFMPEG, "kind": "extract", "path": path,
             "probe": pn, "result": res, "d": d, "wanted": wanted}
        C.append(c)

    # crop_command: selected streams empty vs non-empty
    for name, path, out, start, end, streams in [
        ("cmd_crop_none", PO, "C:\\Videos\\p.crop.mkv", "00:00:00", "00:01:00", None),
        ("cmd_crop_empty", PO, "C:\\Videos\\p.crop.mkv", "00:00:00", "00:01:00", []),
        ("cmd_crop_subset", SP, "C:\\Videos\\p.crop.mkv", "00:00:05", "00:01:30", [0, 2, 4]),
        ("cmd_crop_one", JP, "C:\\Videos\\p.crop.mkv", "1:02:03.5", "1:05:00", [1]),
    ]:
        res = o.build_crop_command(path, out, start, end, streams)
        add(name, {"kind": "crop", "path": path, "out": out, "start": start,
                   "end": end, "streams": streams or []}, res)
    return C


# =====================================================================
# Group: burn  (M5)
# =====================================================================
def build_burn():
    C = []

    def add(name, fields, res_args, new_args=None):
        res = command_result(res_args)
        c = {"name": name, "ffmpeg": FFMPEG}
        c.update(fields)
        c["result"] = res
        # D1 (SPEC 4 table): mastering/CLL bsf, 8-bit video, image subtitle, or ' in the path.
        args = res["args"]
        video_probe = probe_copy(fields["video"])
        vs = [s for s in video_probe["streams"] if s["codec_type"] == "video"][0]
        d1 = (
            any("master_display" in a or "max_cll" in a for a in args)
            or "10" not in vs.get("pix_fmt", "")
            or fields["sub_codec"] in ("hdmv_pgs_subtitle", "dvb_subtitle", "dvd_subtitle")
            or "'" in fields["path"]
        )
        d = ["D1", "D5"] if d1 else "D5"
        new_list = [str(x) for x in new_args] if new_args is not None else None
        if new_list is not None and new_list != args:
            d = add_d(add_d(d, "D21"), "D23")
            c["wanted"] = {"args": new_list, "logged": " ".join(new_list),
                           "copied": subprocess.list2cmdline(new_list)}
        else:
            # The D5 quoting is known for every command; D1's repaired filter chain
            # is chosen by T10, so this wanted holds only the D5 copied value.
            c["wanted"] = {"copied": subprocess.list2cmdline(args)}
        c["d"] = d
        C.append(c)

    PO = r"C:\Videos\Plain.mkv"
    SP = r"C:\Videos\My Movie's [Test], Part; 1.mkv"
    AP = r"C:\Videos\It's a [Test], Part; 1.mkv"

    # cq_of cases: derive through the original _run_subtitle burn validation.
    for text in ["0", "51", "-1", "52", "15", "20", "abc", " 7 ", "15.5", "", "+5", "007"]:
        val = orig_cq(text)
        C.append({"name": "cq_" + (text.strip().replace(" ", "_").replace("+", "plus") or "empty").replace("-", "neg"),
                  "kind": "cq", "text": text, "result": val})

    # burn subtitle and combined
    burn_cases = [
        # name, kind, probe(video), sub_codec, track, path, out, cq, audio_probe/action
        ("burn_sub_text_sdr", "subtitle", "sdr_8bit", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_text_hdr", "subtitle", "hdr10_no_mastering", "subrip", 0, PO, "C:\\Videos\\o.burned.mkv", 17, None),
        ("burn_sub_text_mastering", "subtitle", "hdr10_mastering", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_image_pgs", "subtitle", "hdr10_mastering", "hdmv_pgs_subtitle", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_image_dvb", "subtitle", "sdr_8bit", "dvb_subtitle", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_image_dvd", "subtitle", "sdr_8bit", "dvd_subtitle", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_path_quote", "subtitle", "sdr_8bit", "ass", 0, AP, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_path_space", "subtitle", "hdr10_no_mastering", "ass", 0, SP, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_hlg", "subtitle", "hdr_hlg", "subrip", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_unknown_colors", "subtitle", "hdr_unknown_values", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_partial_colors", "subtitle", "hdr_partial_values", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_dovi", "subtitle", "dovi_hdr10", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_fractions", "subtitle", "hdr10_fractions", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_numbers", "subtitle", "hdr10_numbers", "subrip", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_missing", "subtitle", "hdr10_missing", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_broken", "subtitle", "hdr10_broken", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_zero_denom", "subtitle", "hdr10_zero_denom", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_no_side_data", "subtitle", "hdr10_no_side_data", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 20, None),
        ("burn_sub_relative_path", "subtitle", "hdr10_no_mastering", "ass", 0, "relative.mkv", "out.mkv", 20, None),
        ("burn_sub_cq_0", "subtitle", "hdr10_no_mastering", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 0, None),
        ("burn_sub_cq_51", "subtitle", "hdr10_no_mastering", "ass", 0, PO, "C:\\Videos\\o.burned.mkv", 51, None),
        ("burn_comb_copy", "combined", "hdr10_no_mastering", "ass", 0, PO, "C:\\Videos\\o.av.burned.mkv", 20, ("convert_all", "1")),
        ("burn_comb_eac3", "combined", "hdr10_mastering", "subrip", 0, SP, "C:\\Videos\\o.av.burned.mkv", 15, ("audio_7_1", "3")),
        ("burn_comb_image", "combined", "dovi_hdr10", "hdmv_pgs_subtitle", 0, PO, "C:\\Videos\\o.av.burned.mkv", 25, ("mixed_basic", "2")),
        ("burn_comb_quote_path", "combined", "sdr_8bit", "ass", 0, AP, "C:\\Videos\\o.av.burned.mkv", 20, ("mixed_basic", "5")),
        ("burn_comb_empty_audio", "combined", "hdr_hlg", "ass", 0, PO, "C:\\Videos\\o.av.burned.mkv", 20, ("all_non_convert", "6")),
        ("burn_comb_fractions", "combined", "hdr10_fractions", "subrip", 0, PO, "C:\\Videos\\o.av.burned.mkv", 20, ("audio_channels", "4")),
        ("burn_comb_broken", "combined", "hdr10_broken", "ass", 0, PO, "C:\\Videos\\o.av.burned.mkv", 20, ("all_non_convert", "1")),
    ]
    for name, kind, vpn, codec, track, path, out, cq, ainfo in burn_cases:
        vp = probe_copy(vpn)
        vs = [s for s in vp["streams"] if s["codec_type"] == "video"][0]
        if kind == "subtitle":
            res = o.build_subtitle_burn_command(path, out, track, codec, vs, cq)
            fields = {"kind": "subtitle", "path": path, "out": out, "track": track,
                      "sub_codec": codec, "video": vpn, "cq": cq}
            add(name, fields, res)
        else:
            apn, aact = ainfo
            ap_in = probe_copy(apn)
            ap = plan_audio_for(ap_in, aact, None)
            audios = [s for s in ap_in["streams"] if s["codec_type"] == "audio"]
            ap_new, d23 = d23_plan(ap, audios)
            res = o.build_combined_burn_command(path, out, ap, track, codec, vs, cq)
            if d23:
                with d21_patch():
                    res_new = o.build_combined_burn_command(path, out, ap_new, track, codec, vs, cq)
            else:
                res_new = None
            fields = {"kind": "combined", "path": path, "out": out, "track": track,
                      "sub_codec": codec, "video": vpn, "audio_plan": ap_new, "cq": cq}
            add(name, fields, res, res_new)
    return C


def orig_cq(text):
    """Apply the original's burn CQ validation in _run_subtitle (py:3243-3246)."""
    p = probe_copy("hdr10_no_mastering")
    opts = norm_options({"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0,
                         "subtitle_crf": text, "dry": True}, p)
    events = []
    a, opts, events = make_app(p, 2, [r"C:\Videos\Plain.mkv"], opts, events=events)
    with_existing([])
    o.probe_mkv = lambda path: p
    a.jobs = a._prepare_jobs(2)
    reset_for_run(a, opts, events)
    o.MKVToolkitApp._run_subtitle(a)
    cmd = a._cmd_holder[0].split(" ")
    return int(cmd[cmd.index("-cq") + 1])


def reset_for_run(a, opts, events):
    """Put a stand-in app in the state _process leaves before the worker starts."""
    a.active_tab = opts["tab"]
    a.active_job_index = 0
    a.run_options = run_options_of(opts)
    a.log.visible = False
    a.log.events = events
    a._cancelled = False
    a._proc_holder = [None]
    a._cmd_holder = [""]
    a.processing = True
    a.progress_var = Any()
    a.progress_label = Any()
    a.progress_bar = Any()
    a._update_result = lambda *args, **kwargs: None
    a.status_bar = Any()
    a.status_var = types.SimpleNamespace(set=lambda t: events.append({"type": "status", "text": t}))
    def set_progress(pct, _a=a, _events=events):
        p = max(0.0, min(float(pct), 100.0))
        _events.append({"type": "pct", "job": _a.active_job_index, "percent": p})
    a._set_progress = set_progress
    orig_finish = o.MKVToolkitApp._finish
    def finish_wrapper(success, msg, _a=a, _events=events):
        _events.append({"type": "finish", "success": bool(success), "msg": msg})
        return orig_finish(_a, success, msg)
    a._finish = finish_wrapper


def resolve_probe_entry(entry, transform=None, cancel_cb=None):
    if isinstance(entry, str):
        p = probe_copy(entry)
        return transform(p) if transform else p
    if isinstance(entry, dict):
        if entry.get("cancel") and cancel_cb is not None:
            cancel_cb()
        if "error" in entry:
            raise RuntimeError(entry["error"])
        if "probe_exit" in entry:
            raise subprocess.CalledProcessError(int(entry["probe_exit"]), ["ffprobe"])
        if "probe" in entry:
            p = probe_copy(entry["probe"])
            return transform(p) if transform else p
    raise RuntimeError(f"bad probe entry {entry!r}")


class FakeStderr:
    def __init__(self, outcome, cancel):
        self.lines = list(outcome.get("lines", []))
        self.status = outcome.get("status", "ok")
        self.cancel_after = outcome.get("cancel_after", len(self.lines))
        self.cancel = cancel
        self.i = 0
        self.triggered = False
    def __iter__(self):
        return self
    def __next__(self):
        if self.status == "cancel":
            if self.i >= len(self.lines) or self.i >= self.cancel_after:
                if not self.triggered:
                    self.triggered = True
                    self.cancel()
                raise StopIteration
        if self.i < len(self.lines):
            line = self.lines[self.i]
            self.i += 1
            return line
        raise StopIteration


class FakePopen:
    def __init__(self, cmd, outcome, cancel_cb):
        self.cmd = list(cmd)
        self.outcome = outcome
        self.cancel_cb = cancel_cb
        self.returncode = None
        self.killed = False
        self.cancel_done = False
        self.stderr = FakeStderr(outcome, self._do_cancel)
    def _do_cancel(self):
        if self.cancel_cb:
            self.cancel_cb()
    def poll(self):
        return self.returncode
    def kill(self):
        self.killed = True
        if self.returncode is None:
            self.returncode = int(self.outcome.get("code") or 1)
    def wait(self):
        if self.returncode is None:
            if self.outcome.get("status", "ok") == "ok":
                self.returncode = int(self.outcome.get("code") or 0)
            else:
                self.returncode = int(self.outcome.get("code") or 1)
        if self.outcome.get("cancel_at_end") and not self.cancel_done:
            # Cancel arrives as ffmpeg finishes with 0: poll() is 0, so the
            # original _cancel sets _cancelled without kill().
            self.cancel_done = True
            self._do_cancel()
        return self.returncode


class PopenFactory:
    def __init__(self, outcomes, cancel_cb):
        self.outcomes = outcomes
        self.cancel_cb = cancel_cb
        self.i = 0
    def __call__(self, cmd, *args, **kwargs):
        if self.i >= len(self.outcomes):
            raise RuntimeError(f"no scripted outcome for command #{self.i}")
        out = self.outcomes[self.i]
        self.i += 1
        if out.get("status") == "no_program":
            raise FileNotFoundError(out.get("message", "program not found"))
        return FakePopen(cmd, out, self.cancel_cb)


def norm_outcome(out):
    if isinstance(out, str):
        out = {"status": out}
    d = {
        "status": out.get("status", "ok"),
        "lines": list(out.get("lines", [])),
        "code": out.get("code"),
    }
    if d["code"] is None:
        d["code"] = 0 if d["status"] == "ok" else (None if d["status"] == "no_program" else 1)
    if "message" in out:
        d["message"] = out["message"]
    if "cancel_after" in out:
        d["cancel_after"] = out["cancel_after"]
    if out.get("cancel_at_end"):
        d["cancel_at_end"] = True
    return d


def canon_job(j):
    return {
        "path": str(j["path"]),
        "state": j["state"],
        "reason": j.get("reason", ""),
        "warning": j.get("warning", ""),
        "tracks": j.get("tracks", ""),
        "output": j.get("output", ""),
    }


def result_outputs(path, opts, probe_obj):
    opts = norm_options(opts, probe_obj)
    a, _, _ = make_app(probe_obj, opts["tab"], [path], opts, events=[])
    subs = [s for s in probe_obj.get("streams", []) if s["codec_type"] == "subtitle"]
    return attempt(lambda: [str(x) for x in a._result_outputs(pathlib.Path(path), opts["tab"], subs)])


def build_jobs():
    C = []
    PO = r"C:\Videos\Plain.mkv"
    SP = r"C:\Videos\My Movie's [Test], Part; 1.mkv"
    JP = r"D:\日本語 folder\Épisode 2.mkv"
    FIRST = r"C:\Videos\First.mkv"

    def run_prepare_once(path, probe_name, first_name, opts_n, existing,
                         probe_error=None, transform=None, extract_flags=None, f8=False):
        p = probe_copy(probe_name) if probe_name else None
        f = probe_copy(first_name)
        if transform:
            if p is not None:
                p = transform(p)
            f = transform(f)
        if opts_n["tab"] == 1 and p is not None:
            # crop checks the preview probe
            f = p
        events = []
        if opts_n["tab"] == 1:
            files = [path]
            info = f
        else:
            files = [FIRST, path] if path != FIRST else [r"C:\Videos\First2.mkv", path]
            info = f
        a, _, _ = make_app(info, opts_n["tab"], files, opts_n, events=events)
        with_existing(existing)
        def probe_fn(pth):
            if str(pth) == path:
                if probe_error is not None:
                    if probe_error.get("kind") == "called":
                        raise subprocess.CalledProcessError(int(probe_error.get("code", 1)), ["ffprobe"])
                    raise RuntimeError(probe_error["message"])
                return probe_copy(probe_name) if not transform else transform(probe_copy(probe_name))
            raise RuntimeError("unexpected probe " + str(pth))
        o.probe_mkv = probe_fn
        ctx = extract_dep_patch(*extract_flags) if extract_flags else nullcontext()
        with ctx:
            if f8:
                saved_prepare = o.MKVToolkitApp._prepare_jobs
                o.MKVToolkitApp._prepare_jobs = _f8_prepare_jobs
                try:
                    res = attempt(lambda: a._prepare_jobs(opts_n["tab"]))
                finally:
                    o.MKVToolkitApp._prepare_jobs = saved_prepare
            else:
                res = attempt(lambda: a._prepare_jobs(opts_n["tab"]))
        if isinstance(res, dict) and "error" in res:
            return res
        job = res[0] if opts_n["tab"] == 1 else res[1]
        return canon_job(job)

    def add(name, path, probe_name, first_name, opts, existing=None,
            d=None, wanted_override=None, probe_error=None):
        f = probe_copy(first_name)
        opts_n = norm_options(opts, f)
        if existing is None:
            existing = []
        jobres = run_prepare_once(path, probe_name, first_name, opts_n, existing,
                                  probe_error=probe_error)
        c = {"name": name, "path": path, "probe": probe_name, "first": first_name,
             "options": opts_n, "existing": list(existing), "result": jobres}
        if probe_error is not None:
            c["probe_error"] = probe_error
        extract_case = opts_n["tab"] == 2 and opts_n["subtitle_action"] == "extract"
        if d is not None:
            c["d"] = d
            if d == "D11" and wanted_override is None:
                if extract_case:
                    base = run_prepare_once(
                        path, probe_name, first_name, opts_n, existing,
                        probe_error=probe_error, extract_flags=(True, False))
                    all_w = run_prepare_once(
                        path, probe_name, first_name, opts_n, existing,
                        probe_error=probe_error, extract_flags=(True, True))
                    if all_w != base:
                        c["d"] = add_d("D11", "D19")
                        wanted_override = all_w
                    else:
                        wanted_override = base
                else:
                    wanted_override = run_prepare_once(
                        path, probe_name, first_name, opts_n, existing,
                        probe_error=probe_error, transform=d11_normalize)
            c["wanted"] = wanted_override
        elif extract_case and probe_error is None:
            new = run_prepare_once(
                path, probe_name, first_name, opts_n, existing,
                probe_error=probe_error, extract_flags=(False, True))
            if new != jobres:
                c["d"] = "D19"
                c["wanted"] = new
        if "d" not in c and probe_error is None:
            f8res = run_prepare_once(path, probe_name, first_name, opts_n, existing,
                                     probe_error=probe_error, f8=True)
            if f8res != jobres:
                c["d"] = "D24"
                c["wanted"] = f8res
        C.append(c)

    # helper to get outputs for existing
    def outs(path, opts, probe_name):
        return result_outputs(path, opts, probe_copy(probe_name))

    base = {"tab": 0}
    # ---- Audio tab ----
    add("job_audio_ready", PO, "mixed_basic", "mixed_basic", {"tab": 0})
    add("job_audio_dry_exists_ready", PO, "mixed_basic", "mixed_basic", {"tab": 0, "dry": True},
        existing=outs(PO, {"tab": 0}, "mixed_basic"))
    add("job_audio_output_exists", PO, "mixed_basic", "mixed_basic", {"tab": 0},
        existing=outs(PO, {"tab": 0}, "mixed_basic"))
    add("job_audio_normal_special_path", SP, "mixed_basic", "mixed_basic", {"tab": 0})
    add("job_audio_fraction_duration", JP, "duration_fraction", "duration_fraction", {"tab": 0})
    add("job_audio_missing_duration", PO, "duration_missing", "duration_missing", {"tab": 0})
    add("job_audio_nonnumeric_duration", PO, "duration_nonnumeric", "duration_nonnumeric", {"tab": 0})
    add("job_audio_no_supported_a1", PO, "all_non_convert", "all_non_convert", {"tab": 0, "audio_action": "1"})
    add("job_audio_no_supported_a4", PO, "all_non_convert", "all_non_convert", {"tab": 0, "audio_action": "4"})
    add("job_audio_no_supported_a6", PO, "all_non_convert", "all_non_convert", {"tab": 0, "audio_action": "6"})
    add("job_audio_no_supported_no_audio", PO, "no_audio", "no_audio", {"tab": 0, "audio_action": "1"})
    add("job_audio_precedence_no_supported_over_exists", PO, "all_non_convert", "all_non_convert",
        {"tab": 0, "audio_action": "1"}, existing=outs(PO, {"tab": 0, "audio_action": "1"}, "all_non_convert"))
    add("job_audio_plan_empty_a4", PO, "audio_only_convertible", "audio_only_convertible",
        {"tab": 0, "audio_action": "4"})
    add("job_audio_plan_empty_a4_dry", PO, "audio_only_convertible", "audio_only_convertible",
        {"tab": 0, "audio_action": "4", "dry": True})
    add("job_audio_keep_none", PO, "mixed_basic", "mixed_basic",
        {"tab": 0, "audio_action": "5", "audio_track": -1})
    add("job_audio_keep_valid", PO, "mixed_basic", "mixed_basic",
        {"tab": 0, "audio_action": "5", "audio_track": 2})
    add("job_audio_keep_out_of_range", PO, "mixed_basic", "mixed_basic",
        {"tab": 0, "audio_action": "5", "audio_track": 9})
    add("job_audio_convert_one_valid", PO, "mixed_basic", "mixed_basic",
        {"tab": 0, "audio_action": "7", "audio_track": 1})
    add("job_audio_track_differs", PO, "convert_all", "mixed_basic",
        {"tab": 0, "audio_action": "5", "audio_track": 0})
    add("job_audio_track_same_different_file", SP, "languages_titles", "languages_titles",
        {"tab": 0, "audio_action": "5", "audio_track": 2})
    add("job_audio_probe_error_prepare", PO, None, "mixed_basic", {"tab": 0},
        probe_error={"kind": "error", "message": "probe boom"})
    add("job_audio_probe_exit_prepare", PO, None, "mixed_basic", {"tab": 0},
        probe_error={"kind": "called", "code": 2})
    add("job_audio_all_streams_missing_codec", PO, "mixed_missing_codec", "mixed_missing_codec",
        {"tab": 0, "audio_action": "1"}, d="D11")
    add("job_audio_null_codec", PO, "mixed_null_codec", "mixed_null_codec",
        {"tab": 0, "audio_action": "1"}, d="D11")
    add("job_audio_empty_probe", PO, "empty", "empty", {"tab": 0})
    add("job_audio_subs_only", PO, "subs_only", "subs_only", {"tab": 0})

    # ---- Subtitle tab ----
    add("job_sub_ass_ready", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    add("job_sub_ass_dry_exists_ready", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "ass_to_srt", "dry": True},
        existing=outs(PO, {"tab": 2, "subtitle_action": "ass_to_srt"}, "subtitle_codecs"))
    add("job_sub_ass_output_exists", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "ass_to_srt"},
        existing=outs(PO, {"tab": 2, "subtitle_action": "ass_to_srt"}, "subtitle_codecs"))
    add("job_sub_no_subs_ass", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    add("job_sub_no_subs_text", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "text_to_srt"})
    add("job_sub_no_subs_extract", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "extract"})
    add("job_sub_no_subs_remove", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "remove_all"})
    add("job_sub_no_ass", PO, "subtitle_text_only", "subtitle_text_only",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    add("job_sub_no_ass_image", PO, "subtitle_image_only", "subtitle_image_only",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    add("job_sub_no_text", PO, "subtitle_image_only", "subtitle_image_only",
        {"tab": 2, "subtitle_action": "text_to_srt"})
    add("job_sub_text_ready", PO, "subtitle_text_only", "subtitle_text_only",
        {"tab": 2, "subtitle_action": "text_to_srt"})
    add("job_sub_keep_valid", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 3})
    add("job_sub_keep_none", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": -1})
    add("job_sub_keep_differs", PO, "subtitle_ass_only", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 2})
    add("job_sub_precedence_track_over_nosubs", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 0})
    add("job_sub_burn_valid_dovi_warn", PO, "dovi_hdr10", "dovi_hdr10",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0})
    add("job_sub_burn_valid_no_dovi", PO, "hdr10_no_mastering", "hdr10_no_mastering",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0, "subtitle_crf": "20"})
    add("job_sub_burn_track_differs_but_warns", PO, "dovi_hdr10", "dovi_hdr10",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 5})
    add("job_sub_burn_no_video", PO, "no_video", "no_video",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0})
    add("job_sub_burn_no_subs_track_differs", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0})
    add("job_sub_remove_all_ready", PO, "subtitle_none", "subtitle_none",
        {"tab": 2, "subtitle_action": "remove_all"})
    add("job_sub_remove_all_exists", PO, "subtitle_codecs", "subtitle_codecs",
        {"tab": 2, "subtitle_action": "remove_all"},
        existing=outs(PO, {"tab": 2, "subtitle_action": "remove_all"}, "subtitle_codecs"))
    add("job_sub_extract_ready", PO, "subtitle_ass_only", "subtitle_ass_only",
        {"tab": 2, "subtitle_action": "extract"})
    add("job_sub_extract_exists_one", PO, "subtitle_ass_only", "subtitle_ass_only",
        {"tab": 2, "subtitle_action": "extract"},
        existing=outs(PO, {"tab": 2, "subtitle_action": "extract"}, "subtitle_ass_only")[:1])
    add("job_sub_extract_missing_codec", PO, "missing_subtitle_codec", "missing_subtitle_codec",
        {"tab": 2, "subtitle_action": "extract"}, d="D11")
    add("job_sub_extract_null_codec", PO, "null_codec", "null_codec",
        {"tab": 2, "subtitle_action": "extract"}, d="D11")
    add("job_sub_extract_mixed_missing_codec", PO, "mixed_subtitle_codec", "mixed_subtitle_codec",
        {"tab": 2, "subtitle_action": "extract"}, d="D11")
    add("job_sub_extract_mixed_missing_codec_last", PO, "mixed_subtitle_codec_last",
        "mixed_subtitle_codec_last", {"tab": 2, "subtitle_action": "extract"}, d="D11")
    add("job_sub_missing_codec_ass", PO, "missing_codec", "missing_codec",
        {"tab": 2, "subtitle_action": "ass_to_srt"})

    # ---- Combined tab ----
    add("job_comb_copy_ready", PO, "mixed_basic", "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "copy"})
    add("job_comb_copy_exists", PO, "mixed_basic", "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "copy"},
        existing=outs(PO, {"tab": 3, "combined_subtitle_action": "copy"}, "mixed_basic"))
    add("job_comb_burn_dovi_warn", PO, "dovi_hdr10", "dovi_hdr10",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 0})
    add("job_comb_burn_track_differs_warn", PO, "dovi_hdr10", "dovi_hdr10",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 3})
    add("job_comb_burn_no_video", PO, "no_video", "no_video",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 0})
    add("job_comb_keep_valid", PO, "languages_titles", "languages_titles",
        {"tab": 3, "combined_subtitle_action": "keep_one", "combined_subtitle_track": 0})
    add("job_comb_keep_none", PO, "languages_titles", "languages_titles",
        {"tab": 3, "combined_subtitle_action": "keep_one", "combined_subtitle_track": -1})
    add("job_comb_keep_no_subs", PO, "subtitle_none", "subtitle_none",
        {"tab": 3, "combined_subtitle_action": "keep_one", "combined_subtitle_track": 0})
    add("job_comb_ass_no_check_text_only", PO, "subtitle_text_only", "subtitle_text_only",
        {"tab": 3, "combined_subtitle_action": "ass_to_srt"})
    add("job_comb_text_no_check_image_only", PO, "subtitle_image_only", "subtitle_image_only",
        {"tab": 3, "combined_subtitle_action": "text_to_srt"})
    add("job_comb_audio_no_supported_not_checked", PO, "all_non_convert", "all_non_convert",
        {"tab": 3, "combined_audio_action": "1"})
    add("job_comb_audio_plan_empty", PO, "all_non_convert", "all_non_convert",
        {"tab": 3, "combined_audio_action": "6"})
    add("job_comb_audio_plan_empty_exists", PO, "all_non_convert", "all_non_convert",
        {"tab": 3, "combined_audio_action": "6"},
        existing=outs(PO, {"tab": 3, "combined_audio_action": "6"}, "all_non_convert"))
    add("job_comb_precedence_sub_over_audio_reason", PO, "all_non_convert", "all_non_convert",
        {"tab": 3, "combined_audio_action": "6", "combined_subtitle_action": "keep_one",
         "combined_subtitle_track": 0}, existing=outs(PO, {"tab": 3, "combined_audio_action": "6", "combined_subtitle_action": "keep_one", "combined_subtitle_track": 0}, "all_non_convert"))
    add("job_comb_audio_track_differs", PO, "convert_all", "mixed_basic",
        {"tab": 3, "combined_audio_action": "5", "combined_audio_track": 0})
    add("job_comb_audio_track_none", PO, "mixed_basic", "mixed_basic",
        {"tab": 3, "combined_audio_action": "5", "combined_audio_track": -1})
    add("job_comb_dry_exists", PO, "mixed_basic", "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "copy", "dry": True},
        existing=outs(PO, {"tab": 3, "combined_subtitle_action": "copy"}, "mixed_basic"))
    add("job_comb_missing_codec_audio_a1", PO, "mixed_missing_codec", "mixed_missing_codec",
        {"tab": 3, "combined_audio_action": "1"}, d="D11")

    # ---- Crop tab ----
    crop_ok = {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"}
    add("job_crop_ready", PO, "mixed_basic", "mixed_basic", crop_ok)
    add("job_crop_dry_exists_ready", PO, "mixed_basic", "mixed_basic",
        {**crop_ok, "dry": True}, existing=outs(PO, crop_ok, "mixed_basic"))
    add("job_crop_output_exists", PO, "mixed_basic", "mixed_basic", crop_ok,
        existing=outs(PO, crop_ok, "mixed_basic"))
    add("job_crop_bad_start", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "abc", "crop_end": "00:00:15"})
    add("job_crop_end_before_start", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "00:00:15", "crop_end": "00:00:15"})
    add("job_crop_no_streams", PO, "mixed_basic", "mixed_basic",
        {**crop_ok, "crop_streams": []})
    add("job_crop_end_exceeds", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "02:00:00"})
    add("job_crop_precedence_bad_time_wins", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "x", "crop_end": "00:00:15", "crop_streams": []})
    add("job_crop_precedence_no_streams_over_exceeds", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "02:00:00", "crop_streams": []})
    add("job_crop_empty_duration_exceeds", PO, "duration_empty", "duration_empty",
        {"tab": 1, "crop_start": "00:00:00", "crop_end": "00:00:05"})
    add("job_crop_missing_duration_exceeds", PO, "duration_missing", "duration_missing",
        {"tab": 1, "crop_start": "00:00:00", "crop_end": "00:00:05"})
    add("job_crop_zero_duration_exceeds", PO, "duration_zero", "duration_zero",
        {"tab": 1, "crop_start": "00:00:00", "crop_end": "00:00:05"})
    add("job_crop_negative_duration_exceeds", PO, "duration_negative", "duration_negative",
        {"tab": 1, "crop_start": "00:00:00", "crop_end": "00:00:05"})
    add("job_crop_nonnumeric_duration_error", PO, "duration_nonnumeric", "duration_nonnumeric",
        {"tab": 1, "crop_start": "00:00:00", "crop_end": "00:00:05"})
    add("job_crop_subset_streams", PO, "mixed_basic", "mixed_basic",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15", "crop_streams": [0, 2]})
    add("job_crop_no_video_ok", PO, "no_video", "no_video",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"})
    add("job_crop_attachments", PO, "attachments", "attachments",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15", "crop_streams": [0, 3, 4]})

    # D13 crop time cases
    d13_cases = [
        ("job_crop_d13_underscore", {"tab": 1, "crop_start": "1_0", "crop_end": "00:00:20"}),
        ("job_crop_d13_inf", {"tab": 1, "crop_start": "00:00:00", "crop_end": "inf"}),
        ("job_crop_d13_nan", {"tab": 1, "crop_start": "nan", "crop_end": "00:00:20"}),
    ]
    for name, opts in d13_cases:
        p = probe_copy("mixed_basic")
        opts_n = norm_options(opts, p)
        old = run_prepare_once(PO, "mixed_basic", "mixed_basic", opts_n, [])
        # wanted: the original with D13's parse_time_to_seconds (nan/inf/1_0 rejected)
        o.parse_time_to_seconds = _d13_parse
        try:
            new = run_prepare_once(PO, "mixed_basic", "mixed_basic", opts_n, [])
        finally:
            o.parse_time_to_seconds = _ORIG_PARSE_TIME
        C.append({"name": name, "path": PO, "probe": "mixed_basic", "first": "mixed_basic",
                  "options": opts_n, "existing": [], "result": old,
                  "d": "D13", "wanted": new})
    return C


# =====================================================================
# Group: summary  (M8)
# =====================================================================
def build_summary():
    C = []
    PO = r"C:\Videos\Plain.mkv"
    SP = r"C:\Videos\My Movie's [Test], Part; 1.mkv"
    JP = r"D:\日本語 folder\Épisode 2.mkv"

    def summary_of(path, probe_name, opts, existing, extract_flags=None):
        if probe_name is None:
            info = None
        else:
            info = probe_copy(probe_name)
        opts_n = norm_options(opts, info if info is not None else {"streams": []})
        events = []
        a, _, _ = make_app(info if info is not None else {"streams": []},
                           opts_n["tab"], [path] if path else [], opts_n, events=events)
        a.current_info = info
        a.current_file = pathlib.Path(path) if path else None
        with_existing(existing)
        ctx = extract_dep_patch(*extract_flags) if extract_flags else nullcontext()
        with ctx:
            res = attempt(lambda: a._result_summary())
        if isinstance(res, dict) and "error" in res:
            return opts_n, res
        return opts_n, {"text": res, "lines": res.split("\n")}

    def add(name, path, probe_name, opts, existing=None, d=None):
        if existing is None:
            existing = []
        opts_n, res = summary_of(path, probe_name, opts, existing)
        c = {"name": name, "path": path, "probe": probe_name, "options": opts_n,
             "existing": list(existing), "result": res}
        if d is not None:
            c["d"] = d
        elif opts_n["tab"] == 2 and opts_n["subtitle_action"] == "extract":
            _, new = summary_of(path, probe_name, opts, existing, extract_flags=(False, True))
            if new != res:
                c["d"] = "D19"
                c["wanted"] = new
        C.append(c)
        return c

    # No file / no probe
    add("summary_no_file_no_probe", None, None, {"tab": 0})
    add("summary_no_probe", PO, None, {"tab": 0})
    add("summary_no_file", None, "mixed_basic", {"tab": 0})

    # Audio tab: all 7 actions, dry and not, existing
    for action in ["1", "2", "3", "4", "5", "6", "7"]:
        track = 1 if action in ("5", "7") else -1
        opts = {"tab": 0, "audio_action": action, "audio_track": track}
        add(f"summary_audio_a{action}", PO, "languages_titles", opts)
        add(f"summary_audio_a{action}_dry", PO, "languages_titles", {**opts, "dry": True})
        if action in ("5", "7"):
            add(f"summary_audio_a{action}_none", PO, "languages_titles",
                {"tab": 0, "audio_action": action, "audio_track": -1})
            add(f"summary_audio_a{action}_bad", PO, "languages_titles",
                {"tab": 0, "audio_action": action, "audio_track": 99})
    add("summary_audio_exists", PO, "mixed_basic", {"tab": 0},
        existing=[r"C:\Videos\Plain.fixed.mkv"])
    add("summary_audio_exists_dry", PO, "mixed_basic", {"tab": 0, "dry": True},
        existing=[r"C:\Videos\Plain.fixed.mkv"])
    add("summary_audio_no_eligible", PO, "all_non_convert", {"tab": 0, "audio_action": "1"})
    add("summary_audio_no_audio", PO, "no_audio", {"tab": 0, "audio_action": "1"})
    add("summary_audio_empty_probe", PO, "empty", {"tab": 0})
    add("summary_audio_titles_quotes", SP, "languages_titles", {"tab": 0, "audio_action": "1"})
    add("summary_audio_duration_missing", PO, "duration_missing", {"tab": 0})
    add("summary_audio_missing_codec_a5", PO, "missing_codec",
        {"tab": 0, "audio_action": "5", "audio_track": 0}, d="D11")
    # fill wanted for that D11 case
    c = [x for x in C if x["name"] == "summary_audio_missing_codec_a5"][0]
    p2 = probe_copy("missing_codec")
    opts_n = norm_options({"tab": 0, "audio_action": "5", "audio_track": 0}, p2)
    events = []
    a, _, _ = make_app(d11_normalize(p2), 0, [PO], opts_n, events=events)
    with_existing([])
    res = a._result_summary()
    c["wanted"] = {"text": res, "lines": res.split("\n")}
    add("summary_audio_missing_codec_a1_no_eligible", PO, "missing_audio_codec",
        {"tab": 0, "audio_action": "1"})

    # Crop tab
    crop = {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"}
    for sel_name, streams in [("all", None), ("video_only", [0]), ("audio_only", [1, 2, 3]),
                              ("subset", [0, 2]), ("none", []), ("attach", [3, 4])]:
        o_opts = dict(crop)
        if streams is not None:
            o_opts["crop_streams"] = streams
        pn = "attachments" if sel_name == "attach" else "mixed_basic"
        if sel_name == "attach":
            o_opts["crop_start"] = "00:00:05"
            o_opts["crop_end"] = "00:00:15"
        add(f"summary_crop_{sel_name}", PO, pn, o_opts)
        add(f"summary_crop_{sel_name}_dry", PO, pn, {**o_opts, "dry": True})
    add("summary_crop_invalid_both", PO, "mixed_basic",
        {"tab": 1, "crop_start": "x", "crop_end": "y"})
    add("summary_crop_end_before_start", PO, "mixed_basic",
        {"tab": 1, "crop_start": "00:00:15", "crop_end": "00:00:05"})
    add("summary_crop_end_exceeds", PO, "mixed_basic",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "02:00:00"})
    add("summary_crop_end_exceeds_dry", PO, "mixed_basic",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "02:00:00", "dry": True})
    add("summary_crop_exists", PO, "mixed_basic", crop,
        existing=[r"C:\Videos\Plain.crop_00-00-05_00-00-15.mkv"])
    add("summary_crop_exists_dry", PO, "mixed_basic", {**crop, "dry": True},
        existing=[r"C:\Videos\Plain.crop_00-00-05_00-00-15.mkv"])
    add("summary_crop_no_colon", PO, "mixed_basic",
        {"tab": 1, "crop_start": "5", "crop_end": "15"})
    add("summary_crop_duration_missing", PO, "duration_missing",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"})
    add("summary_crop_duration_zero", PO, "duration_zero",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"})
    add("summary_crop_no_video_selected", PO, "no_video", crop)
    add("summary_crop_annotation", SP, "attachments",
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15", "crop_streams": [0, 3, 4]})
    # D13 crop times
    for name, start, end in [
        ("summary_crop_d13_underscore", "1_0", "20"),
        ("summary_crop_d13_inf", "00:00:00", "inf"),
        ("summary_crop_d13_nan", "nan", "00:00:20"),
    ]:
        opts_n, res = summary_of(PO, "mixed_basic",
                                 {"tab": 1, "crop_start": start, "crop_end": end}, [])
        o.parse_time_to_seconds = _d13_parse
        try:
            _, wanted = summary_of(PO, "mixed_basic",
                                   {"tab": 1, "crop_start": start, "crop_end": end}, [])
        finally:
            o.parse_time_to_seconds = _ORIG_PARSE_TIME
        C.append({"name": name, "path": PO, "probe": "mixed_basic",
                  "options": opts_n, "existing": [], "result": res,
                  "d": "D13", "wanted": wanted})

    # Subtitle tab: all six actions, dry/not
    for action in ["ass_to_srt", "text_to_srt", "extract", "keep_one", "burn", "remove_all"]:
        opts = {"tab": 2, "subtitle_action": action}
        if action == "keep_one":
            opts["subtitle_track"] = 2
        if action == "burn":
            opts["subtitle_burn_track"] = 0
            opts["subtitle_crf"] = "20"
        for pn in ["subtitle_codecs", "subtitle_image_only", "subtitle_none", "dovi_hdr10"]:
            add(f"summary_sub_{action}_{pn}", PO, pn, opts)
        add(f"summary_sub_{action}_dry", PO, "subtitle_codecs", {**opts, "dry": True})
    add("summary_sub_ass_no_ass", PO, "subtitle_text_only",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    add("summary_sub_text_no_text", PO, "subtitle_image_only",
        {"tab": 2, "subtitle_action": "text_to_srt"})
    add("summary_sub_keep_none", PO, "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": -1})
    add("summary_sub_keep_bad", PO, "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 99})
    add("summary_sub_burn_bad_track", PO, "dovi_hdr10",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 99})
    add("summary_sub_burn_dovi", PO, "dovi_hdr10",
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0})
    add("summary_sub_extract_langs", SP, "languages_titles",
        {"tab": 2, "subtitle_action": "extract"})
    add("summary_sub_extract_exists", PO, "subtitle_ass_only",
        {"tab": 2, "subtitle_action": "extract"},
        existing=[r"C:\Videos\Plain.eng.0.srt"])
    add("summary_sub_remove_exists", PO, "subtitle_codecs",
        {"tab": 2, "subtitle_action": "remove_all"},
        existing=[r"C:\Videos\Plain.nosubs.mkv"])
    add("summary_sub_keep_exists", PO, "subtitle_codecs",
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 0},
        existing=[r"C:\Videos\Plain.subsfix.mkv"])
    add("summary_sub_duration_missing", PO, "duration_missing",
        {"tab": 2, "subtitle_action": "ass_to_srt"})
    for cname, cpn in [
        ("summary_sub_missing_codec_extract", "missing_subtitle_codec"),
        ("summary_sub_mixed_missing_codec_extract", "mixed_subtitle_codec_last"),
    ]:
        add(cname, PO, cpn, {"tab": 2, "subtitle_action": "extract"}, d="D11")
        c = [x for x in C if x["name"] == cname][0]
        p2 = probe_copy(cpn)
        opts_n = norm_options({"tab": 2, "subtitle_action": "extract"}, p2)
        def d11_summary(d19):
            with extract_dep_patch(True, d19):
                a, _, _ = make_app(p2, 2, [PO], opts_n, events=[])
                with_existing([])
                res = attempt(lambda: a._result_summary())
            return res if isinstance(res, dict) and "error" in res else {"text": res, "lines": res.split("\n")}
        base = d11_summary(False)
        all_w = d11_summary(True)
        if all_w != base:
            c["d"] = add_d("D11", "D19")
            c["wanted"] = all_w
        else:
            c["wanted"] = base

    # Combined tab: six subtitle actions + seven audio actions
    for action in ["copy", "ass_to_srt", "text_to_srt", "keep_one", "burn", "remove_all"]:
        opts = {"tab": 3, "combined_subtitle_action": action}
        if action == "keep_one":
            opts["combined_subtitle_track"] = 1
        if action == "burn":
            opts["combined_burn_track"] = 0
            opts["combined_crf"] = "18"
        for pn in ["mixed_basic", "subtitle_codecs", "subtitle_none", "dovi_hdr10"]:
            add(f"summary_comb_sub_{action}_{pn}", PO, pn, opts)
        add(f"summary_comb_sub_{action}_dry", PO, "mixed_basic", {**opts, "dry": True})
    for action in ["1", "2", "3", "4", "5", "6", "7"]:
        opts = {"tab": 3, "combined_audio_action": action,
                "combined_subtitle_action": "copy"}
        if action in ("5", "7"):
            opts["combined_audio_track"] = 1
        add(f"summary_comb_audio_a{action}", PO, "languages_titles", opts)
        add(f"summary_comb_audio_a{action}_dry", PO, "languages_titles", {**opts, "dry": True})
    add("summary_comb_audio_a5_bad", PO, "languages_titles",
        {"tab": 3, "combined_audio_action": "5", "combined_audio_track": 99})
    add("summary_comb_audio_a7_none", PO, "languages_titles",
        {"tab": 3, "combined_audio_action": "7", "combined_audio_track": -1})
    add("summary_comb_no_convertible", PO, "all_non_convert",
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"})
    add("summary_comb_sub_keep_none", PO, "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "keep_one", "combined_subtitle_track": -1})
    add("summary_comb_sub_burn_bad", PO, "dovi_hdr10",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 99})
    add("summary_comb_dovi_burn", PO, "dovi_hdr10",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 0})
    add("summary_comb_burn_no_video", PO, "no_video",
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 0})
    add("summary_comb_exists", PO, "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "copy"},
        existing=[r"C:\Videos\Plain.av.mkv"])
    add("summary_comb_exists_dry", PO, "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "copy", "dry": True},
        existing=[r"C:\Videos\Plain.av.mkv"])
    add("summary_comb_extract_not_an_action", PO, "mixed_basic",
        {"tab": 3, "combined_subtitle_action": "extract"})
    add("summary_comb_missing_codec", PO, "missing_codec",
        {"tab": 3, "combined_audio_action": "1"}, d="D11")
    c = [x for x in C if x["name"] == "summary_comb_missing_codec"][0]
    p2 = probe_copy("missing_codec")
    opts_n = norm_options({"tab": 3, "combined_audio_action": "1"}, p2)
    a, _, _ = make_app(d11_normalize(p2), 3, [PO], opts_n, events=[])
    with_existing([])
    res = attempt(lambda: a._result_summary())
    c["wanted"] = res if isinstance(res, dict) and "error" in res else {"text": res, "lines": res.split("\n")}
    add("summary_comb_annotation_path", SP, "attachments",
        {"tab": 3, "combined_audio_action": "4", "combined_subtitle_action": "remove_all"})
    return C


# =====================================================================
# Group: transcript  (R1-R8, M8 close)
# =====================================================================
def execute_transcript(run, files, first_probe, probes, opts, outcomes, existing, sizes,
                       prepare_probes=None, transform=None, size_fix=False,
                       extract_flags=None, d20=False, d21=False, d23=False, f8=False, d25=False):
    opts_n = norm_options(opts, resolve_probe_entry(first_probe, transform))
    events = []
    info = resolve_probe_entry(first_probe, transform)
    a, _, events = make_app(info, opts_n["tab"], files, opts_n, events=events)
    a._update_result = lambda *args, **kwargs: None
    with_existing(existing)
    prep_entries = prepare_probes if prepare_probes is not None else probes
    cancel_cb = lambda: o.MKVToolkitApp._cancel(a)

    def resolve_for(entries, with_cancel=True):
        def fn(path):
            s = str(path)
            if s not in files:
                raise RuntimeError("unexpected probe " + s)
            idx = files.index(s)
            return resolve_probe_entry(entries[idx], transform,
                                       cancel_cb if with_cancel else None)
        return fn

    def body():
        o.probe_mkv = resolve_for(prep_entries, False)
        if f8:
            saved_prepare = o.MKVToolkitApp._prepare_jobs
            o.MKVToolkitApp._prepare_jobs = _f8_prepare_jobs
            try:
                jobs = a._prepare_jobs(opts_n["tab"])
            finally:
                o.MKVToolkitApp._prepare_jobs = saved_prepare
        else:
            jobs = a._prepare_jobs(opts_n["tab"])
        prepared = [canon_job(j) for j in jobs]
        events.clear()
        a.jobs = jobs
        reset_for_run(a, opts_n, events)
        base_probe = resolve_for(probes, True)
        if f8:
            def f8_probe(path):
                info = base_probe(path)
                s = str(path)
                for j in a.jobs:
                    if str(j["path"]) == s:
                        if "_audio_track" in j:
                            a.run_options["audio_track"] = j["_audio_track"]
                            a.run_options["combined_audio_track"] = j["_audio_track"]
                        if "_sub_track" in j:
                            idx = j["_sub_track"]
                            a.run_options["subtitle_track"] = idx
                            a.run_options["combined_subtitle_track"] = idx
                            a.run_options["subtitle_burn_track"] = idx
                            a.run_options["combined_burn_track"] = idx
                        break
                return info
            o.probe_mkv = f8_probe
        else:
            o.probe_mkv = base_probe

        factory = PopenFactory(outcomes, cancel_cb)
        saved_popen = subprocess.Popen
        subprocess.Popen = factory
        _SIZE_MAP.clear()
        _SIZE_MAP.update(sizes)
        global _SIZE_FIX
        old_fix = _SIZE_FIX
        _SIZE_FIX = size_fix
        try:
            method = {"audio": "_run_audio", "crop": "_run_crop",
                      "subtitle": "_run_subtitle", "combined": "_run_combined"}[run]
            getattr(a, method)()
        finally:
            subprocess.Popen = saved_popen
            _SIZE_FIX = old_fix
        if factory.i != len(outcomes) and not opts_n["dry"]:
            raise RuntimeError(f"transcript consumed {factory.i} of {len(outcomes)} outcomes")
        if opts_n["dry"] and factory.i != 0:
            raise RuntimeError("dry run started a program")
        return prepared

    ctx_extract = extract_dep_patch(*extract_flags) if extract_flags else nullcontext()
    ctx_d20 = d20_patch() if d20 else nullcontext()
    with ctx_d20, (d21_patch() if d21 else nullcontext()), (d23_patch() if d23 else nullcontext()), (d25_patch() if d25 else nullcontext()):
        with ctx_extract:
            prepared = body()
    return prepared, events


def build_transcript():
    C = []
    PO = r"C:\Videos\Plain.mkv"
    SP = r"C:\Videos\My Movie's [Test], Part; 1.mkv"
    JP = r"D:\日本語 folder\Épisode 2.mkv"
    A2 = r"C:\Videos\Third File.mkv"

    def add(name, run, files, first_probe, probes, opts, outcomes=None,
            existing=None, sizes=None, prepare_probes=None,
            d=None, wanted_events=None, transform=None):
        outcomes = [norm_outcome(x) for x in (outcomes or [])]
        existing = list(existing or [])
        opts_n = norm_options(opts, resolve_probe_entry(first_probe))
        sizes = dict(sizes or {})
        if not opts_n["dry"]:
            # Default virtual sizes for every input and output, so D3 wanted has numbers.
            for f in files:
                sizes.setdefault(f, 2_000_000)
            for i, f in enumerate(files):
                entry = (prepare_probes if prepare_probes is not None else probes)[i]
                try:
                    p = resolve_probe_entry(entry)
                except Exception:
                    continue
                for op in result_outputs(f, opts_n, p):
                    sizes.setdefault(op, 1_500_000)
        prepared, events = execute_transcript(
            run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
            prepare_probes=prepare_probes, transform=transform)
        c = {
            "name": name, "run": run, "files": list(files),
            "first_probe": first_probe, "probes": list(probes),
            "jobs": prepared, "options": opts_n, "existing": existing,
            "sizes": sizes, "outcomes": outcomes, "result": events,
        }
        if prepare_probes is not None:
            c["prepare_probes"] = list(prepare_probes)
        if d is not None:
            c["d"] = d
            c["wanted"] = wanted_events
        else:
            # D3 is the original run with real sizes at the four size places.
            _, base = execute_transcript(
                run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                prepare_probes=prepare_probes, transform=transform, size_fix=True)
            ids = [] if base == events else ["D3"]
            has20 = False
            has21 = False
            has23 = False
            has19 = False
            w20 = base
            w19 = base
            w21 = base
            w23 = base
            wanted = base
            if run in ("audio", "combined"):
                _, w20 = execute_transcript(
                    run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                    prepare_probes=prepare_probes, transform=transform, size_fix=True, d20=True)
                has20 = w20 != base
                _, w21 = execute_transcript(
                    run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                    prepare_probes=prepare_probes, transform=transform, size_fix=True, d20=True, d21=True)
                has21 = w21 != w20
                _, w23 = execute_transcript(
                    run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                    prepare_probes=prepare_probes, transform=transform, size_fix=True,
                    d20=True, d21=True, d23=True)
                has23 = w23 != w21
                wanted = w23
            if run == "subtitle" and opts_n["tab"] == 2 and opts_n["subtitle_action"] == "extract":
                _, w19 = execute_transcript(
                    run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                    prepare_probes=prepare_probes, transform=transform, size_fix=True,
                    extract_flags=(False, True))
                if w19 != base:
                    has19 = True
                    wanted = w19
            # A run is either about audio or about extracting, never both.
            ids += [name for name, has in (("D20", has20), ("D21", has21), ("D23", has23), ("D19", has19)) if has]
            if run in ("audio", "combined", "subtitle"):
                if run in ("audio", "combined"):
                    prep_f8, wf8 = execute_transcript(
                        run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                        prepare_probes=prepare_probes, transform=transform, size_fix=True,
                        d20=True, d21=True, d23=True, f8=True)
                else:
                    prep_f8, wf8 = execute_transcript(
                        run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                        prepare_probes=prepare_probes, transform=transform, size_fix=True,
                        extract_flags=(False, True) if has19 else None, f8=True)
                if wf8 != wanted or prep_f8 != prepared:
                    ids.append("D24")
                    wanted = wf8
                    if prep_f8 != prepared:
                        c["wanted_jobs"] = prep_f8
            if run in ("audio", "combined", "subtitle"):
                if run in ("audio", "combined"):
                    _, w25 = execute_transcript(
                        run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                        prepare_probes=prepare_probes, transform=transform, size_fix=True,
                        d20=True, d21=True, d23=True, f8=True, d25=True)
                else:
                    _, w25 = execute_transcript(
                        run, files, first_probe, probes, opts_n, outcomes, existing, sizes,
                        prepare_probes=prepare_probes, transform=transform, size_fix=True,
                        extract_flags=(False, True) if has19 else None, f8=True, d25=True)
                if w25 != wanted:
                    ids.append("D25")
                    wanted = w25
            if ids:
                c["d"] = ids[0] if len(ids) == 1 else ids
                c["wanted"] = wanted
        C.append(c)
        return c

    # ---- Audio ----
    opts_a1 = {"tab": 0, "audio_action": "1"}
    add("ts_audio_single_dry", "audio", [PO], "mixed_basic", ["mixed_basic"],
        {**opts_a1, "dry": True})
    add("ts_audio_two_notdry", "audio", [PO, SP], "mixed_basic",
        ["mixed_basic", "convert_all"], opts_a1,
        outcomes=[
            norm_outcome({"status": "ok", "lines": ["", "frame=1 time=00:00:01.00   ", "   ", "time=00:37:15.50", "end"], "code": 0}),
            norm_outcome({"status": "ok", "lines": ["time=00:01:00.00"], "code": 0}),
        ])
    add("ts_audio_fail_middle_three", "audio", [PO, SP, A2], "mixed_basic",
        ["mixed_basic", "convert_all", "hdr10_no_mastering"], opts_a1,
        outcomes=[
            norm_outcome({"status": "ok", "lines": ["ok one"], "code": 0}),
            norm_outcome({"status": "fail", "lines": ["bad frame", "time=00:00:10.00"], "code": 1}),
            norm_outcome({"status": "ok", "lines": ["ok three", "time=00:00:30.00"], "code": 0}),
        ])
    out_po_fixed = r"C:\Videos\Plain.fixed.mkv"
    add("ts_audio_skip_output_exists", "audio", [PO, SP], "mixed_basic",
        ["mixed_basic", "convert_all"], opts_a1,
        existing=[out_po_fixed],
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:01:00.00"], "code": 0})])
    add("ts_audio_all_skipped", "audio", [PO, SP], "all_non_convert",
        ["all_non_convert", "all_non_convert"], opts_a1,
        outcomes=[])
    add("ts_audio_cancel_first", "audio", [PO, SP, A2], "mixed_basic",
        ["mixed_basic", "convert_all", "hdr10_no_mastering"], opts_a1,
        outcomes=[norm_outcome({"status": "cancel", "lines": ["first line", "second line"], "code": 1})])
    add("ts_audio_cancel_after_one", "audio", [PO, SP, A2], "mixed_basic",
        ["mixed_basic", "convert_all", "hdr10_no_mastering"], opts_a1,
        outcomes=[
            norm_outcome({"status": "ok", "lines": ["done"], "code": 0}),
            norm_outcome({"status": "cancel", "lines": [], "code": 1}),
        ])
    add("ts_audio_probe_fails_runtime", "audio", [PO], "mixed_basic",
        [{"error": "probe boom"}], opts_a1, outcomes=[])
    add("ts_audio_probe_called_process", "audio", [PO], "mixed_basic",
        [{"probe_exit": 2}], opts_a1, outcomes=[])
    add("ts_audio_probe_fails_middle", "audio", [PO, SP, A2], "mixed_basic",
        ["mixed_basic", {"error": "middle probe failed"}, "hdr10_no_mastering"], opts_a1,
        prepare_probes=["mixed_basic", "convert_all", "hdr10_no_mastering"],
        outcomes=[
            norm_outcome({"status": "ok", "lines": ["one"], "code": 0}),
            norm_outcome({"status": "ok", "lines": ["three"], "code": 0}),
        ])
    add("ts_audio_no_program", "audio", [PO], "mixed_basic", ["mixed_basic"], opts_a1,
        outcomes=[norm_outcome({"status": "no_program", "lines": [], "code": None,
                                "message": "ffmpeg not found"})])
    add("ts_audio_selection_error_at_run", "audio", [PO, SP], "mixed_basic",
        ["audio_only_convertible", "mixed_basic"],
        {"tab": 0, "audio_action": "5", "audio_track": 2}, outcomes=[])
    add("ts_audio_plan_empty_at_run", "audio", [PO], "mixed_basic",
        ["audio_only_convertible"],
        {"tab": 0, "audio_action": "4"}, outcomes=[])
    add("ts_audio_no_convertible_at_run", "audio", [PO], "mixed_basic",
        ["all_non_convert"], opts_a1, outcomes=[])
    add("ts_audio_action6_notdry", "audio", [PO], "convert_all", ["convert_all"],
        {"tab": 0, "audio_action": "6"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:06.00"], "code": 0})])
    add("ts_audio_action7_dry", "audio", [PO], "languages_titles", ["languages_titles"],
        {"tab": 0, "audio_action": "7", "audio_track": 3, "dry": True})
    add("ts_audio_duration_missing_notdry", "audio", [PO], "duration_missing",
        ["duration_missing"], opts_a1,
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:10.00"], "code": 0})])
    add("ts_audio_duration_nonnumeric_notdry", "audio", [PO], "duration_nonnumeric",
        ["duration_nonnumeric"], opts_a1,
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:10.00"], "code": 0})])
    add("ts_audio_cancel_after_success", "audio", [PO], "mixed_basic", ["mixed_basic"],
        opts_a1,
        outcomes=[norm_outcome({"status": "ok", "lines": ["done"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_audio_cancel_probe_then_fail", "audio", [PO, SP], "mixed_basic",
        [{"error": "probe boom", "cancel": True}, "convert_all"], opts_a1,
        outcomes=[])
    # D11 missing codec, dry
    old_c = add("ts_audio_d11_missing_codec_dry", "audio", [PO], "missing_codec",
                ["missing_codec"],
                {"tab": 0, "audio_action": "5", "audio_track": 0, "dry": True},
                d="D11", wanted_events=None)
    opts_d11 = norm_options({"tab": 0, "audio_action": "5", "audio_track": 0, "dry": True},
                            probe_copy("missing_codec"))
    _, w = execute_transcript(
        "audio", [PO], "missing_codec", ["missing_codec"], opts_d11,
        [], [], {}, transform=d11_normalize)
    _, w25 = execute_transcript(
        "audio", [PO], "missing_codec", ["missing_codec"], opts_d11,
        [], [], {}, transform=d11_normalize, d25=True)
    if w25 != w:
        old_c["d"] = add_d("D11", "D25")
        old_c["wanted"] = w25
    else:
        old_c["wanted"] = w
    # D11 Extract: missing-codec streams are left out; kept streams keep i.
    for cname, pn in [
        ("ts_subtitle_d11_extract_mixed_dry", "mixed_subtitle_codec"),
        ("ts_subtitle_d11_extract_none_dry", "missing_subtitle_codec"),
    ]:
        opts = norm_options({"tab": 2, "subtitle_action": "extract", "dry": True},
                            probe_copy(pn))
        c = add(cname, "subtitle", [PO], pn, [pn], opts,
                d="D11", wanted_events=None)
        wp, w = execute_transcript(
            "subtitle", [PO], pn, [pn], opts, [], [], {},
            extract_flags=(True, False))
        c["wanted"] = w
        if wp != c["jobs"]:
            c["wanted_jobs"] = wp

    # ---- Crop ----
    crop_opts = {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15"}
    add("ts_crop_single_dry", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {**crop_opts, "dry": True})
    add("ts_crop_single_notdry", "crop", [PO], "mixed_basic", ["mixed_basic"],
        crop_opts,
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:05.00"], "code": 0})])
    add("ts_crop_cancel", "crop", [PO], "mixed_basic", ["mixed_basic"],
        crop_opts,
        outcomes=[norm_outcome({"status": "cancel", "lines": ["time=00:00:01.00"], "code": 1})])
    add("ts_crop_cancel_after_success", "crop", [PO], "mixed_basic", ["mixed_basic"],
        crop_opts,
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:05.00"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_crop_several_files_only_first", "crop", [PO, SP], "mixed_basic",
        ["mixed_basic", "convert_all"], crop_opts,
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:05.00"], "code": 0})])
    add("ts_crop_fail", "crop", [PO], "mixed_basic", ["mixed_basic"],
        crop_opts,
        outcomes=[norm_outcome({"status": "fail", "lines": ["error line"], "code": 1})])
    add("ts_crop_no_program", "crop", [PO], "mixed_basic", ["mixed_basic"],
        crop_opts,
        outcomes=[norm_outcome({"status": "no_program", "lines": [], "code": None,
                                "message": "ffmpeg not found"})])
    add("ts_crop_empty_start", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 1, "crop_start": "", "crop_end": "00:00:15"}, outcomes=[])
    add("ts_crop_invalid_time", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 1, "crop_start": "abc", "crop_end": "00:00:15"}, outcomes=[])
    add("ts_crop_end_before_start", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 1, "crop_start": "00:00:15", "crop_end": "00:00:05"}, outcomes=[])
    add("ts_crop_no_streams", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15", "crop_streams": []},
        outcomes=[])
    add("ts_crop_subset_streams_dry", "crop", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 1, "crop_start": "00:00:05", "crop_end": "00:00:15",
         "crop_streams": [0, 2], "dry": True})

    # ---- Subtitle ----
    add("ts_subtitle_ass_two_dry", "subtitle", [PO, SP], "subtitle_codecs",
        ["subtitle_codecs", "subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "ass_to_srt", "dry": True})
    add("ts_subtitle_ass_notdry", "subtitle", [PO], "subtitle_codecs", ["subtitle_codecs"],
        {"tab": 2, "subtitle_action": "ass_to_srt"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:02:00.00"], "code": 0})])
    add("ts_subtitle_text_notdry", "subtitle", [PO], "subtitle_text_only",
        ["subtitle_text_only"], {"tab": 2, "subtitle_action": "text_to_srt"},
        outcomes=[norm_outcome({"status": "ok", "lines": [], "code": 0})])
    add("ts_subtitle_remove_notdry", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_codecs"], {"tab": 2, "subtitle_action": "remove_all"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:02:00.00"], "code": 0})])
    add("ts_subtitle_remove_dry", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_codecs"], {"tab": 2, "subtitle_action": "remove_all", "dry": True})
    add("ts_subtitle_extract_dry", "subtitle", [PO], "subtitle_ass_only",
        ["subtitle_ass_only"], {"tab": 2, "subtitle_action": "extract", "dry": True})
    add("ts_subtitle_extract_notdry", "subtitle", [PO], "subtitle_ass_only",
        ["subtitle_ass_only"], {"tab": 2, "subtitle_action": "extract"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
        ])
    add("ts_subtitle_extract_fail_second", "subtitle", [PO], "subtitle_ass_only",
        ["subtitle_ass_only"], {"tab": 2, "subtitle_action": "extract"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "fail", "lines": ["bad sub"], "code": 1}),
        ])
    add("ts_subtitle_burn_dry", "subtitle", [PO], "hdr10_no_mastering",
        ["hdr10_no_mastering"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0,
         "subtitle_crf": "20", "dry": True})
    add("ts_subtitle_burn_notdry_dovi", "subtitle", [PO], "dovi_clean",
        ["dovi_clean"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0,
         "subtitle_crf": "21"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:01:00.00"], "code": 0})])
    add("ts_subtitle_skip_no_subs", "subtitle", [PO, SP], "subtitle_none",
        ["subtitle_none", "subtitle_none"],
        {"tab": 2, "subtitle_action": "ass_to_srt"}, outcomes=[])
    add("ts_subtitle_no_subs_at_run", "subtitle", [PO], "mixed_basic",
        ["subtitle_none"], {"tab": 2, "subtitle_action": "ass_to_srt"}, outcomes=[])
    add("ts_subtitle_no_ass_at_run", "subtitle", [PO], "mixed_basic",
        ["subtitle_text_only"], {"tab": 2, "subtitle_action": "ass_to_srt"}, outcomes=[])
    add("ts_subtitle_no_text_at_run", "subtitle", [PO], "mixed_basic",
        ["subtitle_image_only"], {"tab": 2, "subtitle_action": "text_to_srt"}, outcomes=[])
    add("ts_subtitle_keep_bad_at_run", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "keep_one", "subtitle_track": 5}, outcomes=[])
    add("ts_subtitle_burn_bad_track_at_run", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 5}, outcomes=[])
    add("ts_subtitle_burn_no_video_at_run", "subtitle", [PO], "mixed_basic",
        ["no_video"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0}, outcomes=[])
    add("ts_subtitle_probe_fails_runtime", "subtitle", [PO], "mixed_basic",
        [{"error": "probe boom"}],
        {"tab": 2, "subtitle_action": "ass_to_srt"}, outcomes=[])
    add("ts_subtitle_fail_middle_three", "subtitle", [PO, SP, A2], "subtitle_codecs",
        ["subtitle_codecs", "subtitle_ass_only", "subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "ass_to_srt"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "fail", "lines": ["bad"], "code": 1}),
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
        ])
    add("ts_subtitle_cancel_after_one", "subtitle", [PO, SP], "subtitle_codecs",
        ["subtitle_codecs", "subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "remove_all"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "cancel", "lines": [], "code": 1}),
        ])
    add("ts_subtitle_duration_missing_notdry", "subtitle", [PO], "sub_duration_missing",
        ["sub_duration_missing"], {"tab": 2, "subtitle_action": "ass_to_srt"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:05.00"], "code": 0})])
    add("ts_subtitle_duration_nonnumeric_notdry", "subtitle", [PO], "sub_duration_nonnumeric",
        ["sub_duration_nonnumeric"], {"tab": 2, "subtitle_action": "ass_to_srt"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:05.00"], "code": 0})])
    add("ts_subtitle_cancel_after_success", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_codecs"], {"tab": 2, "subtitle_action": "ass_to_srt"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["done"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_subtitle_extract_cancel_first", "subtitle", [PO], "subtitle_ass_only",
        ["subtitle_ass_only"], {"tab": 2, "subtitle_action": "extract"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["first"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_subtitle_remove_cancel_after_success", "subtitle", [PO], "subtitle_codecs",
        ["subtitle_codecs"], {"tab": 2, "subtitle_action": "remove_all"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["done"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_subtitle_burn_cancel_after_success", "subtitle", [PO], "hdr10_no_mastering",
        ["hdr10_no_mastering"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0,
         "subtitle_crf": "20"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["done"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_subtitle_cancel_probe_then_fail", "subtitle", [PO, SP], "mixed_basic",
        [{"error": "probe boom", "cancel": True}, "subtitle_ass_only"],
        {"tab": 2, "subtitle_action": "ass_to_srt"}, outcomes=[])
    add("ts_subtitle_burn_fail_middle_three", "subtitle", [PO, SP, A2],
        "hdr10_no_mastering",
        ["hdr10_no_mastering", "hdr10_no_mastering", "hdr10_no_mastering"],
        {"tab": 2, "subtitle_action": "burn", "subtitle_burn_track": 0,
         "subtitle_crf": "20"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": ["one"], "code": 0}),
            norm_outcome({"status": "fail", "lines": ["bad burn"], "code": 1}),
            norm_outcome({"status": "ok", "lines": ["three"], "code": 0}),
        ])

    # ---- Combined ----
    add("ts_combined_copy_notdry", "combined", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:31:02.75"], "code": 0})])
    add("ts_combined_burn_dry", "combined", [PO], "hdr10_no_mastering",
        ["hdr10_no_mastering"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "burn",
         "combined_burn_track": 0, "combined_crf": "20", "dry": True})
    add("ts_combined_keep_one_dry", "combined", [PO], "languages_titles",
        ["languages_titles"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "keep_one",
         "combined_subtitle_track": 0, "dry": True})
    add("ts_combined_remove_all_notdry", "combined", [PO], "convert_all",
        ["convert_all"],
        {"tab": 3, "combined_audio_action": "2", "combined_subtitle_action": "remove_all"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:01:00.00"], "code": 0})])
    add("ts_combined_fail_middle_three", "combined", [PO, SP, A2], "mixed_basic",
        ["mixed_basic", "convert_all", "hdr10_no_mastering"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "fail", "lines": ["oops"], "code": 1}),
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
        ])
    add("ts_combined_cancel_middle", "combined", [PO, SP], "mixed_basic",
        ["mixed_basic", "convert_all"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[
            norm_outcome({"status": "ok", "lines": [], "code": 0}),
            norm_outcome({"status": "cancel", "lines": ["line"], "code": 1}),
        ])
    add("ts_combined_skip_output_exists", "combined", [PO, SP], "mixed_basic",
        ["mixed_basic", "convert_all"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        existing=[r"C:\Videos\Plain.av.mkv"],
        outcomes=[norm_outcome({"status": "ok", "lines": [], "code": 0})])
    add("ts_combined_audio_plan_empty_at_run", "combined", [PO], "mixed_basic",
        ["all_non_convert"],
        {"tab": 3, "combined_audio_action": "6", "combined_subtitle_action": "copy"},
        outcomes=[])
    add("ts_combined_no_convertible_warns_but_runs", "combined", [PO], "mixed_basic",
        ["all_non_convert"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "ok", "lines": [], "code": 0})])
    add("ts_combined_audio_track_bad_at_run", "combined", [PO], "mixed_basic",
        ["audio_only_convertible"],
        {"tab": 3, "combined_audio_action": "5", "combined_audio_track": 2,
         "combined_subtitle_action": "copy"}, outcomes=[])
    add("ts_combined_sub_burn_bad_at_run", "combined", [PO], "subtitle_codecs",
        ["subtitle_ass_only"],
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 5},
        outcomes=[])
    add("ts_combined_no_video_burn_at_run", "combined", [PO], "mixed_basic",
        ["no_video"],
        {"tab": 3, "combined_subtitle_action": "burn", "combined_burn_track": 0},
        outcomes=[])
    add("ts_combined_keep_bad_at_run", "combined", [PO], "subtitle_codecs",
        ["subtitle_ass_only"],
        {"tab": 3, "combined_subtitle_action": "keep_one",
         "combined_subtitle_track": 5}, outcomes=[])
    add("ts_combined_probe_fails_runtime", "combined", [PO], "mixed_basic",
        [{"error": "probe boom"}],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[])
    add("ts_combined_no_program", "combined", [PO], "mixed_basic", ["mixed_basic"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "no_program", "lines": [], "code": None,
                                "message": "ffmpeg not found"})])
    add("ts_combined_audio_keep_valid_dry", "combined", [PO], "mixed_basic",
        ["mixed_basic"],
        {"tab": 3, "combined_audio_action": "5", "combined_audio_track": 2,
         "combined_subtitle_action": "copy", "dry": True})
    add("ts_combined_audio_convert_valid_dry", "combined", [PO], "mixed_basic",
        ["mixed_basic"],
        {"tab": 3, "combined_audio_action": "7", "combined_audio_track": 1,
         "combined_subtitle_action": "copy", "dry": True})
    add("ts_combined_ass_to_srt_dry", "combined", [PO], "subtitle_codecs",
        ["subtitle_codecs"],
        {"tab": 3, "combined_audio_action": "1",
         "combined_subtitle_action": "ass_to_srt", "dry": True})
    add("ts_combined_text_to_srt_dry", "combined", [PO], "subtitle_codecs",
        ["subtitle_codecs"],
        {"tab": 3, "combined_audio_action": "1",
         "combined_subtitle_action": "text_to_srt", "dry": True})
    add("ts_combined_duration_missing_notdry", "combined", [PO], "duration_missing",
        ["duration_missing"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:10.00"], "code": 0})])
    add("ts_combined_duration_nonnumeric_notdry", "combined", [PO], "duration_nonnumeric",
        ["duration_nonnumeric"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:10.00"], "code": 0})])
    add("ts_combined_burn_cq_not_number_dry", "combined", [PO], "hdr10_no_mastering",
        ["hdr10_no_mastering"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "burn",
         "combined_burn_track": 0, "combined_crf": "abc", "dry": True})
    add("ts_combined_burn_dovi_notdry", "combined", [PO], "dovi_clean",
        ["dovi_clean"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "burn",
         "combined_burn_track": 0, "combined_crf": "15"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["time=00:00:10.00"], "code": 0})])
    add("ts_combined_cancel_after_success", "combined", [PO], "mixed_basic",
        ["mixed_basic"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[norm_outcome({"status": "ok", "lines": ["done"], "code": 0,
                                "cancel_at_end": True})])
    add("ts_combined_cancel_probe_then_fail", "combined", [PO, SP], "mixed_basic",
        [{"error": "probe boom", "cancel": True}, "convert_all"],
        {"tab": 3, "combined_audio_action": "1", "combined_subtitle_action": "copy"},
        outcomes=[])
    return C


# =====================================================================
# Group: argv  (L3)
# =====================================================================
def build_argv():
    C = []
    orig_env = os.environ.get("COLUMNS")
    os.environ["COLUMNS"] = "80"
    orig_argv = sys.argv
    orig_app = o.MKVToolkitApp
    orig_audio = o.cli_audio
    orig_crop = o.cli_crop
    try:
        argv_cases = [
            ("window_none", []),
            ("audio_plain", ["audio", r"C:\Videos\Plain.mkv"]),
            ("audio_special_dry", ["audio", r"C:\Videos\My Movie's [Test], Part; 1.mkv", "-n"]),
            ("audio_long_dry", ["audio", "x.mkv", "--dry-run"]),
            ("audio_dry_first", ["audio", "-n", "x.mkv"]),
            ("crop_basic", ["crop", "x.mkv", "00:00:00", "00:01:00"]),
            ("crop_dry_after", ["crop", "x.mkv", "1:00", "2:00", "-n"]),
            ("crop_dry_before", ["crop", "-n", "x.mkv", "1:00", "2:00"]),
            ("help_short", ["-h"]),
            ("help_long", ["--help"]),
            ("help_audio_short", ["audio", "-h"]),
            ("help_audio_long", ["audio", "--help"]),
            ("help_crop_short", ["crop", "-h"]),
            ("help_crop_long", ["crop", "--help"]),
            ("wrong_double_dash", ["--"]),
            ("wrong_help_word", ["help"]),
            ("wrong_command", ["bogus"]),
            ("wrong_flag", ["--bogus"]),
            ("wrong_audio_missing_file", ["audio"]),
            ("wrong_crop_missing_end", ["crop", "x.mkv", "0"]),
            ("wrong_audio_flag", ["audio", "x.mkv", "--bogus"]),
            ("wrong_crop_extra", ["crop", "x.mkv", "0", "1", "-n", "extra"]),
            ("wrong_audio_extra", ["audio", "a.mkv", "b.mkv"]),
            ("audio_unicode_path", ["audio", r"D:\日本語 folder\Épisode 2.mkv"]),
        ]
        for name, args in argv_cases:
            audio_calls = []
            crop_calls = []
            def fake_app():
                audio_calls.append("window")
                return types.SimpleNamespace(run=lambda: None)
            def fake_audio(ns):
                audio_calls.append({"kind": "audio", "mkv": ns.mkv,
                                    "dry_run": bool(ns.dry_run)})
            def fake_crop(ns):
                crop_calls.append({"kind": "crop", "mkv": ns.mkv,
                                   "start": ns.start, "end": ns.end,
                                   "dry_run": bool(ns.dry_run)})
            o.MKVToolkitApp = fake_app
            o.cli_audio = fake_audio
            o.cli_crop = fake_crop
            sys.argv = ["mkvtoolkit"] + list(args)
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            code = 0
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                try:
                    o.main()
                except SystemExit as e:
                    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            out_text = out_buf.getvalue()
            err_text = err_buf.getvalue()
            if audio_calls and isinstance(audio_calls[0], dict):
                res = audio_calls[0]
            elif crop_calls:
                res = crop_calls[0]
            elif audio_calls and audio_calls[0] == "window":
                res = {"kind": "window"}
            elif code == 0:
                res = {"kind": "help", "text": out_text, "exit": 0}
            else:
                res = {"kind": "wrong", "text": err_text, "exit": code}
            C.append({"name": "argv_" + name, "args": list(args), "result": res})
    finally:
        sys.argv = orig_argv
        o.MKVToolkitApp = orig_app
        o.cli_audio = orig_audio
        o.cli_crop = orig_crop
        if orig_env is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = orig_env
    return C


# =====================================================================
# Main
# =====================================================================
GROUPS = {
    "text": build_text,
    "plan": build_plan,
    "command": build_command,
    "burn": build_burn,
    "outputs": build_outputs,
    "jobs": build_jobs,
    "summary": build_summary,
    "transcript": build_transcript,
    "argv": build_argv,
}
GROUP_ORDER = ["text", "plan", "command", "burn", "outputs", "jobs", "summary", "transcript", "argv"]

M_TARGET_FUNCTIONS = [
    # M1
    "format_duration", "parse_time_to_seconds", "human_size", "size_diff_str",
    "codec_display", "get_language", "get_title", "channel_layout",
    "is_commentary", "smart_title", "_parse_ffmpeg_time", "_seconds_to_hms",
    "_get_total_seconds",
    # M2/M3
    "plan_audio_streams", "plan_subtitle_streams",
    # M4
    "build_audio_command", "build_combined_command", "build_subtitle_command",
    "build_subtitle_remove_command", "build_subtitle_extract_commands",
    "build_crop_command",
    # M5
    "_parse_nvenc_hdr_metadata", "_escape_subtitle_filter_path",
    "build_subtitle_burn_command", "build_combined_burn_command",
    # M6/M7/M8
    "_result_outputs", "_prepare_jobs", "_matching_track",
    "_result_summary", "_subtitle_result", "_audio_result",
    # worker and runner
    "run_ffmpeg", "_run_audio", "_run_subtitle", "_run_combined",
    "_run_crop", "_finish",
]


def function_lines(fn):
    code = fn.__code__
    lines = set()

    def walk(c):
        for _, lineno in dis.findlinestarts(c):
            if lineno:
                lines.add(lineno)
        for const in c.co_consts:
            if isinstance(const, types.CodeType):
                walk(const)

    walk(code)
    start = fn.__code__.co_firstlineno
    src, start_line = inspect.getsourcelines(fn)
    end = start_line + len(src) - 1
    return {ln for ln in lines if start_line <= ln <= end}


def run_coverage():
    seen = set()
    target = str(ORIGINAL)

    def tracer(frame, event, arg):
        if event == "line" and frame.f_code.co_filename == target:
            seen.add(frame.f_lineno)
        return tracer if frame.f_code.co_filename == target else None

    sys.settrace(tracer)
    try:
        for name in GROUP_ORDER:
            GROUPS[name]()
    finally:
        sys.settrace(None)
    source = ORIGINAL.read_text(encoding="utf-8").splitlines()
    overrides = {
        "size_diff_str": _ORIG_SIZE_DIFF,
        "parse_time_to_seconds": _ORIG_PARSE_TIME,
        "build_subtitle_extract_commands": _ORIG_BUILD_EXTRACT,
    }
    total_uncovered = 0
    print("Uncovered executable lines in the original (tools/golden.py --coverage):")
    for fname in M_TARGET_FUNCTIONS:
        fn = overrides.get(fname)
        if fn is None:
            fn = getattr(o, fname, None)
        if fn is None:
            fn = getattr(o.MKVToolkitApp, fname)
        lines = []
        for ln in sorted(function_lines(fn) - seen):
            line = source[ln - 1].strip() if 0 < ln <= len(source) else ""
            if not line or line.startswith("#"):
                continue
            if line.startswith("def ") or line.startswith("@"):
                continue
            lines.append((ln, line))
        if not lines:
            continue
        print(f"{fname}:")
        for ln, line in lines:
            total_uncovered += 1
            print(f"  {ln}: {line}")
    print(f"uncovered total: {total_uncovered}")


def main():
    if "--coverage" in sys.argv:
        run_coverage()
        return
    groups_data = {}
    for name in GROUP_ORDER:
        groups_data[name] = GROUPS[name]()
    # restore global patches before writing
    pathlib.Path.exists = _ORIG_PATH_CLASS.exists
    o.size_diff_str = _ORIG_SIZE_DIFF
    for name, cases in groups_data.items():
        names = [c["name"] for c in cases]
        assert len(names) == len(set(names)), (name, [n for n in names if names.count(n) > 1])
    all_names = [c["name"] for cases in groups_data.values() for c in cases]
    assert len(all_names) == len(set(all_names)), "case names must be unique across groups"
    if "--write" in sys.argv:
        write_blood(groups_data)
        print(f"wrote golden data to {ROOT / 'media'}")
    else:
        render_preview(groups_data)
    counts = {k: len(groups_data[k]) for k in GROUP_ORDER}
    print("counts", jdump(counts), file=sys.stderr)
    print("probes", len(PROBE_ORDER), file=sys.stderr)


def group_const(name):
    return f"GOLDEN_{name.upper()}"


def render_preview(groups_data):
    for name in GROUP_ORDER:
        sys.stdout.write(f"const {group_const(name)} = " + jdump(groups_data[name])[:200] + f"... ({len(groups_data[name])})\n")


def write_blood(groups_data):
    probes_json = jdump([{"name": n, "json": jdump(FIXTURES[n])} for n in PROBE_ORDER])
    for name in GROUP_ORDER:
        cases_json = jdump(groups_data[name])
        text = ("namespace media\n\n"
                "// Generated by tools/golden.py from reference/mkvtoolkit.py. Do not edit.\n\n"
                f"pub const {group_const(name)}: str = r#\"{cases_json}\"#\n")
        (ROOT / "media" / f"golden_data_{name}_tests.blood").write_text(text, encoding="utf-8", newline="\n")
    probes_text = ("namespace media\n\n"
                   "// Generated by tools/golden.py from reference/mkvtoolkit.py. Do not edit.\n\n"
                   f"pub const GOLDEN_PROBES: str = r#\"{probes_json}\"#\n")
    (ROOT / "media" / "golden_data_probes_tests.blood").write_text(probes_text, encoding="utf-8", newline="\n")
    counts = {k: len(groups_data[k]) for k in GROUP_ORDER}
    counts_json = jdump(counts)
    lines = []
    lines.append("namespace media")
    lines.append("")
    lines.append("// Generated by tools/golden.py from reference/mkvtoolkit.py. Do not edit.")
    lines.append("")
    lines.append(f"pub const GOLDEN_COUNTS: str = r#\"{counts_json}\"#")
    lines.append("")
    lines.append("priv fn golden_case_count(json: str) -> u64 fails { std.json.Bad } {")
    lines.append("    let src = std.bytes.of_str(json)")
    lines.append("    let c = std.json.Cursor.new(src.view_of())")
    lines.append("    let .Some(root) = c.next_doc()? else { return 0 }")
    lines.append("    let n = 0")
    lines.append("    while true {")
    lines.append("        if root.next_elem()? is .None { break }")
    lines.append("        n += 1")
    lines.append("    }")
    lines.append("    n")
    lines.append("}")
    lines.append("")
    lines.append("test \"golden data parses and has the generated case counts\" {")
    lines.append("    let src = std.bytes.of_str(GOLDEN_COUNTS)")
    lines.append("    let c = std.json.Cursor.new(src.view_of())")
    lines.append("    let .Some(root) = c.next_doc()? else { assert false; return }")
    for name in GROUP_ORDER:
        lines.append(f"    assert golden_case_count({group_const(name)})? == root.field(\"{name}\")?.as_u64()?")
    lines.append("    let probes = golden_case_count(GOLDEN_PROBES)?")
    lines.append("    assert probes >= 25")
    lines.append("}")
    lines.append("")
    lines.append("test \"golden data can be read by case name\" {")
    lines.append("    let src = std.bytes.of_str(GOLDEN_TEXT)")
    lines.append("    let c = std.json.Cursor.new(src.view_of())")
    lines.append("    let .Some(root) = c.next_doc()? else { assert false; return }")
    lines.append("    let found = false")
    lines.append("    while true {")
    lines.append("        let .Some(elem) = root.next_elem()? else { break }")
    lines.append("        if elem.field(\"name\")?.as_str()? == \"duration_day\" {")
    lines.append("            assert elem.field(\"seconds\")?.as_str()? == \"86400\"")
    lines.append("            assert elem.field(\"result\")?.as_str()? == \"1 day, 0:00:00\"")
    lines.append("            found = true")
    lines.append("        }")
    lines.append("    }")
    lines.append("    assert found")
    lines.append("}")
    lines.append("")
    (ROOT / "media" / "golden_data_tests.blood").write_text("\n".join(lines), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
