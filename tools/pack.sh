#!/usr/bin/env bash
# Builds, finishes and packs MKV Toolkit: bash tools/pack.sh VERSION FOLDER
#
# What to publish ends up in FOLDER/release: MKVToolkit-Setup.exe,
# MKVToolkit-VERSION-full.nupkg and releases.win.json. Builds are unsigned, like Phial's.
# Needs blood, python (or the Python in LOCALAPPDATA) and vpk.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

version="${1:?which version?}"
work="${2:?into which folder?}"

source_version=$(sed -n 's/^pub const APP_VERSION: str = "\([^"]*\)"$/\1/p' app/update.blood | head -n 1)
if [[ "$source_version" != "$version" ]]; then
  echo "VERSION $version does not match APP_VERSION ${source_version:-<missing>} in app/update.blood." >&2
  exit 1
fi

if python -c "" >/dev/null 2>&1; then
  py=(python)
elif [[ -x "$LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe" ]]; then
  py=("$LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe")
elif py -3 -c "" >/dev/null 2>&1; then
  py=(py -3)
else
  echo "Python is not installed." >&2
  exit 1
fi

[[ ! -e "$work" ]] || { echo "$work is already there." >&2; exit 1; }
mkdir -p "$work/app" "$work/packed"

build() {
  blood build "$1.main" -o "$2" --release
  "${py[@]}" tools/finish.py "$2" "$3" "$version"
}
build app "$work/app/mkvtoolkit.exe" "MKV Toolkit"

# Blood programs need Microsoft's C runtime, which a fresh Windows does not have.
runtime=("/c/Program Files (x86)/Microsoft Visual Studio/"*/*/VC/Redist/MSVC/*/x64/*CRT/vcruntime140.dll)
if [[ ! -f "${runtime[-1]}" ]]; then
  echo "vcruntime140.dll was not found in the Visual Studio redistributable folders." >&2
  exit 1
fi
cp -- "${runtime[-1]}" "$work/app/"
# The licence of what this program is made from asks to go with every copy.
cp -- LICENSE LICENSE-THIRD-PARTY.md "$work/app/"

# vpk signs nothing here; it builds the installer, the package and the feed.
vpk_version="1.2.161"
if command -v vpk >/dev/null 2>&1; then
  vpk_cmd=(vpk)
elif command -v dotnet >/dev/null 2>&1; then
  vpk_cmd=(dotnet tool exec --yes "vpk@$vpk_version" --)
else
  echo "vpk is not installed, and dotnet is not available to run it from the NuGet cache." >&2
  exit 1
fi

"${vpk_cmd[@]}" pack -u MKVToolkit -v "$version" -p "$work/app" -e mkvtoolkit.exe \
  --packTitle "MKV Toolkit" --packAuthors stefvvn -i tools/mkvtoolkit.ico \
  -c win -r win-x64 -o "$work/packed" --delta None --noPortable --skipVeloAppCheck \
  --shortcuts StartMenuRoot

out="$work/release"
mkdir -p "$out"
cp -- "$work"/packed/*Setup.exe "$out/MKVToolkit-Setup.exe"
cp -- "$work"/packed/*-full.nupkg "$work/packed/releases.win.json" "$out/"
ls -l "$out"
