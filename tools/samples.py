"""Make small test samples with ffmpeg.  Usage: python tools/samples.py <folder>

Writes 3 second MKV files and checks them with ffprobe.  Nothing is written
outside <folder> (intermediates live in a temporary folder that is removed).
"""
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")

FFMPEG = r"E:\DoVi Scripts\tools\ffmpeg.exe"
FFPROBE = r"E:\DoVi Scripts\tools\ffprobe.exe"
MKVMERGE = r"E:\DoVi Scripts\tools\mkvtoolnix\mkvmerge.exe"


def font_source():
    fonts = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for name in ("arial.ttf", "segoeui.ttf", "calibri.ttf"):
        candidate = fonts / name
        if candidate.exists():
            return candidate
    raise SystemExit("samples: no Windows font found for the attached-font sample")

DURATION = 3


def run(cmd, quiet=True):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        tail = "\n".join((r.stderr or r.stdout or "").splitlines()[-12:])
        raise RuntimeError("command failed:\n  " + " ".join(cmd) + "\n" + tail)
    return r


def lavfi_video():
    return "testsrc2=size=320x180:rate=24:duration=%d" % DURATION


def lavfi_audio(freq=440):
    return "sine=frequency=%d:sample_rate=48000:duration=%d" % (freq, DURATION)


def base_video(out, codec="libx264", pix_fmt="yuv420p", extra=()):
    args = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", lavfi_video(),
            "-map", "0:v", "-c:v", codec, "-preset", "ultrafast",
            "-pix_fmt", pix_fmt]
    args.extend(extra)
    args.append(str(out))
    run(args)


def audio_file(out, codec, freq=440, channels=None, layout=None, extra=()):
    args = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", lavfi_audio(freq),
            "-c:a", codec]
    if channels is not None:
        args += ["-ac", str(channels)]
    if layout is not None:
        args += ["-channel_layout", layout]
    args += list(extra)
    args.append(str(out))
    run(args)


def ass_text():
    return """[Script Info]
ScriptType: v4.00+
PlayResX: 320
PlayResY: 180

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:03.00,Default,,0,0,0,,Hello café
"""


def srt_text():
    return "1\n00:00:00,000 --> 00:00:03,000\nHello café\n"


def pgs_bytes():
    """A real PGS stream with one visible 200x100 white rectangle at (60, 40).

    PCS, WDS, PDS, ODS and END segments are written byte by byte; ffmpeg has
    no PGS encoder.  The rectangle is painted from t=0 to t=2 s.
    """
    W, H = 320, 180
    X, Y, OW, OH = 60, 40, 200, 100

    def seg(pts, kind, payload):
        return b"PG" + struct.pack(">II", pts, 0) + bytes([kind]) + struct.pack(">H", len(payload)) + payload

    def pcs(comp, state, count):
        p = struct.pack(">HHBHBBBB", W, H, 0x10, comp, state, 0, 0, count)
        if count:
            p += struct.pack(">HBBHH", 0, 0, 0, X, Y)
        return p

    def wds():
        return bytes([1, 0]) + struct.pack(">HHHH", X, Y, OW, OH)

    def pds():
        # color 0 transparent black, color 1 opaque white
        return bytes([0, 0,
                      0, 16, 128, 128, 0,
                      1, 235, 128, 128, 255])

    def ods():
        # 0x00 introduces a run: flags 0xC0 = long run + colour byte, then
        # run length big-endian (200), colour index 1, then 0x00 0x00 = new line.
        line = bytes([0x00, 0xC0, OW & 0xFF, 1, 0x00, 0x00])
        rle = line * OH
        p = struct.pack(">HBB", 0, 0, 0xC0)
        p += struct.pack(">I", len(rle) + 4)[1:]
        p += struct.pack(">HH", OW, OH) + rle
        return p

    b = bytearray()
    for part in (seg(0, 0x16, pcs(0, 0x80, 1)), seg(0, 0x17, wds()),
                 seg(0, 0x14, pds()), seg(0, 0x15, ods()), seg(0, 0x80, b""),
                 seg(90000 * 2, 0x16, pcs(1, 0x00, 0)), seg(90000 * 2, 0x80, b"")):
        for byte in part:
            b.append(byte)
    return bytes(b)


