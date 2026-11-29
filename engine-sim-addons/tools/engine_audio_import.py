#!/usr/bin/env python3
"""
Engine Sim Audio Import Tool
============================
Drop in .wav / .ogg / .mp3 / .mp4 (also .m4a .flac .mov .mkv .webm ...) and get
an impulse-response .wav that Engine Sim can load, with the BEST section picked
automatically and a ready-made entry added to impulse_responses.mr.

Works on Windows 7 / 8 / 10 / 11 with Python 3.8 (last version for Win 7)
+ numpy + ffmpeg.exe (put ffmpeg.exe next to this script or on PATH).

Usage
-----
  GUI:          double-click run_audio_import.bat   (or: python engine_audio_import.py)
  Drag & drop:  drag audio files onto run_audio_import.bat
  CLI:          python engine_audio_import.py clip.mp3 --game "C:\\engine-sim-v0.1.14a"
                options: --mode impulse|loop   --length 0.35   --name my_sound

Modes
-----
  impulse  (default)  Engine Sim convolves exhaust pulses with this sound, so the best
                      part is a clean, strong transient followed by a smooth decay.
                      Length is 0.15-0.60 s like the stock files.
  loop                Finds the steadiest section (constant rev / tone), snaps the ends
                      to zero-crossings and crossfades them so it loops seamlessly.
                      Saved to assets/sound-library/custom/ for use as a sampler source.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import wave

import numpy as np

SR = 44100
AUDIO_EXTS = (".wav", ".ogg", ".mp3", ".mp4", ".m4a", ".flac", ".aac", ".wma",
              ".mov", ".mkv", ".webm", ".avi", ".opus")


# ----------------------------------------------------------------------------
# decoding
# ----------------------------------------------------------------------------
def find_ffmpeg():
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "ffmpeg.exe"), os.path.join(here, "ffmpeg")):
        if os.path.isfile(cand):
            return cand
    return shutil.which("ffmpeg")


def decode(path):
    """Decode any audio/video file to mono float32 @ 44.1 kHz."""
    ff = find_ffmpeg()
    if ff is None:
        if path.lower().endswith(".wav"):
            return read_wav_fallback(path)
        raise RuntimeError("ffmpeg.exe not found. Put ffmpeg.exe next to this script "
                           "(needed for mp3 / ogg / mp4).")
    cmd = [ff, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR),
           "-f", "f32le", "-"]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
    if p.returncode != 0 or not p.stdout:
        raise RuntimeError("ffmpeg could not read %s: %s" % (path, p.stderr.decode(errors="ignore")[:300]))
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def read_wav_fallback(path):
    with wave.open(path, "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sw == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128) / 128.0
    else:
        raise RuntimeError("Only 8/16-bit wav without ffmpeg. Add ffmpeg.exe for others.")
    a = a.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        x = np.arange(0, len(a), sr / SR)
        a = np.interp(x, np.arange(len(a)), a).astype(np.float32)
    return a


# ----------------------------------------------------------------------------
# analysis helpers
# ----------------------------------------------------------------------------
def rms_env(x, win):
    c = np.cumsum(np.concatenate(([0.0], x.astype(np.float64) ** 2)))
    n = len(x) - win
    if n <= 0:
        return np.array([np.sqrt(np.mean(x.astype(np.float64) ** 2))])
    return np.sqrt((c[win:win + n] - c[:n]) / win)


def trim_silence(x, thresh_db=-50):
    peak = np.max(np.abs(x)) + 1e-12
    idx = np.where(np.abs(x) > peak * 10 ** (thresh_db / 20))[0]
    if len(idx) == 0:
        return x
    return x[idx[0]:idx[-1] + 1]


# ----------------------------------------------------------------------------
# BEST-PART FINDERS
# ----------------------------------------------------------------------------
def best_impulse(x, length_s=0.35):
    """
    Score every strong transient:
      + sharp attack (peak much louder than the 10 ms before it)
      + smooth, monotonic-ish decay across the window
      + no clipping, low DC offset
      - penalise windows that keep getting louder again (other events inside)
    Returns (segment, start_sample, score).
    """
    L = int(length_s * SR)
    if len(x) < L + 200:
        pad = np.zeros(L + 200 - len(x), dtype=np.float32)
        x = np.concatenate([x, pad])
    hop = int(0.002 * SR)
    env = rms_env(x, int(0.002 * SR))
    gpeak = np.max(np.abs(x)) + 1e-12

    # candidate peaks: local maxima of the envelope above 35% of the global peak
    cands = []
    thr = 0.10 * np.max(env)
    envd = np.array([np.max(env[k:k + hop]) for k in range(0, len(env), hop)])
    for k in range(1, len(envd) - 1):
        if envd[k] >= thr and envd[k] == np.max(envd[max(0, k - 25):k + 26]):  # +-50 ms
            cands.append(k * hop + int(np.argmax(env[k * hop:k * hop + hop])))
    if not cands:
        cands = [int(np.argmax(env))]

    # walk each candidate back to its true onset (where the envelope is still < 25 % of the peak)
    onsets = []
    for c in cands:
        j = c
        lim = max(0, c - int(0.060 * SR))
        while j > lim and env[j] > 0.25 * env[c]:
            j -= 4
        onsets.append(max(0, j))
    cands = sorted(set(onsets))

    best = (None, 0, -1e9)
    pre = int(0.002 * SR)  # start 2 ms before the attack
    for pk in cands:
        s = max(0, pk - pre)
        if s + L > len(x):
            s = len(x) - L
        seg = x[s:s + L]
        e = rms_env(seg, int(0.005 * SR))
        if len(e) < 8:
            continue
        pkpos = int(np.argmax(e))
        # attack sharpness: peak vs. the 25 ms of REAL audio before it (not the window)
        pk_abs = s + pkpos * 1 + int(0.0025 * SR)
        a0 = max(0, pk_abs - int(0.030 * SR))
        a1 = max(a0 + 1, pk_abs - int(0.005 * SR))
        before = np.sqrt(np.mean(x[a0:a1].astype(np.float64) ** 2)) + 1e-6
        attack = min(e[pkpos] / before, 40.0)
        # decay quality: after the peak, envelope should fall; count re-rises
        tail = e[pkpos:]
        if len(tail) < 6:
            continue
        tail_db = 20 * np.log10(tail / (tail[0] + 1e-12) + 1e-9)
        rises = np.sum(np.diff(tail) > 0.15 * tail[0])
        decay_depth = -np.clip(tail_db[-1], -60, 0)          # want ~ -40 dB or more by the end
        clip = np.mean(np.abs(seg) > 0.98 * gpeak) * 100
        loud = np.max(np.abs(seg)) / gpeak
        dirty = 4.0 * min(before / (0.25 * gpeak), 2.0)          # noisy lead-in = overlapping event
        dc = 6.0 * abs(np.mean(seg)) / (np.sqrt(np.mean(seg ** 2)) + 1e-9)   # clicks/thumps have DC
        score = (1.5 * np.log1p(attack) + 0.06 * decay_depth - 1.2 * rises
                 - 4.0 * clip + 2.0 * loud - dirty - dc)
        if score > best[2]:
            best = (seg.copy(), s, score)
    return best


def best_loop(x, length_s=1.0):
    """
    Steadiest section: lowest RMS variation + lowest spectral flux.
    Ends are snapped to rising zero-crossings and crossfaded for a seamless loop.
    """
    L = int(length_s * SR)
    if len(x) < L:
        L = len(x)
    frame, hop = 1024, 512
    nfr = max(1, (len(x) - frame) // hop)
    win = np.hanning(frame).astype(np.float32)
    mags = np.empty((nfr, frame // 2 + 1), dtype=np.float32)
    for i in range(nfr):
        mags[i] = np.abs(np.fft.rfft(x[i * hop:i * hop + frame] * win))
    flux = np.concatenate(([0.0], np.sqrt(np.sum(np.diff(mags, axis=0) ** 2, axis=1))))
    rms = np.sqrt(np.mean(
        np.stack([x[i * hop:i * hop + frame] ** 2 for i in range(nfr)]), axis=1))
    per = max(1, L // hop)
    best, bs = 1e18, 0
    gm = np.mean(rms) + 1e-9
    for i in range(0, max(1, nfr - per), 2):
        r = rms[i:i + per]
        f = flux[i:i + per]
        if np.mean(r) < 0.35 * gm:          # skip quiet/gap regions
            continue
        score = np.std(r) / (np.mean(r) + 1e-9) + 0.5 * np.mean(f) / (np.mean(mags) + 1e-9)
        if score < best:
            best, bs = score, i * hop
    seg = x[bs:bs + L].copy()
    # snap to rising zero crossings
    zc = np.where((seg[:-1] <= 0) & (seg[1:] > 0))[0]
    if len(zc) >= 2:
        seg = seg[zc[0]:zc[-1]]
    # seamless loop: crossfade tail into head
    xf = min(int(0.05 * SR), len(seg) // 4)
    if xf > 16:
        fade = np.linspace(0, 1, xf, dtype=np.float32)
        head, tail = seg[:xf].copy(), seg[-xf:].copy()
        seg = seg[:-xf]
        seg[:xf] = head * fade + tail * (1 - fade)
    return seg, bs, -best


# ----------------------------------------------------------------------------
# output
# ----------------------------------------------------------------------------
def finish_impulse(seg):
    seg = seg - np.mean(seg)                          # remove DC
    n = len(seg)
    fi = min(int(0.0005 * SR), n // 10)               # 0.5 ms fade-in (no click)
    if fi > 1:
        seg[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    fo = int(n * 0.25)                                # fade last 25 %
    seg[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32) ** 2
    return seg


def write_wav16(path, x, peak=0.89):
    m = np.max(np.abs(x)) + 1e-12
    y = np.clip(x / m * peak, -1, 1)
    pcm = (y * 32767).astype("<i2")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(os.path.basename(s))[0]).strip("_").lower()
    return s or "custom_sound"


def register_in_mr(game_dir, ident, rel_wav, volume=0.01):
    """Add `output <ident>: impulse_response(...)` to es/sound-library/impulse_responses.mr."""
    mr = os.path.join(game_dir, "es", "sound-library", "impulse_responses.mr")
    if not os.path.isfile(mr):
        return None
    data = open(mr, "rb").read().decode("utf-8", "ignore")
    if re.search(r"output\s+%s\s*:" % re.escape(ident), data):
        return mr  # already registered
    bak = mr + ".bak"
    if not os.path.isfile(bak):
        shutil.copy2(mr, bak)
    entry = ('    output %s:\r\n        impulse_response(filename: "%s", volume: %s);\r\n'
             % (ident, rel_wav.replace("\\", "/"), volume))
    i = data.rstrip().rfind("}")
    data = data[:i] + "\r\n" + entry + data[i:]
    open(mr, "wb").write(data.encode("utf-8"))
    return mr


def process(path, game_dir, mode="impulse", length=None, name=None, log=print):
    log("Reading %s ..." % os.path.basename(path))
    x = trim_silence(decode(path))
    if len(x) < 2000:
        raise RuntimeError("Audio is empty or too short.")
    ident = safe_name(name or path)
    if mode == "loop":
        seg, start, score = best_loop(x, length or 1.0)
        rel = "custom/%s_loop.wav" % ident
    else:
        seg, start, score = best_impulse(x, length or 0.35)
        seg = finish_impulse(seg)
        rel = "custom/%s.wav" % ident
        ident = ident
    out = os.path.join(game_dir, "assets", "sound-library", rel.replace("/", os.sep))
    write_wav16(out, seg)
    log("  best part: %.3f s -> %.3f s  (score %.2f, %d ms)"
        % (start / SR, (start + len(seg)) / SR, score, int(len(seg) / SR * 1000)))
    log("  saved: %s" % out)
    if mode == "impulse":
        mr = register_in_mr(game_dir, "custom_" + ident, rel)
        if mr:
            log("  registered as ir_lib.custom_%s in impulse_responses.mr" % ident)
            log("  use it in an engine:  impulse_response: ir_lib.custom_%s" % ident)
        else:
            log("  (impulse_responses.mr not found - set the game folder correctly)")
    return out


# ----------------------------------------------------------------------------
# GUI / CLI
# ----------------------------------------------------------------------------
def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    root = tk.Tk()
    root.title("Engine Sim Audio Import")
    root.geometry("620x420")
    game = tk.StringVar(value=os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    mode = tk.StringVar(value="impulse")
    length = tk.StringVar(value="0.35")
    files = []

    f = ttk.Frame(root, padding=10)
    f.pack(fill="both", expand=True)
    ttk.Label(f, text="Engine Sim folder (contains assets/ and es/):").grid(row=0, column=0, sticky="w")
    ttk.Entry(f, textvariable=game, width=60).grid(row=1, column=0, sticky="we")
    ttk.Button(f, text="Browse", command=lambda: game.set(filedialog.askdirectory() or game.get())).grid(row=1, column=1)
    ttk.Radiobutton(f, text="Impulse response (engine sound for the sim)", variable=mode, value="impulse").grid(row=2, column=0, sticky="w")
    ttk.Radiobutton(f, text="Seamless loop (sampler source)", variable=mode, value="loop").grid(row=3, column=0, sticky="w")
    ttk.Label(f, text="Length in seconds (0.15-0.6 impulse, 0.5-3 loop):").grid(row=4, column=0, sticky="w")
    ttk.Entry(f, textvariable=length, width=8).grid(row=4, column=1)
    lb = tk.Listbox(f, height=6)
    lb.grid(row=5, column=0, columnspan=2, sticky="we", pady=6)
    log = tk.Text(f, height=9)
    log.grid(row=7, column=0, columnspan=2, sticky="nsew")
    f.columnconfigure(0, weight=1)

    def say(s):
        log.insert("end", s + "\n"); log.see("end"); root.update()

    def add():
        for p in filedialog.askopenfilenames(
                filetypes=[("Audio/Video", " ".join("*" + e for e in AUDIO_EXTS)), ("All", "*.*")]):
            files.append(p); lb.insert("end", p)

    def run():
        for p in files:
            try:
                process(p, game.get(), mode.get(), float(length.get()), log=say)
            except Exception as e:  # noqa
                say("ERROR: %s" % e)
        say("Done. Restart Engine Sim to load new sounds.")

    ttk.Button(f, text="Add files (wav/ogg/mp3/mp4)...", command=add).grid(row=6, column=0, sticky="w")
    ttk.Button(f, text="Find best part && export", command=run).grid(row=6, column=1)
    for p in sys.argv[1:]:
        if os.path.isfile(p):
            files.append(p); lb.insert("end", p)
    root.mainloop()


def main():
    ap = argparse.ArgumentParser(description="Engine Sim audio import")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--game", default=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
    ap.add_argument("--mode", choices=["impulse", "loop"], default="impulse")
    ap.add_argument("--length", type=float)
    ap.add_argument("--name")
    ap.add_argument("--gui", action="store_true")
    a = ap.parse_args()
    if a.gui or not a.files:
        sys.argv = [sys.argv[0]] + [f for f in a.files]
        return gui()
    for p in a.files:
        process(p, a.game, a.mode, a.length, a.name)


if __name__ == "__main__":
    main()
