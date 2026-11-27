"""Offline window/threshold experiment; standard library only, not MCU firmware."""
import csv
import math
from pathlib import Path
import struct
import wave

ROOT = Path(__file__).resolve().parent.parent
RATE = 8000
PATTERNS = {
    'cooking': ((.35, .65), (.35, .65), (.85, 1.15)),
    'reminder': ((.07, .14), (.015, .08), (.12, .18)),
}


def powers(samples, size, hop):
    # Same DC removal, Q15 window, recurrence and power scaling as sense.
    window = [int((.5 - .5 * math.cos(2 * math.pi * n / (size - 1))) * 32767 + .5)
              for n in range(size)]
    for end in range(size, len(samples) + 1, hop):
        block = samples[end-size:end]
        mean = int(sum(block) / size)  # Rust division truncates towards zero.
        s1 = s2 = 0
        for sample, weight in zip(block, window):
            x = ((sample - mean) * weight) >> 15
            s0 = x + ((515 * s1) >> 15) - s2
            s2, s1 = s1, s0
        yield end, max(0, s1*s1 + s2*s2 - ((515*s1*s2) >> 15))


def detect(frames, hop, confirmations, relative, hold_divisor=30):
    noise = 1
    warmup = []
    peak = 0
    on = False
    pending = 0
    onset = 0
    pulses = []
    rows = []
    counts = {key: [] for key in PATTERNS}
    events = []
    for end, power in frames:
        ready = end > RATE // 2
        if not ready:
            warmup.append(power)
            noise = max(1, sum(warmup) // len(warmup))
        background = noise
        start = max(background * 10, peak // 10 if relative else 0)
        hold = max(background * 4, peak // hold_divisor if relative else 0)
        event = ''
        if ready:
            for key, (_, gap, _) in PATTERNS.items():
                if not on and counts[key] and end - counts[key][-1][1] > gap[1] * RATE:
                    counts[key] = []
            high = power >= (hold if on else start)
            if high != on:
                pending += 1
                if pending == confirmations:
                    edge = end - (confirmations - 1) * hop
                    pending = 0
                    on = high
                    if high:
                        onset = edge
                    else:
                        pulses.append((onset / RATE, edge / RATE, end / RATE))
                        for key, (length, gap, period) in PATTERNS.items():
                            seq = counts[key]
                            duration = (edge - onset) / RATE
                            if not length[0] <= duration <= length[1]:
                                counts[key] = []
                                continue
                            if seq and not (gap[0] <= (onset-seq[-1][1])/RATE <= gap[1]
                                            and period[0] <= (onset-seq[-1][0])/RATE <= period[1]):
                                seq = []
                            seq.append((onset, edge))
                            if len(seq) == 3:
                                event = key
                                events.append((key, end / RATE))
                                seq = []
                            counts[key] = seq
            else:
                pending = 0
            if not on and pending == 0 and not any(counts.values()) and not event:
                divisor = round(1.28 * RATE / hop)
                noise += (1 if power > noise else -1) * (abs(power-noise) // divisor)
                noise = max(noise, 1)
            # Running recent peak: hold during a tone, slow decay otherwise.
            peak = max(power, peak if on else peak - max(1, peak // 256))
        rows.append((end / RATE, power, background, start, hold, int(on), event))
    return rows, pulses, events


def write_csv(path, header, rows):
    with path.open('w', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(header)
        writer.writerows(rows)


def plot(name, rows):
    # Zoom the reminder sequence so that the inter-pulse valleys are visible.
    low, high = (0.8, 3.8) if name == 'beep0' else (2.15, 2.85)
    x = lambda t: 70 + 960 * (t-low) / (high-low)
    y = lambda p: 280 - 3 * 10 * math.log10(max(p, 1))
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="450" viewBox="0 0 1100 450">',
             '<rect width="1100" height="450" fill="white"/>',
             '<g font-family="sans-serif" font-size="14">',
             f'<text x="70" y="25">{name}: 8 kHz / 128-sample Hann / 32-sample hop / relative peak thresholds</text>']
    visible = [r for r in rows if low <= r[0] <= high]
    for db in range(0, 81, 20):
        yy = 280 - 3*db
        parts.append(f'<path d="M70,{yy}H1030" stroke="#ddd"/><text x="10" y="{yy}">{db} dB</text>')
    for i in range(8):
        t = low + (high-low)*i/7
        parts.append(f'<text x="{x(t):.1f}" y="420">{t:.2f}s</text>')
    for col, color in [(1, '#2563eb'), (3, '#dc2626'), (4, '#f59e0b')]:
        points = ' '.join(f'{x(r[0]):.2f},{y(r[col]):.2f}' for r in visible)
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}"/>')
    points = []
    last = 0
    for r in visible:
        points.extend([f'{x(r[0]):.2f},{385-last*55}', f'{x(r[0]):.2f},{385-r[5]*55}'])
        last = r[5]
        if r[6]:
            parts.append(f'<text x="{x(r[0])-100:.2f}" y="315">{r[6]}: {r[0]:.3f}s</text>')
    parts.append(f'<polyline points="{" ".join(points)}" fill="none" stroke="#16a34a"/>')
    parts.append('<text x="70" y="445">Blue: power / Red: start / Orange: hold / Green: confirmed ON (not dB SPL)</text></g></svg>')
    (ROOT / f'analysis/{name}-16ms-comparison.svg').write_text('\n'.join(parts))


def main():
    summary = []
    for name in ('beep0', 'beep1'):
        with wave.open(str(ROOT / f'analysis/{name}-8k.wav')) as wav:
            assert wav.getframerate() == RATE and wav.getnchannels() == 1 and wav.getsampwidth() == 2
            raw = wav.readframes(wav.getnframes())
        samples = [int(n / 64) for n in struct.unpack('<' + 'h' * (len(raw)//2), raw)]
        configs = [(256, 80, 3, False), (128, 32, 3, False)]
        configs += [(size, 32, 3, True) for size in (64, 128, 256)]
        for size, hop, confirm, relative in configs:
            frames = list(powers(samples, size, hop))
            if size == 128 and hop == 32 and relative:
                with (ROOT / f'analysis/{name}-goertzel.csv').open() as source:
                    rust = list(csv.DictReader(source))
                assert [(end, p) for end, p in frames] == [
                    (int(r['end_sample']), int(r['power'])) for r in rust]
            rows, pulses, events = detect(frames, hop, confirm, relative)
            if size == 128 and hop == 32 and relative:
                assert rows == [
                    (int(r['end_sample']) / RATE, int(r['power']), int(r['background']),
                     int(r['start_threshold']), int(r['hold_threshold']), int(r['tone_on']), r['event'])
                    for r in rust]
            mode = 'relative' if relative else 'background'
            summary.append((name, size, hop, confirm, mode, len(pulses),
                            '; '.join(f'{a:.3f}-{b:.3f}' for a, b, _ in pulses),
                            '; '.join(f'{kind}@{t:.3f}' for kind, t in events)))
            print(summary[-1])
            if size == 128 and relative:
                expected = 'cooking' if name == 'beep0' else 'reminder'
                assert len(pulses) == 3 and [kind for kind, _ in events] == [expected]
                write_csv(ROOT / f'analysis/{name}-16ms-comparison.csv',
                          ['time_s', 'power', 'background', 'start_threshold', 'hold_threshold', 'tone_on', 'event'], rows)
                plot(name, rows)
                for divisor in (20, 30, 50):
                    _, pp, ee = detect(frames, hop, confirm, True, divisor)
                    print(f'  hold peak/{divisor}: {len(pp)} pulses, {ee}')
    write_csv(ROOT / 'analysis/window-comparison.csv',
              ['recording', 'window_samples', 'hop_samples', 'confirm_frames', 'threshold_mode',
               'pulse_count', 'pulse_edges_s', 'events_s'], summary)


if __name__ == '__main__':
    main()
