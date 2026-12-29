#!/usr/bin/env bash
# Build, finish and pack MKV Toolkit: bash tools/pack.sh VERSION FOLDER
#
# FOLDER/release receives MKVToolkit-Setup.exe, the full package and
# releases.win.json. The build is unsigned. Needs blood, Python and vpk.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

version="${1:?which version?}"
work="${2:?into which folder?}"

source_version=$(sed -n 's/^pub const APP_VERSION: str = "\([^"]*\)"$/\1/p' app/update.blood | head -n 1)
if [[ "$source_version" != "$version" ]]; then
  echo "VERSION $version does not match APP_VERSION ${source_version:-<missing>} in app/update.blood." >&2
  exit 1
fi

choose_python() {
  if python -c "" >/dev/null 2>&1; then
    PYTHON=(python)
  elif [[ -x "${LOCALAPPDATA:-}/Python/pythoncore-3.14-64/python.exe" ]]; then
    PYTHON=("$LOCALAPPDATA/Python/pythoncore-3.14-64/python.exe")
  elif py -3 -c "" >/dev/null 2>&1; then
    PYTHON=(py -3)
  else
    echo "Python is not installed." >&2
    exit 1
  fi
}

choose_vpk() {
  local version="1.2.161"
  if command -v vpk >/dev/null 2>&1; then
    VPK=(vpk)
  elif command -v dotnet >/dev/null 2>&1; then
    VPK=(dotnet tool exec --yes "vpk@$version" --)
  else
    echo "vpk is not installed, and dotnet is not available to run it from the NuGet cache." >&2
    exit 1
  fi
}

# Build one entry point and add the icon, version information and manifest.
build() {
  local module="$1"
  local output="$2"
  local title="$3"
  blood build "${module}.main" -o "$output" --release
  "${PYTHON[@]}" tools/finish.py "$output" "$title" "$version"
}

find_runtime() {
  local found=("/c/Program Files (x86)/Microsoft Visual Studio/"*/*/VC/Redist/MSVC/*/x64/*CRT/vcruntime140.dll)
  if [[ ! -f "${found[-1]}" ]]; then
    echo "vcruntime140.dll was not found in the Visual Studio redistributable folders." >&2
    exit 1
  fi
  printf '%s' "${found[-1]}"
}

pack_release() {
  local out="$1"
  mkdir -p "$out"
  cp -- "$work"/packed/*Setup.exe "$out/MKVToolkit-Setup.exe"
  cp -- "$work"/packed/*-full.nupkg "$work/packed/releases.win.json" "$out/"
  ls -l "$out"
}

choose_python
if [[ -e "$work" ]]; then
  echo "$work is already there." >&2
  exit 1
fi
mkdir -p "$work/app" "$work/packed"

build app "$work/app/mkvtoolkit.exe" "MKV Toolkit"

# Shipped along, because the program does not start on a PC without the Visual C++ runtime.
runtime=$(find_runtime)
cp -- "$runtime" "$work/app/vcruntime140.dll"
# Both licence files travel with every copy.
cp -- LICENSE LICENSE-THIRD-PARTY.md "$work/app/"

choose_vpk
"${VPK[@]}" pack -u MKVToolkit -v "$version" -p "$work/app" -e mkvtoolkit.exe \
  --packTitle "MKV Toolkit" --packAuthors stefvvn -i tools/mkvtoolkit.ico \
  -c win -r win-x64 -o "$work/packed" --delta None --noPortable --skipVeloAppCheck \
  --shortcuts StartMenuRoot

pack_release "$work/release"
