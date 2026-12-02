# -*- coding: utf-8 -*-
"""Unpack nscript.dat with NSDEC.exe into a staging dir (readme.txt included).

NSDEC reads nscript.dat from ITS OWN folder and writes result.txt there.
Copy NSDEC.exe + envdata + readme.txt + nscript.dat into a staging folder,
run it there with a hidden window, wait for result.txt, copy back to game root
as result.ja.txt. Never overwrite the original nscript.dat.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

from config import add_args, paths_from_args, jp_path, w_path


def main():
    p = argparse.ArgumentParser()
    add_args(p)
    p.add_argument("--timeout", type=int, default=90)
    a = p.parse_args()
    c = paths_from_args(a)
    tools = c["tools"]
    nsc = os.path.join(tools, "NSDEC.exe")
    src = jp_path(c, "nscript.dat")
    if not os.path.isfile(nsc):
        sys.exit("NSDEC.exe not found: " + nsc)
    if not os.path.isfile(src):
        sys.exit("nscript.dat not found in game root: " + src)

    stage = w_path(c, "unpack_stage")
    os.makedirs(stage, exist_ok=True)
    for name in ("NSDEC.exe", "envdata", "readme.txt"):
        s = os.path.join(tools, name)
        if os.path.exists(s):
            shutil.copy2(s, os.path.join(stage, name))
    shutil.copy2(src, os.path.join(stage, "nscript.dat"))
    out = os.path.join(stage, "result.txt")
    if os.path.exists(out):
        os.remove(out)

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
    proc = subprocess.Popen([nsc], cwd=stage, startupinfo=si, creationflags=flags,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.time() + a.timeout
    while time.time() < deadline:
        if os.path.exists(out) and os.path.getsize(out) > 0:
            time.sleep(1)
            break
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    else:
        proc.terminate()
        sys.exit("NSDEC timeout; check the staging folder: " + stage)
    if not os.path.exists(out) or os.path.getsize(out) == 0:
        sys.exit("NSDEC produced no result.txt; staging: " + stage)

    bak = jp_path(c, "result.ja.txt")
    shutil.copy2(out, bak)
    print("wrote", bak, os.path.getsize(bak), "bytes")
    print("staging kept at", stage, "(delete after verification to save space)")


if __name__ == "__main__":
    main()
