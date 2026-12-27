"""16비트 원본의 빛을 정리하고 상·하위 바이트를 무손실 WebP로 묶는다."""
from io import BytesIO
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GRID = json.loads((ROOT / 'design/grid.json').read_text(encoding='utf-8'))
SPAN = 1.16
SIZE = (1120, 700)
# 꽃잎의 다섯 곳에서 노출을 고르게 맞춘다. (중심 x, y, 보정량, 가로·세로 기울기)
EXPOSURE = (
    (185, 138,  .73, -1.01,  .06),
    (1095, 138, .36,   .76, 1.21),
    (185, 662,  .64,   .62,  .72),
    (1095, 662, -1.28, 1.06, 1.06),
    (640, 400, 1.14,  -.88, -.32),
)


def blur(image, sigma):
    # 긴 파장에서는 작은 그림으로 평균을 구한다.
    h, w = image.shape
    if sigma <= 10:
        return cv2.GaussianBlur(image, (0, 0), sigma)
    factor = max(2, round(sigma / 8))
    small = cv2.resize(image, (w // factor, h // factor), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma / factor), (w, h), interpolation=cv2.INTER_CUBIC)


def grade(path):
    raw = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.dtype != np.uint16 or raw.ndim != 2:
        raise ValueError(f'회색 16비트 PNG가 필요함. {path}')
    h, w = raw.shape
    scale = w / (GRID['width'] * SPAN)
    y, x = np.ogrid[:h, :w]
    x = (x + .5 - w/2) / scale + GRID['width']/2
    y = (y + .5 - h/2) / scale + GRID['height']/2
    # 기호와 두 줄 이름 쪽은 고요하게, 맞닿은 유리 모서리만 선명하게.
    dist = np.full((h, w), 250**2, np.float32)
    for k in GRID['keys']:
        dx = np.maximum(np.abs(x - k['x'] - k['w'] / 2) - 52, 0)
        dy = np.maximum(np.abs(y - k['y'] - k['h'] / 2 - 6) - 65, 0)
        dist = np.minimum(dist, (dx*dx + dy*dy).astype('f'))
    clear = blur(1 / (1 + np.exp((54 - np.sqrt(dist)) / 10)), scale * 16)
    light = np.log(raw.astype('f') / 65535 + .03)
    light -= .79 * blur(light, 160 * scale)
    sharp = blur(light, 2.9 * scale)
    soft = blur(light, 30 * scale)
    light = soft + clear * (sharp - soft)
    light = (light - light.mean()) / light.std()
    for cx, cy, offset, sx, sy in EXPOSURE:
        u, v = (x - cx) / 236, (y - cy) / 214
        light += np.exp(-.5 * (u*u + v*v)) * (offset + sx*u + sy*v)
    return .5 + .5 * np.tanh(light * .84)


def bitmap():
    source = grade(ROOT / 'glass/light.png')
    return cv2.resize(source, SIZE, interpolation=cv2.INTER_LANCZOS4).clip(0, 1)


def encode(light):
    value = np.rint(light * 65535).astype('uint16')
    pixels = np.zeros((*value.shape, 3), np.uint8)
    pixels[..., 0] = value >> 8
    pixels[..., 1] = value & 255
    buf = BytesIO()
    Image.fromarray(pixels).save(buf, 'WebP', lossless=True, method=6, quality=100)
    data = buf.getvalue()
    if len(data) > 1_200_000 or not np.array_equal(pixels, np.asarray(Image.open(BytesIO(data)))):
        raise ValueError(f'너무 크거나 원본과 다름. {len(data):,} B')
    return data


if __name__ == '__main__':
    dest = ROOT / 'src/glass/light.webp'
    data = encode(bitmap())
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    print(dest, SIZE, len(data))
