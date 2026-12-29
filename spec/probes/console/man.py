"""Attach the toolkit's application manifest to a built console probe."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
import finish

manifest = finish.Resource(finish.RT_MANIFEST, 1, finish.LANG_EN_US, finish.manifest_bytes())
finish.write_resources(sys.argv[1], [manifest])
