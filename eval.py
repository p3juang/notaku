#!/usr/bin/env python3
"""Evaluasi NotaKu pada sampel fiktif: akurasi per field vs ground truth.

Menjalankan model sungguhan (VisionPsy2 via llama.cpp) untuk tiap sampel,
menyimpan output mentah ke results/, dan menulis results/eval.json.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notaku

HERE = os.path.dirname(os.path.abspath(__file__))


def norm_name(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def score_case(truth, nota):
    """Skor per field. Item dicocokkan berdasarkan urutan."""
    fields = {}
    if nota is None:
        return {"parse_ok": False, "fields": {}, "item_match": 0,
                "item_total": len(truth["items"])}
    fields["toko"] = norm_name(truth["toko"]) in norm_name(nota["toko"]) or \
        norm_name(nota["toko"]) in norm_name(truth["toko"])
    fields["total"] = nota["total"] == truth["total"]
    fields["tunai"] = nota["tunai"] == truth["tunai"]
    fields["kembali"] = nota["kembali"] == truth["kembali"]
    fields["diskon"] = nota["diskon"] == truth["diskon"]
    fields["pajak"] = nota["pajak"] == truth["pajak"]
    item_ok = 0
    per_item = []
    for i, t in enumerate(truth["items"]):
        got = nota["items"][i] if i < len(nota["items"]) else {}
        ok = {
            "nama": norm_name(t["nama"]) == norm_name(got.get("nama")),
            "qty": got.get("qty") == t["qty"],
            "harga_satuan": got.get("harga_satuan") == t["harga_satuan"],
            "subtotal": got.get("subtotal") == t["subtotal"],
        }
        per_item.append(ok)
        if all(ok.values()):
            item_ok += 1
    return {"parse_ok": True, "fields": fields, "per_item": per_item,
            "item_match": item_ok, "item_total": len(truth["items"]),
            "items_read": len(nota["items"])}


def main():
    only = sys.argv[1:] or None
    truths = json.load(open(os.path.join(HERE, "samples", "ground_truth.json")))
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    out_path = os.path.join(HERE, "results", "eval.json")
    results = {}
    if os.path.exists(out_path):
        results = json.load(open(out_path))
    for truth in truths:
        cid = truth["id"]
        if only and cid not in only:
            continue
        img = os.path.join(HERE, "samples", cid + ".png")
        print(f"== {cid}: {truth['desc']}", flush=True)
        r = notaku.scan(img)
        with open(os.path.join(HERE, "results", cid + "-raw.txt"), "w") as f:
            f.write(r["raw"])
        score = score_case(truth, r["nota"])
        results[cid] = {"desc": truth["desc"], "wall_s": r["wall_s"],
                        "peak_rss_mb": r["peak_rss_mb"], "nota": r["nota"],
                        "flags": r["flags"], "score": score}
        print(f"   {r['wall_s']} dtk, RAM {r['peak_rss_mb']} MiB, "
              f"item persis {score['item_match']}/{score['item_total']}, "
              f"flag koreksi {len(r['flags'])}", flush=True)
        json.dump(results, open(out_path, "w"), ensure_ascii=False, indent=2)
    print("tersimpan:", out_path)


if __name__ == "__main__":
    main()
