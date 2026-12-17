"""Packs "kit/Forge church laptop.zip": the two installers and the Forge's church folder (logo, colours, fonts and clip rules, which
GitHub does not hold). Run it on the design laptop, from anywhere:  python install/make_kit.py   Then put the zip on the church's Drive."""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "scripts"))
import make_church  # noqa: E402

READ = """The Forge clip studio

1. Unpack this whole zip first (Windows: right-click, Extract All).
2. Plug the laptop in and use good internet. It downloads several gigabytes.
3. Windows: double-click "Install on Windows".
   Mac: double-click "Install on a Mac". If the Mac refuses to open it, open Terminal, type  bash  and a space,
   drag "Install on a Mac" into the window and press Enter.
4. When it says Done, open "Forge clip studio" on the Desktop.

If it stops, read the line that starts with STOP, put that right and open it again. It carries on from where it was.
"""


def files():
    make_church.main(say=False)                                  # the folder as the design system has it today
    for root, _, names in os.walk(make_church.OUT):
        for name in sorted(names):
            path = os.path.join(root, name)
            yield path, "church/" + os.path.relpath(path, make_church.OUT).replace(os.sep, "/")
    for name in ("Install on Windows.cmd", "install.ps1", "Install on a Mac.command"):
        yield os.path.join(HERE, name), name


def main():
    out = os.path.join(PROJECT, "kit", "Forge church laptop.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, name in files():
            with open(path, "rb") as f:
                data = f.read()
            if name.endswith((".command", ".ps1")):
                data = data.replace(b"\r\n", b"\n")
            elif name.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type, info.create_system = zipfile.ZIP_DEFLATED, 3                      # 3: made as on a Mac, so the next line is kept
            info.external_attr = (0o100755 if name.endswith(".command") else 0o100644) << 16            # the Mac installer must stay openable
            z.writestr(info, data)
        info = zipfile.ZipInfo("READ ME FIRST.txt", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 3, 0o100644 << 16
        z.writestr(info, READ.replace("\n", "\r\n"))
    print(out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()
