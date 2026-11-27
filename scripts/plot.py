"""Render Rust detector output only; no detection logic, third-party packages needed."""
import csv
import math
from pathlib import Path
import struct
import wave
import argparse

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('name', nargs='?', default='beep0', choices=['beep0', 'beep1'])
name = parser.parse_args().name
rows = list(csv.DictReader((ROOT / f'analysis/{name}-goertzel.csv').open()))
with wave.open(str(ROOT / f'analysis/{name}-8k.wav')) as wav:
    rate = wav.getframerate()
    pcm = wav.readframes(wav.getnframes())
    samples = struct.unpack('<' + 'h' * (len(pcm) // 2), pcm)
duration = len(samples) / rate
parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="780" viewBox="0 0 1100 780">',
         '<rect width="1100" height="780" fill="white"/>',
         '<style>text{font:14px sans-serif;fill:#222} .grid{stroke:#ddd;stroke-width:1}</style>',
         f'<text x="75" y="25">{name}: 8 kHz / 128-sample Hann / 32-sample hop / fixed-point Goertzel 1990 Hz</text>']
left, width = 75, 990

def x(t):
    return left + width * t / duration

def panel(top, height, low, high, title, ticks):
    parts.append(f'<text x="{left}" y="{top-10}">{title}</text>')
    def y(value):
        return top + height * (high - value) / (high - low)
    for value in ticks:
        yy = y(value)
        parts.append(f'<path class="grid" d="M{left},{yy}h{width}"/>')
        parts.append(f'<text x="5" y="{yy+5}">{value:g}</text>')
    for tenth in range(0, int(duration * 2) + 1):
        t = tenth / 2
        xx = x(t)
        parts.append(f'<path class="grid" d="M{xx},{top}v{height}"/>')
        parts.append(f'<text x="{xx-10}" y="{top+height+20}">{t:g}</text>')
    return y

def line(points, color, stroke=1):
    data = ' '.join(f'{xx:.2f},{yy:.2f}' for xx, yy in points)
    parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="{stroke}" points="{data}"/>')

y = panel(65, 150, -0.12, 0.12, 'Downsampled waveform (PCM16 / 32768)', [-0.1, 0, 0.1])
# Min/max envelope keeps short peaks visible without drawing every sample.
for start in range(0, len(samples), 32):
    chunk = samples[start:start+32]
    xx = x(start / rate)
    line([(xx, y(min(chunk)/32768)), (xx, y(max(chunk)/32768))], '#64748b')

y = panel(280, 200, 0, 80, 'Power: 10 log10(max(P, 1)), arbitrary reference (not dB SPL)', [0, 20, 40, 60, 80])
for key, color in [('power', '#2563eb'), ('background', '#64748b'),
                   ('start_threshold', '#dc2626'), ('hold_threshold', '#f59e0b')]:
    line([(x(int(r['time_ms'])/1000), y(10*math.log10(max(int(r[key]), 1)))) for r in rows], color, 1.5)
parts.append('<text x="75" y="530">Blue: target power / Gray: background / Red: start threshold / Orange: hold threshold</text>')

y = panel(585, 110, -0.1, 1.2, 'Confirmed tone ON/OFF; red line: classified event', [0, 1])
points = []
last = 0
for r in rows:
    xx = x(int(r['time_ms']) / 1000)
    value = int(r['tone_on'])
    points.extend([(xx, y(last)), (xx, y(value))])
    last = value
    if r['event']:
        parts.append(f'<path stroke="#dc2626" stroke-width="2" d="M{xx},575V695"/>')
        parts.append(f'<text x="{xx+6}" y="580">{r["event"]}: {int(r["time_ms"])/1000:.3f} s</text>')
line(points, '#16a34a', 2)
parts.append('<text x="490" y="750">Time from recording start (s)</text>')
parts.append('</svg>')
(ROOT / f'analysis/{name}-goertzel.svg').write_text('\n'.join(parts))
print(f'Wrote analysis/{name}-goertzel.svg')
