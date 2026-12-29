"""checksums.txt has the lines Casals compares a sheet's pins with (scripts/release_checksums.sh)."""

import gzip
import hashlib
import io
import subprocess
import tarfile
from pathlib import Path


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def test_the_checksums_name_each_file_module_and_bundle(tmp_path):
    page = {"index.html": b"<p>", "_app/b.js": b"b", "_app/B.js": b"B", "Z.svg": b"z"}
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for name, data in page.items():
            entry = tarfile.TarInfo("./" + name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    files = {"a.wasm.gz": gzip.compress(b"module"), "a_dist.tar.gz": archive.getvalue()}
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
    script = Path(__file__).with_name("release_checksums.sh")
    out = subprocess.run([script, tmp_path], capture_output=True, text=True, check=True).stdout
    listing = "".join(f"{sha256(page[name])}  {name}\n" for name in sorted(page))
    assert [line for line in out.splitlines() if not line.startswith("#")] == [
        *(f"{sha256(data)}  {name}" for name, data in files.items()),
        f"{sha256(b'module')}  a.wasm.gz (module)",
        f"{sha256(listing.encode())}  a_dist.tar.gz (bundle)",
    ]
