# -*- coding: utf-8 -*-
"""给导出账单的截图加点击红框，并对隐私区域打马赛克。"""

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("BILLHOUND_SHOT_DIR", ROOT / "screenshots"))
OUT = Path(os.environ.get("BILLHOUND_IMAGE_OUT", ROOT / "docs" / "images"))

FILES = {
    "wechat-01.jpg": "fb344089a31c090f9fca1a0b57b54826.jpg",
    "wechat-02.jpg": "dc08309668c3f7cb1c4fe8580308373a.jpg",
    "wechat-03.jpg": "35a45156f9cc7603f232b32bda3aa897.jpg",
    "wechat-04.jpg": "ee843257b374b43b5cfdda7d1e6b1ba3.jpg",
    "wechat-05.jpg": "60ab7eee11a2e1bbdd3ec30c3f9288f9.jpg",
    "alipay-01.jpg": "15f63f7405165824543407312f97b109.jpg",
    "alipay-02.jpg": "36a5a0f3785500188175c7105d9ce049.jpg",
    "alipay-03.jpg": "b844801e9f4ac6cddd00506b69788593.jpg",
    "alipay-04.jpg": "509576a782c2b9ff0858b880b53fe2db.jpg",
    "alipay-05.jpg": "06ad2d4b1f437959a0b4a87f726e870e.jpg",
}

# 坐标均为相对宽高的比例：(x0, y0, x1, y1)
JOBS = {
    "wechat-01.jpg": {
        "boxes": [(0.630, 0.155, 0.905, 0.297)],
        "mosaic": [(0.640, 0.236, 0.800, 0.268)],
    },
    "wechat-02.jpg": {
        "boxes": [(0.860, 0.074, 0.985, 0.112, "right")],
        "mosaic": [
            (0.760, 0.136, 0.945, 0.173),
            (0.278, 0.266, 0.478, 0.300),
            (0.775, 0.266, 0.945, 0.300),
        ],
    },
    "wechat-03.jpg": {
        "boxes": [(0.280, 0.762, 0.720, 0.808)],
        "mosaic": [(0.020, 0.145, 0.980, 0.715)],
    },
    "wechat-04.jpg": {
        "boxes": [(0.040, 0.470, 0.940, 0.580)],
        "mosaic": [],
    },
    "wechat-05.jpg": {
        "boxes": [
            (0.040, 0.325, 0.940, 0.380),
            (0.290, 0.462, 0.560, 0.516),
            (0.240, 0.795, 0.760, 0.870),
        ],
        "mosaic": [],
    },
    "alipay-01.jpg": {
        "boxes": [(0.040, 0.468, 0.950, 0.533)],
        "mosaic": [
            (0.020, 0.133, 0.195, 0.218),
            (0.210, 0.143, 0.335, 0.181),
            (0.600, 0.553, 0.960, 0.588),
            (0.018, 0.918, 0.135, 0.990),
        ],
    },
    "alipay-02.jpg": {
        "boxes": [(0.870, 0.081, 0.995, 0.131)],
        "mosaic": [
            (0.300, 0.193, 0.960, 0.231),
            (0.790, 0.268, 0.965, 0.800),
            (0.040, 0.772, 0.960, 0.902),
        ],
    },
    "alipay-03.jpg": {
        "boxes": [(0.045, 0.733, 0.285, 0.816)],
        "mosaic": [
            (0.040, 0.430, 0.175, 0.510),
            (0.180, 0.452, 0.310, 0.485),
            (0.180, 0.482, 0.430, 0.515),
        ],
    },
    "alipay-04.jpg": {
        "boxes": [
            (0.025, 0.310, 0.505, 0.625),
            (0.050, 0.815, 0.950, 0.872),
        ],
        "mosaic": [],
    },
    "alipay-05.jpg": {
        "boxes": [
            (0.045, 0.346, 0.335, 0.407),
            (0.665, 0.490, 0.958, 0.555),
            (0.035, 0.790, 0.965, 0.860),
            (0.035, 0.870, 0.965, 0.947),
        ],
        "mosaic": [],
    },
}


def font(size):
    for path in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/msyhbd.ttc"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def px(value, total):
    return int(round(value * total))


def to_box(region, width, height):
    return (px(region[0], width), px(region[1], height),
            px(region[2], width), px(region[3], height))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, spec in JOBS.items():
        im = Image.open(SRC / FILES[name]).convert("RGB")
        width, height = im.size

        for region in spec["mosaic"]:
            box = to_box(region, width, height)
            crop = im.crop(box)
            w, h = crop.size
            block = 18
            small = crop.resize((max(1, w // block), max(1, h // block)), Image.BILINEAR)
            im.paste(small.resize((w, h), Image.NEAREST), box)

        draw = ImageDraw.Draw(im)
        badge_font = font(38)
        for index, region in enumerate(spec["boxes"], start=1):
            box = to_box(region[:4], width, height)
            draw.rounded_rectangle(box, radius=20, outline=(255, 40, 40), width=10)
            if len(region) > 4 and region[4] == "right":
                cx, cy = box[2], box[1]
            else:
                cx, cy = box[0], box[1]
            r = 30
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 40, 40))
            text = str(index)
            bbox = draw.textbbox((0, 0), text, font=badge_font)
            draw.text((cx - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2 - 4),
                      text, font=badge_font, fill=(255, 255, 255))

        target_w = 780
        im = im.resize((target_w, int(height * target_w / width)), Image.LANCZOS)
        im.save(OUT / name, quality=88, optimize=True)
        print("saved", name)


if __name__ == "__main__":
    main()