def make_all(folder):
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    font = font_source()
    font_name = font.name
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="mkvtoolkit_samples_"))
    try:
        video = tmp / "video_h264.mkv"
        base_video(video)

        # 1. DTS + AC-3, name with spaces, an accent and an apostrophe
        f1 = folder / "01 DTS + AC-3 café's.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-f", "lavfi", "-i", lavfi_audio(660),
             "-map", "0:v", "-map", "1:a", "-map", "2:a",
             "-c:v", "copy", "-c:a:0", "dca", "-strict", "-2", "-ac:a:0", "6", "-b:a:0", "768k",
             "-c:a:1", "ac3", "-ac:a:1", "6", "-b:a:1", "192k",
             str(f1)])

        # 2. TrueHD 5.1.  The ffmpeg truehd encoder stops at 5.1(side).
        # Real 7.1 coverage is the FLAC 7.1 track in sample 03.
        f2 = folder / "02 TrueHD 5.1.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(523),
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "truehd", "-strict", "-2",
             "-ac", "6", "-channel_layout", "5.1(side)",
             str(f2)])

        # 3. FLAC + Opus, accented name
        f3 = folder / "03 FLAC + Opus Crème d'été.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-f", "lavfi", "-i", lavfi_audio(660),
             "-map", "0:v", "-map", "1:a", "-map", "2:a",
             "-c:v", "copy", "-c:a:0", "flac",
             "-ac:a:0", "8", "-channel_layout:a:0", "7.1",
             "-c:a:1", "libopus", "-ac:a:1", "2", "-b:a:1", "96k",
             str(f3)])

        # 4. ASS + SRT
        ass = tmp / "subs.ass"
        srt = tmp / "subs.srt"
        ass.write_text(ass_text(), encoding="utf-8", newline="\n")
        srt.write_text(srt_text(), encoding="utf-8", newline="\n")
        f4 = folder / "04 ASS + SRT L'épisode.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-i", str(ass), "-i", str(srt),
             "-map", "0:v", "-map", "1:a", "-map", "2:s", "-map", "3:s",
             "-c:v", "copy", "-c:a", "ac3", "-ac:a", "6", "-b:a", "192k",
             "-c:s:0", "copy", "-c:s:1", "copy",
             str(f4)])

        # 5. HDR10 10 bit, mastering and light level metadata in the container
        hdr_video = tmp / "hdr_video.mkv"
        base_video(hdr_video, "libx265", "yuv420p10le",
                   ["-color_primaries", "bt2020", "-color_trc", "smpte2084",
                    "-colorspace", "bt2020nc",
                    "-x265-params", "hdr-opt=1:repeat-headers=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,1):max-cll=1000,400"])
        hdr_audio = tmp / "hdr_audio.mkv"
        audio_file(hdr_audio, "ac3", 440, 6, "5.1(side)", ["-b:a", "192k"])
        hdr_srt = tmp / "hdr.srt"
        hdr_srt.write_text(srt_text(), encoding="utf-8", newline="\n")
        if not pathlib.Path(MKVMERGE).exists():
            raise SystemExit("samples: mkvmerge not found at " + MKVMERGE +
                             "; it is required to write HDR10 mastering and light level data into the container")
        f5 = folder / "05 HDR10 Mastering L'Écran.mkv"
        run([MKVMERGE, "-q", "-o", str(f5),
             "--color-transfer-characteristics", "0:16",
             "--color-primaries", "0:9",
             "--color-matrix-coefficients", "0:9",
             "--chromaticity-coordinates", "0:0.708,0.292,0.170,0.797,0.131,0.046",
             "--white-color-coordinates", "0:0.3127,0.3290",
             "--max-luminance", "0:1000", "--min-luminance", "0:0.0001",
             "--max-content-light", "0:1000", "--max-frame-light", "0:400",
             str(hdr_video), str(hdr_audio), str(hdr_srt)])

        # 6. 8-bit SDR
        f6 = folder / "06 SDR 8-bit café.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "ac3", "-ac:a", "2", "-b:a", "128k",
             "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
             str(f6)])

        # 7. No audio
        f7 = folder / "07 No audio file's.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video), "-map", "0:v", "-c:v", "copy", str(f7)])

        # 8. A real PGS stream, written byte by byte
        sup = tmp / "subs.sup"
        sup.write_bytes(pgs_bytes())
        f8 = folder / "08 PGS Crème's.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-i", str(sup),
             "-map", "0:v", "-map", "1:a", "-map", "2:s",
             "-c:v", "copy", "-c:a", "ac3", "-ac:a", "6", "-b:a", "192k",
             "-c:s", "copy", str(f8)])

        # 9. Cover picture + ASS subtitle with an attached font
        cover = tmp / "cover.png"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1",
             "-frames:v", "1", str(cover)])
        attached_font = tmp / font_name
        shutil.copyfile(font, attached_font)
        f9 = folder / "09 Cover + ASS font L'été.mkv"
        run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(video),
             "-f", "lavfi", "-i", lavfi_audio(440),
             "-f", "lavfi", "-i", lavfi_audio(660),
             "-i", str(ass),
             "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s",
             "-c:v", "copy",
             "-c:a:0", "dca", "-strict", "-2", "-ac:a:0", "6", "-b:a:0", "768k",
             "-c:a:1", "ac3", "-ac:a:1", "6", "-b:a:1", "192k",
             "-c:s", "copy",
             "-attach", str(cover), "-metadata:s:t:0", "mimetype=image/png",
             "-metadata:s:t:0", "filename=cover.png",
             "-attach", str(attached_font), "-metadata:s:t:1", "mimetype=font/ttf",
             "-metadata:s:t:1", f"filename={font_name}",
             str(f9)])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    expected = [
        {"name": "01 DTS + AC-3 café's.mkv", "video": 1, "audio": ["dts", "ac3"], "subs": [],
         "channels": [6, 6]},
        {"name": "02 TrueHD 5.1.mkv", "video": 1, "audio": ["truehd"], "subs": [],
         "channels": [6]},
        {"name": "03 FLAC + Opus Crème d'été.mkv", "video": 1, "audio": ["flac", "opus"], "subs": [],
         "channels": [8, 2], "layout0": "7.1"},
        {"name": "04 ASS + SRT L'épisode.mkv", "video": 1, "audio": ["ac3"], "subs": ["ass", "subrip"],
         "channels": [6]},
        {"name": "05 HDR10 Mastering L'Écran.mkv", "video": 1, "audio": ["ac3"], "subs": ["subrip"],
         "channels": [6]},
        {"name": "06 SDR 8-bit café.mkv", "video": 1, "audio": ["ac3"], "subs": [],
         "channels": [2]},
        {"name": "07 No audio file's.mkv", "video": 1, "audio": [], "subs": [], "channels": []},
        {"name": "08 PGS Crème's.mkv", "video": 1, "audio": ["ac3"], "subs": ["hdmv_pgs_subtitle"],
         "channels": [6]},
        {"name": "09 Cover + ASS font L'été.mkv", "video": 1, "cover": 1, "audio": ["dts", "ac3"],
         "subs": ["ass"], "channels": [6, 6], "fonts": [font_name]},
    ]
    check(folder, expected)


