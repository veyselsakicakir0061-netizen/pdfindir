"""Uygulama simgesini çizer: sekiz köşeli yıldız ve indirme oku."""
from pathlib import Path

from PIL import Image, ImageDraw

B = 1024
im = Image.new("RGBA", (B, B))
d = ImageDraw.Draw(im)
kare = Image.new("RGBA", (B, B))
ImageDraw.Draw(kare).rounded_rectangle((186, 186, 838, 838), 40, fill="#142A63")
im.alpha_composite(kare)
im.alpha_composite(kare.rotate(45, Image.BICUBIC))
ic = Image.new("RGBA", (B, B))
ImageDraw.Draw(ic).rounded_rectangle((236, 236, 788, 788), 26, outline="#F0BE62", width=26)
im.alpha_composite(ic)
im.alpha_composite(ic.rotate(45, Image.BICUBIC))
d.ellipse((290, 290, 734, 734), fill="#0A1636")
d.line((512, 352, 512, 640), fill="#F0BE62", width=62)
d.line((398, 540, 512, 654, 626, 540), fill="#F0BE62", width=62, joint="curve")
yer = Path(__file__).parent / "arayuz"
im.resize((256, 256), Image.LANCZOS).save(yer / "simge.png")
im.resize((256, 256), Image.LANCZOS).save(yer / "simge.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
