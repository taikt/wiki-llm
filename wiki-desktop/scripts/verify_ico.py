from pathlib import Path
from PIL import Image
img = Image.open(Path(__file__).resolve().parents[1] / 'build' / 'icon.ico')
sizes = img.info.get('sizes', [img.size])
print('sizes:', sorted(sizes, reverse=True))
print('max size:', max(sizes))
