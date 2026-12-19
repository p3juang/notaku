#!/usr/bin/env python3
"""NotaKu — pembaca nota/struk UMKM offline Bahasa Indonesia.

Foto nota -> VisionPsy2-850M (GGUF, llama.cpp, 100% lokal) -> JSON terstruktur
-> validasi aritmetika + flag baris ragu -> koreksi manusia -> ekspor CSV.

Tanpa API key, tanpa internet saat jalan. Hanya Python stdlib.

Pemakaian:
  python3 notaku.py scan samples/nota-01-bersih.png [--csv keluar.csv] [--json]
  python3 notaku.py serve [--port 8765]     # UI web lokal
  python3 notaku.py parse hasil-mentah.txt  # uji parser saja
"""
import argparse
import csv
import io
import json
import os
import re
import resource
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

PROMPT = (
    "Baca nota/struk pada gambar ini. Ekstrak semua item belanja dan kembalikan "
    "HANYA JSON valid dengan format persis: "
    '{"toko": "...", "tanggal": "...", '
    '"items": [{"nama": "...", "qty": 1, "harga_satuan": 0, "subtotal": 0}], '
    '"diskon": 0, "pajak": 0, "total": 0, "tunai": 0, "kembali": 0}. '
    "Semua angka dalam rupiah sebagai bilangan bulat tanpa pemisah ribuan. "
    "Jika diskon, pajak, tunai, atau kembali tidak tertulis, isi 0. "
    "Jangan tambahkan teks apa pun di luar JSON."
)

MODEL_NAME = "VisionPsy2-850M-q4_k_m-imat.gguf"
MMPROJ_NAME = "mmproj-VisionPsy2-850M-q8.gguf"


def _first_existing(candidates):
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def find_runtime():
    """Cari binary llama-mtmd-cli + model: env > ./bin,./models > ../bin,../models."""
    bin_path = _first_existing([
        os.environ.get("NOTAKU_LLAMA_BIN"),
        os.path.join(HERE, "bin", "llama-mtmd-cli"),
        os.path.join(HERE, "..", "bin", "llama-mtmd-cli"),
    ])
    model = _first_existing([
        os.environ.get("NOTAKU_MODEL"),
        os.path.join(HERE, "models", MODEL_NAME),
        os.path.join(HERE, "..", "models", MODEL_NAME),
    ])
    mmproj = _first_existing([
        os.environ.get("NOTAKU_MMPROJ"),
        os.path.join(HERE, "models", MMPROJ_NAME),
        os.path.join(HERE, "..", "models", MMPROJ_NAME),
    ])
    return bin_path, model, mmproj


# ---------------------------------------------------------------- parser ----

