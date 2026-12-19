#!/usr/bin/env python3
"""Render 5 nota/struk UMKM fiktif Bahasa Indonesia + ground truth JSON.

Semua data fiktif. Kasus: 01 bersih, 02 miring+blur+redup, 03 tulisan tangan
(simulasi font serif italic tinta biru di kertas bergaris), 04 nota panjang
12 item, 05 diskon + PPN.
"""
import json
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
MONO_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
SERIF_I = "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"
SERIF_IB = "/usr/share/fonts/truetype/liberation/LiberationSerif-BoldItalic.ttf"


def rp(n):
    return f"{n:,}".replace(",", ".")


def render_printed(spec, width=640):
    """Struk cetak monospace. spec: dict toko, alamat, tanggal, items,
    diskon, pajak, tunai."""
    F = lambda s, b=False: ImageFont.truetype(MONO_B if b else MONO, s)
    items = spec["items"]
    height = 460 + len(items) * 68 + (120 if spec.get("diskon") or spec.get("pajak") else 0)
    img = Image.new("RGB", (width, height), (252, 250, 244))
    d = ImageDraw.Draw(img)
    ink = (30, 30, 30)

    def center(text, y, font):
        d.text(((width - d.textlength(text, font=font)) / 2, y), text,
               font=font, fill=ink)

    def right(text, y, font):
        d.text((width - 40 - d.textlength(text, font=font), y), text,
               font=font, fill=ink)

    def line(y):
        d.text((40, y), "-" * 44, font=F(20), fill=ink)

    y = 36
    center(spec["toko"], y, F(29, True)); y += 42
    center(spec["alamat"], y, F(19)); y += 32
    line(y); y += 34
    d.text((40, y), spec["tanggal"], font=F(20), fill=ink); y += 36
    line(y); y += 40
    jumlah = 0
    for name, qty, price in items:
        sub = qty * price
        jumlah += sub
        d.text((40, y), name, font=F(22), fill=ink); y += 30
        d.text((40, y), f"  {qty} x {rp(price)}", font=F(20), fill=ink)
        right(rp(sub), y, F(20)); y += 38
    line(y); y += 40
    diskon = spec.get("diskon", 0)
    pajak = spec.get("pajak", 0)
    if diskon or pajak:
        d.text((40, y), "Subtotal", font=F(20), fill=ink)
        right(rp(jumlah), y, F(20)); y += 32
        if diskon:
            d.text((40, y), "Diskon", font=F(20), fill=ink)
            right("-" + rp(diskon), y, F(20)); y += 32
        if pajak:
            d.text((40, y), "PPN 11%", font=F(20), fill=ink)
            right(rp(pajak), y, F(20)); y += 36
    total = jumlah - diskon + pajak
    d.text((40, y), "TOTAL", font=F(26, True), fill=ink)
    right(rp(total), y, F(26, True)); y += 44
    tunai = spec["tunai"]
    d.text((40, y), "Tunai", font=F(20), fill=ink)
    right(rp(tunai), y, F(20)); y += 32
    d.text((40, y), "Kembali", font=F(20), fill=ink)
    right(rp(tunai - total), y, F(20)); y += 48
    line(y); y += 36
    center("Terima kasih sudah belanja!", y, F(20))
    return img.crop((0, 0, width, y + 60)), total


def render_handwritten(spec, width=760):
    """Nota tulisan tangan warung: kertas bergaris, tinta biru, serif italic."""
    F = lambda s, b=False: ImageFont.truetype(SERIF_IB if b else SERIF_I, s)
    items = spec["items"]
    height = 260 + len(items) * 52 + 220
    img = Image.new("RGB", (width, height), (250, 248, 238))
    d = ImageDraw.Draw(img)
    ink = (25, 45, 140)
    for gy in range(70, height, 52):
        d.line([(0, gy), (width, gy)], fill=(190, 205, 230), width=1)
    d.line([(64, 0), (64, height)], fill=(235, 180, 180), width=2)

    def right(text, y, font):
        d.text((width - 48 - d.textlength(text, font=font), y), text,
               font=font, fill=ink)

    y = 26
    d.text((84, y), spec["toko"], font=F(38, True), fill=ink); y += 52
    d.text((84, y), spec["tanggal"], font=F(28), fill=ink); y += 64
    jumlah = 0
    for name, qty, price in items:
        sub = qty * price
        jumlah += sub
        d.text((84, y), f"{name}", font=F(30), fill=ink)
        d.text((430, y), f"{qty} x {rp(price)}", font=F(28), fill=ink)
        right(rp(sub), y, F(30))
        y += 52
    d.line([(84, y + 6), (width - 48, y + 6)], fill=ink, width=2)
    y += 24
    total = jumlah
    d.text((84, y), "Total", font=F(34, True), fill=ink)
    right(rp(total), y, F(34, True)); y += 56
    tunai = spec["tunai"]
    d.text((84, y), "Bayar", font=F(30), fill=ink)
    right(rp(tunai), y, F(30)); y += 48
    d.text((84, y), "Kembali", font=F(30), fill=ink)
    right(rp(tunai - total), y, F(30))
    return img, total


