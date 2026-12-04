#!/usr/bin/env python3
"""Split a long recording into separate WAV files at the silent gaps.

Usage: python3 scripts/split-cuts.py [input] [outdir] [--gap SECONDS] [--threshold PEAK]

The input is converted to 16-bit WAV with macOS `afconvert`, so AIFF works.
Pauses shorter than --gap stay inside one cut.
"""
import argparse, array, os, re, subprocess, sys, tempfile, wave

p = argparse.ArgumentParser()
p.add_argument('input', nargs='?', default='cuts.aiff')
p.add_argument('outdir', nargs='?', default='sounds')
p.add_argument('--gap', type=float, default=0.08, help='min silence (s) between cuts')
p.add_argument('--threshold', type=int, default=300, help='16-bit peak counted as sound')
p.add_argument('--pre', type=float, default=0.05, help='lead-in kept before each cut (s)')
p.add_argument('--post', type=float, default=0.15, help='tail kept after each cut (s)')
args = p.parse_args()

with tempfile.TemporaryDirectory() as tmp:
    wav = os.path.join(tmp, 'in.wav')
    subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16', args.input, wav], check=True)
    with wave.open(wav) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        samples = array.array('h', w.readframes(w.getnframes()))

if sys.byteorder == 'big':
    samples.byteswap()
frames = len(samples) // ch
win = sr // 100  # 10 ms windows

# Find loud windows, then group them into cuts separated by >= gap of silence.
cuts, start, end = [], None, None
for i in range(frames // win):
    seg = samples[i * win * ch:(i + 1) * win * ch]
    if max(map(abs, seg)) <= args.threshold:
        continue
    t0, t1 = i * win, (i + 1) * win
    if start is not None and t0 - end > args.gap * sr:
        cuts.append((start, end))
        start = None
    if start is None:
        start = t0
    end = t1
if start is not None:
    cuts.append((start, end))

os.makedirs(args.outdir, exist_ok=True)
for old in os.listdir(args.outdir):  # drop cuts left over from a previous run
    if re.fullmatch(r'cut-\d+\.wav', old):
        os.remove(os.path.join(args.outdir, old))
pre, post = int(args.pre * sr), int(args.post * sr)
for n, (s, e) in enumerate(cuts, 1):
    prev_end = cuts[n - 2][1] if n > 1 else 0
    next_start = cuts[n][0] if n < len(cuts) else frames
    s = max(prev_end, s - pre)
    e = min(next_start, e + post)
    name = os.path.join(args.outdir, f'cut-{n:02d}.wav')
    out = samples[s * ch:e * ch]
    if sys.byteorder == 'big':
        out = array.array('h', out); out.byteswap()
    with wave.open(name, 'wb') as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(out.tobytes())
    print(f'{name}  {s / sr:7.2f}s - {e / sr:7.2f}s  ({(e - s) / sr:.2f}s)')