def probe(path):
    r = run([FFPROBE, "-v", "error", "-print_format", "json",
             "-show_streams", "-show_format", str(path)])
    return json.loads(r.stdout)


def check_pgs_visible(path, tmp):
    """Burn the PGS stream onto black with the CPU overlay filter and check its 200x100 block."""
    r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", "color=c=black:s=320x180:r=24:d=%d" % DURATION,
                        "-i", str(path),
                        "-filter_complex", "[0:v][1:s:0]overlay",
                        "-frames:v", "3", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("PGS: overlay failed: " + r.stderr.decode("utf-8", "replace")[-200:])
    w, h = 320, 180
    frame_size = w * h * 3
    best = None
    for idx in range(min(3, len(r.stdout) // frame_size)):
        frame = r.stdout[idx * frame_size:(idx + 1) * frame_size]
        rch = frame[0::3]
        total = sum(rch)
        nonzero = sum(1 for b in rch if b > 20)
        if best is None or total > best[0]:
            best = (total, nonzero, len(rch))
    if best is None:
        raise RuntimeError("PGS: overlay produced no frames")
    total, nonzero, count = best
    want = 200 * 100
    if nonzero < want * 0.9 or nonzero > want * 1.1 or nonzero == 0 or total / nonzero < 180:
        raise RuntimeError(f"PGS: overlaid picture not visible (lit {nonzero}/{want}, avg {total / max(1, nonzero):.1f})")
    return total / nonzero


def check(folder, expected):
    errors = []
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="mkvtoolkit_samples_check_"))
    try:
        for e in expected:
            name = e["name"]
            path = folder / name
            if not path.exists():
                errors.append(f"{name}: missing")
                continue
            info = probe(path)
            streams = info.get("streams", [])
            videos = [s for s in streams if s.get("codec_type") == "video" and
                      not s.get("disposition", {}).get("attached_pic")]
            covers = [s for s in streams if s.get("codec_type") == "video" and
                      s.get("disposition", {}).get("attached_pic")]
            audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
            a = [s.get("codec_name", "?") for s in audio_streams]
            s = [s.get("codec_name", "?") for s in streams if s.get("codec_type") == "subtitle"]
            ch = [s.get("channels") for s in audio_streams]
            fonts = [s.get("tags", {}).get("filename", "") for s in streams
                     if s.get("codec_type") == "attachment"]
            dur = float(info.get("format", {}).get("duration", "0") or 0)
            if len(videos) != e["video"]:
                errors.append(f"{name}: video streams {len(videos)} != {e['video']}")
            if len(covers) != e.get("cover", 0):
                errors.append(f"{name}: cover streams {len(covers)} != {e.get('cover', 0)}")
            if a != e["audio"]:
                errors.append(f"{name}: audio {a} != {e['audio']}")
            if s != e["subs"]:
                errors.append(f"{name}: subtitles {s} != {e['subs']}")
            if ch != e["channels"]:
                errors.append(f"{name}: audio channels {ch} != {e['channels']}")
            if fonts != e.get("fonts", []):
                errors.append(f"{name}: font attachments {fonts} != {e.get('fonts', [])}")
            if e.get("layout0") and (not audio_streams or audio_streams[0].get("channel_layout") != e["layout0"]):
                errors.append(f"{name}: first audio layout != {e['layout0']}")
            if not (2.0 <= dur <= 5.0):
                errors.append(f"{name}: duration {dur} not in 2..5 s")
            if name.startswith("05 "):
                v = videos[0] if videos else {}
                if v.get("pix_fmt") != "yuv420p10le":
                    errors.append(f"{name}: pix_fmt {v.get('pix_fmt')!r} != yuv420p10le")
                if v.get("color_transfer") != "smpte2084" or v.get("color_primaries") != "bt2020":
                    errors.append(f"{name}: HDR colour tags {v.get('color_transfer')}/{v.get('color_primaries')}")
                sd = v.get("side_data_list", [])
                if not any("mastering display" in x.get("side_data_type", "").lower() for x in sd):
                    errors.append(f"{name}: no mastering display side data in the stream")
                if not any("content light level" in x.get("side_data_type", "").lower() for x in sd):
                    errors.append(f"{name}: no content light level side data in the stream")
            if name.startswith("06 "):
                v = videos[0] if videos else {}
                if v.get("pix_fmt") != "yuv420p":
                    errors.append(f"{name}: pix_fmt {v.get('pix_fmt')!r} != yuv420p")
            if "hdmv_pgs_subtitle" in s:
                try:
                    avg = check_pgs_visible(path, tmp)
                    print(f"{name}: PGS visible frame avg {avg:.1f}")
                except Exception as ex:
                    errors.append(f"{name}: {ex}")
            print(f"{name}: video={[v.get('codec_name') for v in videos]} audio={a} channels={ch} subs={s} dur={dur:.2f}s")
            if e.get("cover") or e.get("fonts"):
                print(f"{name}: cover={len(covers)} font={fonts}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if errors:
        print("samples: errors:", file=sys.stderr)
        for err in errors:
            print("  " + err, file=sys.stderr)
        raise SystemExit(1)
    print(f"samples: {len(expected)} files ok in {folder}")


def main():
    if len(sys.argv) != 2:
        print("usage: python tools/samples.py <folder>", file=sys.stderr)
        raise SystemExit(2)
    make_all(sys.argv[1])


if __name__ == "__main__":
    main()
