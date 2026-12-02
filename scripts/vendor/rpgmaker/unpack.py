#!/usr/bin/env python3
"""Step 1: unpack a packed RPG Maker game (Enigma Virtual Box) into original/www.

Also handles a game that is already an unpacked folder: set source_www in config and
this step just verifies/copies it. Records SHA256 baseline and waits for the unpacker
log to stabilize before copying (never kill the unpacker early — that drops js/index.html).

    python unpack.py
    python unpack.py --sha-only        # only record the original exe fingerprint
"""
import os, sys, subprocess, time, shutil, hashlib, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_config, p, log


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def wait_log_stable(logp, checks=6, interval=2):
    """Return when log size has not changed for `checks` consecutive reads."""
    last = -1
    stable = 0
    for _ in range(120):
        sz = os.path.getsize(logp) if os.path.exists(logp) else 0
        if sz == last and sz > 0:
            stable += 1
            if stable >= checks:
                return sz
        else:
            stable = 0
        last = sz
        time.sleep(interval)
    return last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sha-only", action="store_true")
    args = ap.parse_args()
    cfg = load_config()

    exe = cfg.get("game_exe", "")
    unpacker = cfg.get("unpacker_exe", "")
    src = cfg.get("source_www", "")
    out = p("original", "www")
    full = p("original", "full_extract")
    analysis = p("analysis")
    os.makedirs(analysis, exist_ok=True)

    # Already-unpacked folder: just verify and copy.
    if src:
        assert os.path.isdir(src), "source_www not found: %s" % src
        assert os.path.isdir(os.path.join(src, "data")), "no data/ under source_www: %s" % src
        log("source_www provided, skipping unpacker: %s" % src)
        if not os.path.exists(out):
            shutil.copytree(src, out)
        log("baseline www ready:", out)
        return

    assert exe and os.path.isfile(exe), "config game_exe missing/not found: %s" % exe
    fp = sha256(exe)
    with open(os.path.join(analysis, "original_exe_sha256.txt"), "w") as f:
        f.write(fp + "\n")
    log("original exe SHA256:", fp)
    if args.sha_only:
        return

    assert unpacker and os.path.isfile(unpacker), "config unpacker_exe missing/not found"
    game_dir = os.path.dirname(exe)
    dest = os.path.join(game_dir, "%DEFAULT FOLDER%")
    logp = os.path.join(game_dir, "!unpacker.log")

    # Move old extraction aside (never bulk-delete a personal dir).
    if os.path.exists(dest):
        old = dest + "_prev" + str(int(time.time()))
        os.rename(dest, old)
        log("moved old extraction to", old)
    if os.path.exists(logp):
        os.rename(logp, logp + ".old" + str(int(time.time())))

    log("running unpacker (this can take minutes)...")
    t = time.time()
    r = subprocess.run([unpacker, "/nogui", exe], capture_output=True, text=True, timeout=900)
    log("unpacker rc=%d elapsed=%.1fs" % (r.returncode, time.time() - t))
    if r.stdout.strip():
        log("stdout: " + r.stdout[:400])
    if r.stderr.strip():
        log("stderr: " + r.stderr[:400])

    logs = wait_log_stable(logp)
    log("unpacker log stabilized at", logs, "bytes")

    assert os.path.isdir(dest), "no %DEFAULT FOLDER% produced"
    www_in = os.path.join(dest, "www")
    assert os.path.isdir(www_in), "no www/ in extraction"
    for need in ("index.html", "js", "data", "fonts"):
        assert os.path.exists(os.path.join(www_in, need)), \
            "extraction looks INCOMPLETE (missing %s) — unpacker likely killed early" % need

    if os.path.exists(full):
        os.rename(full, full + "_old" + str(int(time.time())))
    shutil.copytree(dest, full, dirs_exist_ok=True)
    cnt = sum(len(fs) for _, _, fs in os.walk(full))
    tot = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(full) for f in fs)
    log("copied full extraction: %d files, %.1f MB" % (cnt, tot / 1048576))

    if os.path.exists(out):
        os.rename(out, out + "_incomplete" + str(int(time.time())))
    shutil.copytree(www_in, out)
    log("baseline www ready:", out)


if __name__ == "__main__":
    main()
