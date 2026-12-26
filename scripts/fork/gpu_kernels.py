# fork: hr_update. Gets the official Cycles kernels for NVIDIA and the OptiX headers for the build.
"""Usage: gpu_kernels.py <blender version> <optix version> <output folder>

Called by gpu_kernels.cmake while CMake configures, so it runs with the Python in Blender's
libraries (no extra packages). The kernels are taken out of the official `bpy` package for the same
release on PyPI with range requests: about 35 MB instead of the whole 360 MB. Downloads go through
curl, which is part of Windows and uses its certificates.

Fills <output folder>/lib (*.zst) and <output folder>/optix/include, then writes `done`.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

KERNEL = re.compile(r"/cycles/lib/(kernel_(?:sm_|compute_|optix)\w*\.(?:cubin|ptx)\.zst)$")
CHUNK = 4 << 20


def fetch(url, *args):
    cmd = ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "4", *args, url]
    return subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout


class RemoteFile(io.RawIOBase):
    """A file on a web server, read piece by piece."""

    def __init__(self, url, size):
        self.url, self.size, self.pos = url, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence] + offset
        return self.pos

    def readinto(self, buffer):
        want = min(len(buffer), self.size - self.pos)
        if want <= 0:
            return 0
        data = fetch(self.url, "--range", "{}-{}".format(self.pos, self.pos + want - 1))
        if len(data) != want:
            raise OSError("asked for {} bytes, got {}".format(want, len(data)))
        buffer[:want] = data
        self.pos += want
        return want


def get_kernels(version, folder):
    info = json.loads(fetch("https://pypi.org/pypi/bpy/{}/json".format(version)))
    wheel = next(f for f in info["urls"] if f["filename"].endswith("win_amd64.whl"))
    names = []
    with zipfile.ZipFile(io.BufferedReader(RemoteFile(wheel["url"], wheel["size"]), CHUNK)) as package:
        for item in package.infolist():
            m = KERNEL.search(item.filename)
            if m:
                with open(os.path.join(folder, m.group(1)), "wb") as fh:
                    fh.write(package.read(item))  # zipfile checks the CRC.
                names.append(m.group(1))
    for prefix in ("kernel_sm_", "kernel_compute_", "kernel_optix"):
        if not any(n.startswith(prefix) for n in names):
            raise OSError("no {}* in {}".format(prefix, wheel["filename"]))


def get_optix_headers(version, folder):
    url = "https://github.com/NVIDIA/optix-dev/archive/refs/tags/v{}.zip".format(version)
    with zipfile.ZipFile(io.BytesIO(fetch(url))) as package:
        for item in package.infolist():
            path = item.filename.partition("/")[2]  # Without the "optix-dev-<version>" folder.
            if path.startswith("include/") and not item.is_dir() and ".." not in path:
                target = os.path.join(folder, *path.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as fh:
                    fh.write(package.read(item))
    if not os.path.isfile(os.path.join(folder, "include", "optix.h")):
        raise OSError("no optix.h in " + url)


def main():
    version, optix_version, out = sys.argv[1:]
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, "lib"))
    get_optix_headers(optix_version, os.path.join(out, "optix"))
    get_kernels(version, os.path.join(out, "lib"))
    with open(os.path.join(out, "done"), "w", encoding="utf-8") as fh:
        fh.write(version + "\n")


if __name__ == "__main__":
    main()
