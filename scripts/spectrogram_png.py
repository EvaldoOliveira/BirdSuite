################################################################################
# scripts/spectrogram_png.py - SPECTROGRAM IMAGE OF A RECORDING DRAWN WITH THE COLOURS OF THE LIVE
#
# PURPOSE:
#   Spectrogram image of a recording drawn with the colours of the live Spectrogram page.
#
# DEPENDENCIES:
#   - scripts/utils/helpers.py
#
# USAGE:
#   python3 scripts/spectrogram_png.py <arguments> (see main)
#   Referenced by homepage/static/review-player.js, scripts/spectrogram.php, scripts/spectrogram.sh,
#   scripts/spectrogram_thumb.php, scripts/utils/reporting.py
################################################################################

"""Spectrogram image of a recording drawn with the colours of the live Spectrogram page.

The Overview's "Currently Analyzing" picture used sox, whose colour maps only approximate the
live canvas (and know no contrast). This draws the same palettes (SPECTROGRAM_PALETTE), the same
floor/range (SPECTROGRAM_FLOOR_DB / SPECTROGRAM_RANGE_DB) and the same contrast gamma
(SPECTROGRAM_CONTRAST) as scripts/spectrogram.php, 0-12 kHz, with the sox-like frame: title,
kHz and seconds axes and a dBFS colour bar.

Usage: spectrogram_png.py <recording> <output.png> [title] [--raw]
"""
import colorsys
import os
import sys

import numpy as np
import soundfile
from PIL import Image, ImageDraw, ImageFont

# Pillow reads only the formats the station makes (spectrograms: PNG, JPEG) and never a picture larger than a
# spectrogram can be: the decoders of every other format, where Pillow's known vulnerabilities sit, are never reached
# (2026-11-02 release run 4)
Image.MAX_IMAGE_PIXELS = 40_000_000
IMAGE_FORMATS = ('PNG', 'JPEG')

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from utils.helpers import get_font, get_settings  # noqa: E402

# same stops as PALETTE_STOPS in scripts/spectrogram.php; 'birdnet' is the HSL ramp
PALETTE_STOPS = {
    'viridis': [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]],
    'inferno': [[0, 0, 4], [87, 16, 110], [188, 55, 84], [249, 142, 9], [252, 255, 164]],
    'ocean': [[0, 0, 0], [0, 30, 90], [0, 110, 180], [0, 200, 230], [220, 255, 255]],
    'grayscale': [[0, 0, 0], [255, 255, 255]],
    'soxheat': [[0, 0, 0], [30, 0, 90], [120, 0, 140], [200, 40, 60], [240, 140, 0], [255, 240, 120], [255, 255, 255]],
    'turbo': [[48, 18, 59], [69, 89, 203], [62, 155, 254], [25, 213, 205], [70, 248, 132], [164, 252, 60], [225, 221, 55], [254, 164, 49], [240, 91, 18],
        [195, 37, 3], [122, 4, 3]],
    'roseus': [[1, 1, 1], [0, 26, 45], [27, 38, 106], [84, 32, 152], [144, 22, 159], [195, 40, 132], [230, 75, 96], [249, 120, 71], [249, 172, 90], [236,
        220, 169], [254, 251, 249]],
}
MAX_HZ = 12000
WIDTH, HEIGHT = 800, 513          # spectrogram area, as sox draws it
LEFT, RIGHT, TOP, BOTTOM = 58, 110, 34, 56


def _float(conf, key, default, lo, hi):
    try:
        return max(lo, min(hi, float(conf.get(key) or default)))
    except ValueError:
        return default


