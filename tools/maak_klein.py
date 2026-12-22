"""Maakt van elk artikelbeeld een kleine versie (naam-800.webp) voor telefoons en overzichten.
build.py zet hem vanzelf in de pagina. Gebruik: python3 tools/maak_klein.py  (nodig: Pillow)"""
from pathlib import Path
from PIL import Image

MAP = Path(__file__).resolve().parent.parent / "images" / "artikelen"
for bron in sorted(MAP.glob("*.webp")):
    if bron.stem.endswith("-800"):
        continue
    beeld = Image.open(bron)
    klein = beeld.resize((800, round(beeld.height * 800 / beeld.width)), Image.LANCZOS)
    klein.save(bron.with_name(bron.stem + "-800.webp"), quality=80, method=6)
