#!/usr/bin/env bash
# Fetch MPFB2 (MakeHuman Plugin For Blender, GPL-3) into vendor/mpfb (not committed: ~80 MB of targets/assets).
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
git clone --depth 1 --filter=blob:none --sparse https://github.com/makehumancommunity/mpfb2.git "$tmp/mpfb2"
git -C "$tmp/mpfb2" sparse-checkout set src/mpfb
mkdir -p vendor && rm -rf vendor/mpfb && cp -r "$tmp/mpfb2/src/mpfb" vendor/mpfb
rm -rf "$tmp"
echo "MPFB2 -> vendor/mpfb"
