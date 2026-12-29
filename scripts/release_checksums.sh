#!/bin/bash
# The checksums.txt of a release: the sha256 of every file, then what a Casals sheet pins: the module inside each
# .wasm.gz, and the bundle hash of each page, which is the sha256 of its files' sha256sum listing in path order
# (Casals, docs/BUNDLES.md). Casals installs nothing from a release whose signed checksums lack that line.
# Usage: scripts/release_checksums.sh <folder with the release files> > checksums.txt

set -euo pipefail
export LC_ALL=C  # one order of the files on every machine
cd "$1"

echo "# SHA-256 checksums for release assets"
sha256sum -- *

echo "# module sha256 (decompressed wasm; pin this on registry.wasms)"
for file in *.wasm.gz; do
    sum=$(gzip -dc -- "$file" | sha256sum | cut -c1-64)
    echo "$sum  $file (module)"
done

echo "# bundle hash (pin this on registry.bundles)"
for file in *_dist.tar.gz; do
    site=$(mktemp -d)
    tar -xzf "$file" -C "$site"
    sum=$(cd "$site" && find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum -- | sha256sum | cut -c1-64)
    echo "$sum  $file (bundle)"
    rm -r "$site"
done
