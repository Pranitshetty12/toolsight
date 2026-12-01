"""Join recorded frames into an animated WebP at 30 frames a second. Repeated frames become longer ones."""

import sys
from pathlib import Path

from PIL import Image

frames = sorted(Path(sys.argv[1]).glob("*.png"))
images, times = [], []
last = None
for f in frames:
    im = Image.open(f).convert("RGB").resize((960, 704), Image.Resampling.LANCZOS)
    raw = im.tobytes()
    if raw == last:
        times[-1] += 1
        continue
    images.append(im)
    times.append(1)
    last = raw
ms = [round((sum(times[: i + 1])) * 1000 / 30) - round(sum(times[:i]) * 1000 / 30) for i in range(len(times))]
images[0].save(sys.argv[2], save_all=True, append_images=images[1:], duration=ms, loop=0, quality=72, method=4)
print(len(frames), "frames", len(images), "distinct", sum(ms) / 1000, "s", Path(sys.argv[2]).stat().st_size // 1024, "KB")
