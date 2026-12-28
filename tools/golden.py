"""Build the golden data by calling the Python original.

Run:  python tools/golden.py [--write]
It imports reference/mkvtoolkit.py without a window, calls its functions on
fixed fixtures, and writes media/golden_data_*_tests.blood.  Nothing here reads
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


# ---- The probe fixtures.  Every branch of the remaining helpers has one or more. ----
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


_D21_BUILDERS = ("build_audio_command",)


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
# Group: plan  (M2)
# =====================================================================
def audio_choice_orig(action, track):
    if action in ("5", "7"):
        return {"mode": "convert_one" if action == "7" else "keep_one", "track_idx": track}
    return action


def plan_audio_for(p, action, track):
    streams = [s for s in p["streams"] if s["codec_type"] == "audio"]
    return o.plan_audio_streams(streams, audio_choice_orig(action, track))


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
    "argv": build_argv,
}
GROUP_ORDER = ["text", "plan", "command", "argv"]

M_TARGET_FUNCTIONS = [
    # M1
    "format_duration", "parse_time_to_seconds", "human_size", "size_diff_str",
    "codec_display", "get_language", "get_title", "channel_layout",
    "is_commentary", "smart_title", "_parse_ffmpeg_time", "_seconds_to_hms",
    "_get_total_seconds",
    # M2 and the command line's audio and crop commands
    "plan_audio_streams", "build_audio_command", "build_crop_command",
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
    overrides = {}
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