def palette_lut(name, gamma):
    """256 RGB colours for magnitude 0..1, bent by the contrast gamma like paletteColor()."""
    rat = np.linspace(0, 1, 256) ** gamma
    if name not in PALETTE_STOPS:
        out = []
        for r in rat:
            hue = ((r * 120 + 280) % 360) / 360
            rgb = colorsys.hls_to_rgb(hue, (10 + 70 * r) / 100, 1.0)
            out.append([round(c * 255) for c in rgb])
        return np.array(out, dtype=np.uint8)
    stops = np.array(PALETTE_STOPS[name], dtype=float)
    pos = rat * (len(stops) - 1)
    i = np.minimum(np.floor(pos).astype(int), len(stops) - 2)
    f = (pos - i)[:, None]
    return np.round(stops[i] * (1 - f) + stops[i + 1] * f).astype(np.uint8)


MAX_SECONDS = 300   # a picture never reads more than 5 minutes of audio (a long imported file stays cheap)


def magnitudes_db(path):
    """dB rows (top row first), the seconds drawn and the top frequency of the picture (12 kHz, or the file's Nyquist
    below it: a 22.05 / 16 / 8 kHz file has no sound above it and asked for rows the FFT does not have, Gitea #80)."""
    sr = soundfile.info(path).samplerate
    data, sr = soundfile.read(path, dtype='float32', always_2d=True, frames=int(sr * MAX_SECONDS))
    # a damaged file (NaN / inf samples) draws as silence instead of failing
    audio = np.nan_to_num(data[:, 0], nan=0.0, posinf=0.0, neginf=0.0)
    top_hz = min(MAX_HZ, sr / 2)
    n_fft = 1 << int(np.ceil(np.log2(2 * (HEIGHT - 1) * sr / (2 * top_hz))))
    rows = min(round(top_hz / (sr / n_fft)) + 1, n_fft // 2 + 1)
    window = np.hanning(n_fft).astype('float32')
    hop = max(1, (len(audio) - n_fft) // (WIDTH - 1)) if len(audio) > n_fft else 1
    starts = np.arange(WIDTH) * hop
    audio = np.pad(audio, (0, max(0, starts[-1] + n_fft - len(audio))))
    frames = np.stack([audio[s:s + n_fft] for s in starts]) * window
    spec = np.abs(np.fft.rfft(frames, axis=1))[:, :rows].T
    # full-scale sine = 0 dBFS
    db = 20 * np.log10(np.maximum(spec / (window.sum() / 2), 1e-12))
    # one image row per output pixel (0 Hz at the bottom)
    idx = np.linspace(0, rows - 1, HEIGHT).round().astype(int)
    return db[idx][::-1], len(audio) / sr, top_hz


def _save_png(img, out):
    # a 256-colour PNG (release run 4, PERF-61): the picture is drawn with the 256 colours of its palette plus a few greys,
    # so nothing visible is lost, and the live spectrogram the Latest page reloads goes from about 1.1 MB to about 0.27 MB
    img.quantize(256, method=Image.Quantize.FASTOCTREE).save(out, 'PNG')


def _font_file():
    """DejaVu Sans; the station's own Noto font when the species language is written in letters DejaVu does not have
    (Arabic, Japanese, Chinese, Korean, Thai: the title came out as empty boxes, 2026-11-16 review 3; the sox picture
    already used it, utils/helpers.py get_font)."""
    try:
        own = get_font()['path']
    except Exception:  # noqa: BLE001  no readable settings: the default font
        own = ''
    return own if os.path.basename(own).startswith('NotoSans') and os.path.isfile(own) else 'DejaVuSans.ttf'


def render(path, out, title='', raw=False, comment='', opts=None):
    # opts (review player, owner 2026-10-09): palette / floor / range / contrast instead of the station settings
    conf = dict(get_settings())
    for key, name in (('SPECTROGRAM_PALETTE', 'palette'), ('SPECTROGRAM_FLOOR_DB', 'floor'),
                      ('SPECTROGRAM_RANGE_DB', 'range'), ('SPECTROGRAM_CONTRAST', 'contrast')):
        if opts and opts.get(name) not in (None, ''):
            conf[key] = str(opts[name])
    floor = _float(conf, 'SPECTROGRAM_FLOOR_DB', -95, -120, -40)
    rng = _float(conf, 'SPECTROGRAM_RANGE_DB', 50, 30, 120)
    gamma = _float(conf, 'SPECTROGRAM_CONTRAST', 1.7, 0.5, 2)  # the range of US-24 / settings.php
    lut = palette_lut((conf.get('SPECTROGRAM_PALETTE') or 'turbo').strip(), gamma)
    top_margin = TOP if title else 10   # no title: no empty band above the picture

    db, seconds, top_hz = magnitudes_db(path)
    top = min(0, floor + rng)
    level = np.clip((db - floor) / (top - floor), 0, 1)
    picture = Image.fromarray(lut[(level * 255).astype(np.uint8)])
    if raw:
        _save_png(picture, out)
        return

    TOP_ = top_margin
    img = Image.new('RGB', (LEFT + WIDTH + RIGHT, TOP_ + HEIGHT + BOTTOM), (0, 0, 0))
    img.paste(picture, (LEFT, TOP_))
    draw = ImageDraw.Draw(img)
    try:
        name = _font_file()
        font = ImageFont.truetype(name, 11)
        title_font = ImageFont.truetype(name, 13)
    except OSError:
        font = title_font = ImageFont.load_default()
    grey = (200, 200, 200)
    draw.rectangle([LEFT - 1, TOP_ - 1, LEFT + WIDTH, TOP_ + HEIGHT], outline=grey)
    if title:
        draw.text((LEFT + WIDTH / 2, 8), title, fill=(255, 255, 255), font=title_font, anchor='mt')
    for khz in range(0, int(top_hz) // 1000 + 1):
        y = TOP_ + HEIGHT - 1 - khz * 1000 * (HEIGHT - 1) / top_hz
        draw.line([LEFT - 5, y, LEFT - 1, y], fill=grey)
        draw.text((LEFT - 8, y), 'DC' if khz == 0 else str(khz), fill=grey, font=font, anchor='rm')
    draw.text((14, TOP_ + HEIGHT / 2), 'kHz', fill=grey, font=font, anchor='mm')
    for s in range(0, int(seconds) + 1):
        x = LEFT + s * (WIDTH - 1) / max(seconds, 1e-6)
        draw.line([x, TOP_ + HEIGHT, x, TOP_ + HEIGHT + 4], fill=grey)
        draw.text((x, TOP_ + HEIGHT + 7), str(s), fill=grey, font=font, anchor='mt')
    draw.text((LEFT + WIDTH / 2, TOP_ + HEIGHT + 24), 'Time (s)', fill=grey, font=font, anchor='mt')
    # dBFS colour bar
    bx, bw = LEFT + WIDTH + 28, 14
    bar = Image.fromarray(np.repeat(lut[::-1][:, None, :], bw, axis=1)).resize((bw, HEIGHT))
    img.paste(bar, (bx, TOP_))
    draw.rectangle([bx - 1, TOP_ - 1, bx + bw, TOP_ + HEIGHT], outline=grey)
    for i in range(6):
        value = top - i * (top - floor) / 5
        y = TOP_ + i * (HEIGHT - 1) / 5
        draw.text((bx + bw + 6, y), f'{value:.0f}', fill=grey, font=font, anchor='lm')
    draw.text((bx + bw / 2, TOP_ + HEIGHT + 7), 'dBFS', fill=grey, font=font, anchor='mt')
    if comment:
        draw.text((2, img.size[1] - 2), comment, fill=grey, font=font, anchor='lb')
    out = os.path.realpath(out)  # Extracted/spectrogram.png is a link into StreamData: keep the link
    tmp = out + '.tmp.png'
    _save_png(img, tmp)
    os.replace(tmp, out)


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--raw']
    if len(args) < 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    render(args[0], args[1], args[2] if len(args) > 2 else '', '--raw' in sys.argv)
