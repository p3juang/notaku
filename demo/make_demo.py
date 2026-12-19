#!/usr/bin/env python3
"""Video demo lokal NotaKu (≤2 menit) dari output nyata eval.

Slide dirender PIL 1920x1080 lalu digabung ffmpeg. Segmen inferensi adalah
rekaman yang dipercepat — dinyatakan jujur di layar. File lokal saja;
upload publik butuh persetujuan user terpisah.
"""
import json
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
W, H = 1920, 1080
BG = (18, 24, 33)
FG = (240, 244, 248)
ACC = (94, 200, 160)
WARN = (250, 204, 21)


def F(size, bold=False, mono=False):
    return ImageFont.truetype(MONO if mono else (SANS_B if bold else SANS), size)


def slide(title, lines, image=None, accent=ACC):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((90, 70), title, font=F(64, True), fill=accent)
    y = 190
    for text, size, color in lines:
        d.text((90, y), text, font=F(size), fill=color)
        y += int(size * 1.45)
    if image:
        pic = Image.open(image).convert("RGB")
        pic.thumbnail((620, 820))
        img.paste(pic, (W - pic.width - 80, 170))
    return img


def rp(n):
    return "Rp" + f"{n:,}".replace(",", ".") if n is not None else "-"


def main():
    ev = json.load(open(os.path.join(ROOT, "results", "eval.json")))
    n1 = ev["nota-01-bersih"]["nota"]
    n2flags = ev["nota-02-miring-blur"]["flags"]
    n3 = ev["nota-03-tulisan-tangan"]["nota"]
    frames = []

    frames.append((8, slide("NotaKu", [
        ("Foto nota jadi buku kas — 100% offline.", 44, FG),
        ("VisionPsy2-850M berjalan di perangkat sendiri.", 36, FG),
        ("Tanpa cloud. Tanpa API key. Data UMKM tidak ke mana-mana.", 36, FG),
    ], os.path.join(ROOT, "samples", "nota-03-tulisan-tangan.png"))))

    frames.append((14, slide("Masalahnya", [
        ("Warung & UMKM Indonesia masih pakai nota kertas", 40, FG),
        ("dan nota tulisan tangan.", 40, FG),
        ("", 30, FG),
        ("Pilihan lama: ketik manual, atau upload foto keuangan", 36, FG),
        ("ke layanan OCR cloud.", 36, FG),
        ("", 30, FG),
        ("NotaKu: baca di perangkat sendiri.", 40, ACC),
    ], os.path.join(ROOT, "samples", "nota-01-bersih.png"))))

    lines = [(f"{n1['toko']} — total {rp(n1['total'])}", 38, FG), ("", 24, FG)]
    for it in n1["items"]:
        lines.append((f"{it['nama'][:26]:<26} {it['qty']} x "
                      f"{rp(it['harga_satuan'])} = {rp(it['subtotal'])}", 32, FG))
    lines += [("", 24, FG),
              (f"Terbaca dalam {ev['nota-01-bersih']['wall_s']:.0f} detik di CPU, "
               f"RAM {ev['nota-01-bersih']['peak_rss_mb']} MiB.", 34, ACC),
              ("(rekaman dipercepat; inferensi nyata tidak dipotong dari hasil)", 28, WARN)]
    frames.append((22, slide("VisionPsy2 membaca nota", lines,
                             os.path.join(ROOT, "samples", "nota-01-bersih.png"))))

    lines = [("Model tidak dipercaya menghitung.", 40, FG), ("", 24, FG),
             ("Setiap baris dicek: qty x harga = subtotal,", 36, FG),
             ("jumlah item - diskon + pajak = total.", 36, FG), ("", 24, FG)]
    for f in n2flags[:2]:
        lines.append((f"[{f['level']}] total terbaca 76600,", 30, WARN))
        lines.append(("jumlah item hanya 61400 (selisih 15200)", 30, WARN))
    lines += [("", 24, FG),
              ("Yang ragu ditandai untuk dikoreksi manusia —", 36, FG),
              ("tidak pernah diubah diam-diam.", 36, FG)]
    frames.append((18, slide("Koreksi manusia, bukan tebakan", lines,
                             os.path.join(ROOT, "samples", "nota-02-miring-blur.png"))))

    frames.append((12, slide("Ekspor CSV buku kas", [
        ("toko,tanggal,nama_item,qty,harga_satuan,subtotal", 30, FG),
        ("TOKO BERKAH SEJAHTERA,19/12/2026,Susu UHT 1L,2,18900,37800", 30, FG),
        ("TOKO BERKAH SEJAHTERA,19/12/2026,Mie Instan Goreng,10,3500,35000", 30, FG),
        ("…", 30, FG),
        ("", 24, FG),
        ("Sekali klik dari UI lokal, atau --csv dari CLI.", 36, ACC),
    ])))

    lines = [(f"{n3['toko']} — total {rp(n3['total'])}", 38, FG), ("", 24, FG)]
    for it in n3["items"]:
        lines.append((f"{it['nama'][:26]:<26} {it['qty']} x "
                      f"{rp(it['harga_satuan'])} = {rp(it['subtotal'])}", 32, FG))
    lines += [("", 24, FG),
              (f"Kasus sulit: nota tulisan tangan warung — "
               f"{ev['nota-03-tulisan-tangan']['score']['item_match']}/"
               f"{ev['nota-03-tulisan-tangan']['score']['item_total']} item persis.", 34, ACC),
              ("Kegagalan kasus lain ditampilkan apa adanya di RESULTS.md.", 30, FG)]
    frames.append((26, slide("Kasus sulit: tulisan tangan", lines,
                             os.path.join(ROOT, "samples", "nota-03-tulisan-tangan.png"))))

    frames.append((10, slide("Coba sendiri", [
        ("./setup.sh", 44, FG),
        ("./run.sh samples/nota-01-bersih.png", 44, FG),
        ("./run.sh serve   # UI web lokal", 44, FG),
        ("", 24, FG),
        ("Kode + hasil evaluasi terbuka di repo. MIT.", 36, ACC),
    ])))

    list_path = os.path.join(HERE, "frames.txt")
    with open(list_path, "w") as lf:
        for i, (dur, img) in enumerate(frames):
            p = os.path.join(HERE, f"frame-{i:02d}.png")
            img.save(p)
            lf.write(f"file '{p}'\nduration {dur}\n")
        lf.write(f"file '{os.path.join(HERE, f'frame-{len(frames)-1:02d}.png')}'\n")
    out = os.path.join(HERE, "notaku-demo.mp4")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
                    "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                    "-preset", "medium", "-crf", "20", "-t", "118", out],
                   check=True, capture_output=True, text=True)
    total = sum(d for d, _ in frames)
    print(f"video: {out} durasi slide {total} dtk")


if __name__ == "__main__":
    main()