def coerce_int(value):
    """Koersi angka model ke int. Menangani: int, float, '68000', '68.000',
    'Rp 68.000', '68,000', '-1.500', None, '' -> None bila tak terbaca."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    s = str(value).strip()
    s = re.sub(r"(?i)\b(rp|idr)\b\.?", "", s).strip()
    s = s.replace(" ", "")
    if not s:
        return None
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()-")
    # Pemisah ribuan Indonesia '.' atau ','; desimal ',00' / '.00' di ujung dibuang.
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+([.,]00)?", s):
        s = re.sub(r"[.,]00$", "", s)
        s = s.replace(".", "").replace(",", "")
    elif re.fullmatch(r"\d+[.,]00", s):
        s = re.sub(r"[.,]00$", "", s)
    elif re.fullmatch(r"\d+", s):
        pass
    else:
        digits = re.sub(r"\D", "", s)
        if not digits:
            return None
        s = digits
    n = int(s)
    return -n if neg else n


def extract_json(raw):
    """Ambil objek JSON pertama dari output mentah model.

    Menangani awalan <think>...</think> (termasuk kosong), code fence,
    dan teks bebas di sekitar JSON.
    """
    if raw is None:
        return None
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.S | re.I)
    text = text.replace("```json", "```").replace("```", "")
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def normalize(data):
    """Normalisasi dict hasil model ke skema NotaKu dengan angka int/None."""
    if not isinstance(data, dict):
        return None
    items = []
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        items.append({
            "nama": str(it.get("nama") or "").strip(),
            "qty": coerce_int(it.get("qty")),
            "harga_satuan": coerce_int(it.get("harga_satuan", it.get("harga"))),
            "subtotal": coerce_int(it.get("subtotal")),
        })
    return {
        "toko": str(data.get("toko") or "").strip(),
        "tanggal": str(data.get("tanggal") or "").strip(),
        "items": items,
        "diskon": abs(coerce_int(data.get("diskon")) or 0),
        "pajak": coerce_int(data.get("pajak")) or 0,
        "total": coerce_int(data.get("total")),
        "tunai": coerce_int(data.get("tunai")),
        "kembali": coerce_int(data.get("kembali")),
    }


def validate(nota):
    """Validasi aritmetika. Mengembalikan daftar flag koreksi.

    Setiap flag: {"level": "ragu"|"salah", "field": ..., "pesan": ...,
    "terbaca": ..., "hitungan": ...}. Baris tanpa flag = konsisten.
    """
    flags = []
    if nota is None:
        return [{"level": "salah", "field": "json",
                 "pesan": "Output model tidak mengandung JSON yang bisa diparse."}]
    if not nota["items"]:
        flags.append({"level": "salah", "field": "items",
                      "pesan": "Tidak ada item terbaca."})
    jumlah = 0
    for i, it in enumerate(nota["items"]):
        label = f"items[{i}] {it['nama'] or '(tanpa nama)'}"
        if not it["nama"]:
            flags.append({"level": "ragu", "field": label,
                          "pesan": "Nama item kosong."})
        for k in ("qty", "harga_satuan", "subtotal"):
            if it[k] is None:
                flags.append({"level": "salah", "field": f"{label}.{k}",
                              "pesan": f"{k} tidak terbaca."})
        # Pola kesalahan model yang teramati: harga_satuan tersalin dari
        # subtotal saat qty>1. Bila subtotal habis dibagi qty, perbaiki
        # secara deterministik DAN tandai agar manusia tetap memeriksa.
        if (it["qty"] and it["qty"] > 1
                and it["harga_satuan"] is not None
                and it["harga_satuan"] == it["subtotal"]
                and it["subtotal"] % it["qty"] == 0):
            benar = it["subtotal"] // it["qty"]
            flags.append({
                "level": "diperbaiki", "field": f"{label}.harga_satuan",
                "pesan": (f"harga_satuan terbaca sama dengan subtotal "
                          f"({it['subtotal']}); diperbaiki jadi {benar} "
                          f"(subtotal/qty). Periksa kembali."),
                "terbaca": it["harga_satuan"], "hitungan": benar})
            it["harga_satuan"] = benar
        if None not in (it["qty"], it["harga_satuan"], it["subtotal"]):
            hitung = it["qty"] * it["harga_satuan"]
            if hitung != it["subtotal"]:
                flags.append({
                    "level": "ragu", "field": f"{label}.subtotal",
                    "pesan": f"qty x harga = {hitung}, terbaca {it['subtotal']}.",
                    "terbaca": it["subtotal"], "hitungan": hitung})
        if it["subtotal"] is not None:
            jumlah += it["subtotal"]
    nota["jumlah_item"] = jumlah
    total_hitung = jumlah - nota["diskon"] + nota["pajak"]
    nota["total_hitung"] = total_hitung
    if nota["total"] is None:
        flags.append({"level": "salah", "field": "total",
                      "pesan": "Total tidak terbaca.",
                      "hitungan": total_hitung})
    elif nota["total"] != total_hitung:
        flags.append({
            "level": "ragu", "field": "total",
            "pesan": (f"Jumlah item - diskon + pajak = {total_hitung}, "
                      f"total terbaca {nota['total']} "
                      f"(selisih {nota['total'] - total_hitung})."),
            "terbaca": nota["total"], "hitungan": total_hitung})
    if nota["tunai"] and nota["total"] is not None and nota["kembali"] is not None:
        kembali_hitung = nota["tunai"] - nota["total"]
        if kembali_hitung != nota["kembali"]:
            flags.append({
                "level": "ragu", "field": "kembali",
                "pesan": (f"Tunai - total = {kembali_hitung}, "
                          f"kembali terbaca {nota['kembali']}."),
                "terbaca": nota["kembali"], "hitungan": kembali_hitung})
    return flags


def parse_raw(raw):
    nota = normalize(extract_json(raw))
    flags = validate(nota)
    return nota, flags


# -------------------------------------------------------------- inferensi ----

def run_model(image_path, threads=4, timeout=900):
    bin_path, model, mmproj = find_runtime()
    missing = [n for n, p in (("llama-mtmd-cli", bin_path),
                              ("model GGUF", model),
                              ("mmproj GGUF", mmproj)) if not p]
    if missing:
        raise FileNotFoundError(
            "Tidak ditemukan: " + ", ".join(missing) +
            ". Jalankan ./setup.sh dulu (unduh model resmi + llama.cpp).")
    cmd = [bin_path, "-m", model, "--mmproj", mmproj,
           "--image", os.path.abspath(image_path), "-p", PROMPT,
           "-n", "1024", "--temp", "0", "-t", str(threads), "-c", "4096"]
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    wall = time.time() - t0
    peak_mb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return {"raw": p.stdout, "stderr": p.stderr, "exit": p.returncode,
            "wall_s": round(wall, 1), "peak_rss_mb": round(peak_mb)}


def scan(image_path):
    run = run_model(image_path)
    nota, flags = parse_raw(run["raw"])
    return {"nota": nota, "flags": flags, "raw": run["raw"],
            "wall_s": run["wall_s"], "peak_rss_mb": run["peak_rss_mb"]}


# ------------------------------------------------------------------- CSV ----

def nota_to_csv(nota):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["toko", "tanggal", "nama_item", "qty", "harga_satuan",
                "subtotal", "diskon", "pajak", "total"])
    for it in nota["items"]:
        w.writerow([nota["toko"], nota["tanggal"], it["nama"], it["qty"],
                    it["harga_satuan"], it["subtotal"], "", "", ""])
    w.writerow([nota["toko"], nota["tanggal"], "TOTAL", "", "",
                nota.get("jumlah_item", ""), nota["diskon"], nota["pajak"],
                nota["total"]])
    return buf.getvalue()


def rp(n):
    if n is None:
        return "-"
    return "Rp" + f"{n:,}".replace(",", ".")


def print_nota(result):
    nota, flags = result["nota"], result["flags"]
    if nota is None:
        print("GAGAL parse output model. Output mentah:\n", result["raw"])
        return
    print(f"Toko    : {nota['toko'] or '-'}")
    print(f"Tanggal : {nota['tanggal'] or '-'}")
    print("-" * 64)
    for it in nota["items"]:
        print(f"{it['nama'][:34]:<34} {str(it['qty']):>3} x "
              f"{rp(it['harga_satuan']):>12} = {rp(it['subtotal']):>12}")
    print("-" * 64)
    if nota["diskon"]:
        print(f"Diskon  : -{rp(nota['diskon'])}")
    if nota["pajak"]:
        print(f"Pajak   : +{rp(nota['pajak'])}")
    print(f"TOTAL   : {rp(nota['total'])}  (hitungan ulang: "
          f"{rp(nota.get('total_hitung'))})")
    if nota["tunai"]:
        print(f"Tunai   : {rp(nota['tunai'])}   Kembali: {rp(nota['kembali'])}")
    print(f"Waktu   : {result['wall_s']} dtk, RAM puncak "
          f"{result['peak_rss_mb']} MiB")
    if flags:
        print("\nPERLU KOREKSI:")
        for f in flags:
            print(f"  [{f['level']}] {f['field']}: {f['pesan']}")
    else:
        print("\nSemua baris konsisten secara aritmetika. ✓")


# --------------------------------------------------------------- web UI ----

PAGE = """<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">
<title>NotaKu — pembaca nota offline</title>
<style>
body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1c1c1c}
h1{margin-bottom:.2rem}.sub{color:#555;margin-top:0}
table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{border:1px solid #ccc;padding:.4rem .5rem;text-align:left}
td input{width:100%;border:0;font:inherit;background:transparent}
.num{text-align:right}.ragu{background:#fff3cd}.salah{background:#f8d7da}
button{font:inherit;padding:.5rem 1rem;cursor:pointer}
#status{margin:1rem 0;color:#555}img{max-width:320px;border:1px solid #ccc}
.flag{padding:.4rem .6rem;margin:.3rem 0;border-radius:4px}
</style></head><body>
<h1>NotaKu</h1>
<p class="sub">Foto nota &rarr; JSON terstruktur, 100% offline di perangkat ini
(VisionPsy2-850M via llama.cpp). Baris kuning/merah = perlu koreksi.</p>
<input type="file" id="file" accept="image/*">
<button id="scan">Baca nota</button>
<div id="status"></div>
<div style="display:flex;gap:1rem;flex-wrap:wrap">
  <img id="preview" hidden>
  <div id="out" style="flex:1;min-width:340px"></div>
</div>
<button id="csv" hidden>Unduh CSV</button>
<script>
let nota=null;
const $=id=>document.getElementById(id);
$('file').onchange=e=>{const f=e.target.files[0];if(f){$('preview').src=URL.createObjectURL(f);$('preview').hidden=false;}};
$('scan').onclick=async()=>{
  const f=$('file').files[0]; if(!f){alert('Pilih foto nota dulu');return;}
  $('status').textContent='Membaca nota di perangkat ini… (±40 detik di CPU)';
  const fd=new FormData(); fd.append('image',f);
  const r=await fetch('/scan',{method:'POST',body:fd});
  const d=await r.json(); nota=d.nota;
  $('status').textContent=`Selesai dalam ${d.wall_s} detik, RAM puncak ${d.peak_rss_mb} MiB.`;
  render(d);
};
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function render(d){
  if(!d.nota){$('out').innerHTML='<p class="flag salah">Output model tidak bisa diparse.</p><pre>'+esc(d.raw)+'</pre>';return;}
  const bad=new Set(d.flags.map(f=>f.field));
  const rowBad=i=>d.flags.some(f=>f.field.startsWith('items['+i+']'));
  let h=`<p><b>${esc(d.nota.toko)}</b> — ${esc(d.nota.tanggal)}</p><table>
  <tr><th>Item</th><th>Qty</th><th>Harga</th><th>Subtotal</th></tr>`;
  d.nota.items.forEach((it,i)=>{
    h+=`<tr class="${rowBad(i)?'ragu':''}">
    <td><input data-i="${i}" data-k="nama" value="${esc(it.nama)}"></td>
    <td class="num"><input data-i="${i}" data-k="qty" value="${it.qty??''}"></td>
    <td class="num"><input data-i="${i}" data-k="harga_satuan" value="${it.harga_satuan??''}"></td>
    <td class="num"><input data-i="${i}" data-k="subtotal" value="${it.subtotal??''}"></td></tr>`;
  });
  h+=`</table><p>Diskon: ${d.nota.diskon} &nbsp; Pajak: ${d.nota.pajak}<br>
  <b>Total terbaca: ${d.nota.total}</b> (hitungan ulang: ${d.nota.total_hitung})<br>
  Tunai: ${d.nota.tunai??'-'} &nbsp; Kembali: ${d.nota.kembali??'-'}</p>`;
  d.flags.forEach(f=>{h+=`<div class="flag ${f.level}">[${f.level}] ${esc(f.field)}: ${esc(f.pesan)}</div>`;});
  if(!d.flags.length)h+='<div class="flag" style="background:#d4edda">Semua baris konsisten secara aritmetika. ✓</div>';
  $('out').innerHTML=h; $('csv').hidden=false;
  document.querySelectorAll('td input').forEach(inp=>inp.onchange=()=>{
    const i=+inp.dataset.i,k=inp.dataset.k;
    nota.items[i][k]=k==='nama'?inp.value:(parseInt(inp.value.replace(/\\D/g,''))||null);
  });
}
$('csv').onclick=async()=>{
  const r=await fetch('/csv',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(nota)});
  const blob=await r.blob(); const a=document.createElement('a');
  a.href=URL.createObjectURL(blob); a.download='notaku.csv'; a.click();
};
</script></body></html>"""


def serve(port):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import cgi  # noqa: F401  (tersedia di 3.12; parsing manual di bawah)
    import tempfile

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, PAGE, "text/html; charset=utf-8")
            else:
                self._send(404, "not found", "text/plain")

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            if self.path == "/csv":
                nota = normalize(json.loads(body or b"{}"))
                validate(nota)
                self._send(200, nota_to_csv(nota), "text/csv; charset=utf-8")
                return
            if self.path != "/scan":
                self._send(404, "not found", "text/plain")
                return
            # multipart sederhana: ambil payload file pertama
            ctype = self.headers.get("Content-Type", "")
            m = re.search(r"boundary=(.+)$", ctype)
            if not m:
                self._send(400, json.dumps({"error": "multipart boundary hilang"}))
                return
            boundary = m.group(1).strip().strip('"').encode()
            parts = body.split(b"--" + boundary)
            img = None
            for part in parts:
                if b'name="image"' in part:
                    img = part.split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                    break
            if not img:
                self._send(400, json.dumps({"error": "field image kosong"}))
                return
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                tf.write(img)
                path = tf.name
            try:
                result = scan(path)
            except Exception as e:  # tampilkan jujur ke UI
                self._send(500, json.dumps({"error": str(e)}))
                return
            finally:
                os.unlink(path)
            self._send(200, json.dumps(result, ensure_ascii=False))

    print(f"NotaKu jalan di http://127.0.0.1:{port}  (Ctrl+C untuk berhenti)")
    HTTPServer(("127.0.0.1", port), H).serve_forever()


# ------------------------------------------------------------------- CLI ----

def main():
    ap = argparse.ArgumentParser(description="NotaKu — pembaca nota offline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="baca satu foto nota")
    s.add_argument("image")
    s.add_argument("--csv", help="tulis CSV ke file ini")
    s.add_argument("--json", action="store_true", help="keluaran JSON")
    p = sub.add_parser("parse", help="parse output mentah model dari file")
    p.add_argument("file")
    w = sub.add_parser("serve", help="UI web lokal")
    w.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    if args.cmd == "parse":
        raw = open(args.file).read()
        nota, flags = parse_raw(raw)
        print(json.dumps({"nota": nota, "flags": flags},
                         ensure_ascii=False, indent=2))
        return
    if args.cmd == "serve":
        serve(args.port)
        return
    result = scan(args.image)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_nota(result)
    if args.csv and result["nota"]:
        with open(args.csv, "w", newline="") as f:
            f.write(nota_to_csv(result["nota"]))
        print(f"CSV ditulis: {args.csv}")


if __name__ == "__main__":
    main()