CASES = [
    {
        "id": "nota-01-bersih",
        "kind": "printed",
        "desc": "Struk cetak bersih, 5 item (kasus normal)",
        "toko": "TOKO BERKAH SEJAHTERA",
        "alamat": "Jl. Kenanga No. 8, Semarang",
        "tanggal": "19/12/2026 09:42",
        "items": [("Susu UHT 1L", 2, 18900), ("Roti Tawar Gandum", 1, 16500),
                  ("Mie Instan Goreng", 10, 3500), ("Sabun Cuci Piring", 1, 12900),
                  ("Kecap Manis 520ml", 2, 22400)],
        "tunai": 150000,
    },
    {
        "id": "nota-02-miring-blur",
        "kind": "degraded",
        "desc": "Foto miring -5 derajat, blur, redup, diperkecil (kasus sulit)",
        "toko": "MINIMARKET CAHAYA",
        "alamat": "Jl. Sudirman Kav. 21, Bandung",
        "tanggal": "18/12/2026 20:17",
        "items": [("Air Mineral 600ml", 4, 4000), ("Biskuit Cokelat", 2, 9800),
                  ("Sampo Sachet", 6, 1500), ("Baterai AA Isi 4", 1, 32000)],
        "tunai": 100000,
    },
    {
        "id": "nota-03-tulisan-tangan",
        "kind": "handwritten",
        "desc": "Nota warung tulisan tangan (simulasi), 4 item (kasus sulit)",
        "toko": "Warung Bu Sari",
        "tanggal": "19 Desember 2026",
        "items": [("Beras 2 kg", 1, 34000), ("Telur 1/2 kg", 1, 15000),
                  ("Cabai rawit", 2, 8000), ("Bawang merah", 1, 12000)],
        "tunai": 100000,
    },
    {
        "id": "nota-04-panjang",
        "kind": "printed",
        "desc": "Struk panjang 12 item belanja bulanan",
        "toko": "GROSIR MAKMUR ABADI",
        "alamat": "Jl. Raya Bogor KM 12, Depok",
        "tanggal": "17/12/2026 15:03",
        "items": [("Beras Premium 10kg", 1, 132000), ("Minyak Goreng 2L", 3, 41500),
                  ("Gula Pasir 1kg", 4, 17250), ("Tepung Terigu 1kg", 2, 11800),
                  ("Kopi Bubuk 200g", 2, 23750), ("Teh Celup Isi 50", 1, 26900),
                  ("Susu Kental Manis", 6, 12400), ("Mie Instan Kuah", 20, 3200),
                  ("Deterjen Bubuk 800g", 2, 18900), ("Pasta Gigi 190g", 2, 15700),
                  ("Tisu Wajah 250 sheet", 3, 11300), ("Gas LPG 3kg", 1, 21000)],
        "tunai": 700000,
    },
    {
        "id": "nota-05-diskon-ppn",
        "kind": "printed",
        "desc": "Struk dengan diskon dan PPN 11%",
        "toko": "TOKO ELEKTRONIK SINAR",
        "alamat": "Jl. Gajah Mada No. 77, Surabaya",
        "tanggal": "19/12/2026 13:25",
        "items": [("Kabel HDMI 1.5m", 2, 45000), ("Mouse Wireless", 1, 129000),
                  ("Baterai AAA Isi 4", 1, 38000)],
        "diskon": 25700,
        "pajak": 25443,  # 11% dari (257000-25700)
        "tunai": 300000,
    },
]


def ground_truth(spec, total):
    return {
        "id": spec["id"], "desc": spec["desc"],
        "toko": spec["toko"], "tanggal": spec["tanggal"].split()[0],
        "items": [{"nama": n, "qty": q, "harga_satuan": p, "subtotal": q * p}
                  for n, q, p in spec["items"]],
        "diskon": spec.get("diskon", 0), "pajak": spec.get("pajak", 0),
        "total": total, "tunai": spec["tunai"],
        "kembali": spec["tunai"] - total,
    }


def main():
    truths = []
    for spec in CASES:
        if spec["kind"] == "handwritten":
            img, total = render_handwritten(spec)
        else:
            img, total = render_printed(spec)
        if spec["kind"] == "degraded":
            img = img.rotate(5, expand=True, fillcolor=(235, 232, 225))
            img = img.resize((int(img.width * 0.8), int(img.height * 0.8)))
            img = img.filter(ImageFilter.GaussianBlur(1.8))
            img = ImageEnhance.Brightness(img).enhance(0.82)
            img = ImageEnhance.Contrast(img).enhance(0.9)
        path = os.path.join(HERE, spec["id"] + ".png")
        img.save(path)
        truths.append(ground_truth(spec, total))
        print("saved", path, img.size, "total", total)
    with open(os.path.join(HERE, "ground_truth.json"), "w") as f:
        json.dump(truths, f, ensure_ascii=False, indent=2)
    print("ground truth:", len(truths), "kasus")


if __name__ == "__main__":
    main()
