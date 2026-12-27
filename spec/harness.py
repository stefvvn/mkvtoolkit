"""Runs the window logic of the original without a window. The seed for tools/golden.py (task T1)."""
import importlib.util, sys, types, pathlib
sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
_at = pathlib.Path(__file__).resolve().parent.parent / "reference" / "mkvtoolkit.py"
_spec = importlib.util.spec_from_file_location("orig", _at)
o = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(o)
class V:
    def __init__(s, v): s.v = v
    def get(s): return s.v
    def set(s, v): s.v = v
class Any:
    """Stands for every widget: swallows calls, remembers nothing."""
    def __getattr__(s, n): return lambda *a, **k: None
def app(info, tab, files, **kw):
    a = object.__new__(o.MKVToolkitApp)
    d = dict(audio_action="1", audio_track_var=-1, subtitle_action="ass_to_srt", subtitle_track_var=-1, subtitle_burn_track_var=-1, subtitle_burn_crf_var="15",
             combined_audio_action="1", combined_audio_track_var=-1, combined_subtitle_action="copy", combined_subtitle_track_var=-1, combined_subtitle_burn_track_var=-1,
             combined_subtitle_burn_crf_var="15", crop_start="00:00:00", crop_end="00:01:00", dry_run_var=False); d.update(kw)
    for k, v in d.items(): setattr(a, k, V(v))
    a.current_info, a.current_file, a.audio_files = info, pathlib.Path(files[0]), files
    a.subtitle_files = a.combined_files = files
    a.crop_stream_vars = [(s["index"], V(True)) for s in info["streams"]]
    a.job_list, a.log, a.btn_process = Any(), Any(), Any()
    a.notebook = types.SimpleNamespace(select=lambda: 0, index=lambda _: tab)
    a.root = types.SimpleNamespace(after=lambda ms, f, *x: f(*x) if ms == 0 else None)
    return a
info = {"format": {"duration": "3725.5", "size": "1000"}, "streams": [
  {"index": 0, "codec_type": "video", "codec_name": "hevc", "width": 3840, "height": 2160},
  {"index": 1, "codec_type": "audio", "codec_name": "truehd", "channels": 8, "tags": {"language": "eng", "title": "TrueHD Atmos"}},
  {"index": 2, "codec_type": "audio", "codec_name": "ac3", "channels": 6, "tags": {"language": "eng"}},
  {"index": 3, "codec_type": "subtitle", "codec_name": "ass", "tags": {"language": "jpn"}}]}
o.probe_mkv = lambda p: info
for tab in range(4):
    a = app(info, tab, [r"C:\v\a.mkv"]); print("--", tab); print(a._result_summary()); print(a._prepare_jobs(tab))
a = app(info, 0, [r"C:\v\a.mkv", r"C:\v\b.mkv"]); a.jobs = a._prepare_jobs(0); a._cancelled = False; a._proc_holder=[None]; a._cmd_holder=[""]
seen = []; a._log = lambda m: seen.append(("log", m)); a.status_var = types.SimpleNamespace(set=lambda t: seen.append(("status", t))); a._progress = lambda p: seen.append(("pct", p)); a._set_progress = lambda p: None
a._render_job = lambda i, t, out, s, tag: seen.append(("job", i, s, tag)); a._finish = lambda ok, m: seen.append(("finish", ok, m))
a.run_options = {"dry": True, "audio_action": "2", "audio_track": -1}
a._run_audio(); print(*seen, sep="\n")
