# NotaKu — evaluation results

Five fictional Indonesian receipts with exact ground truth, read by
VisionPsy2-850M (GGUF `q4_k_m-imat` + mmproj Q8) via llama.cpp
`llama-mtmd-cli` b13507, `--temp 0 -c 4096`, CPU-only VM (shared 1.5 cores,
8 GB RAM). All sample data is invented; regenerate with
`python3 samples/make_samples.py`, rerun with `python3 eval.py`.
Raw model output per case is in `results/<case>-raw.txt`; full structured
results in `results/eval.json`.

## Summary

| Case | What it tests | Items exact | Shop/total/cash/change | Time | Peak RAM |
|---|---|---|---|---|---|
| nota-01-bersih | clean printed receipt, 5 items | **5/5** | all correct | 53 s | 1,189 MiB |
| nota-02-miring-blur | tilted −5°, blurred, dim, shrunk photo | 2/4 | total correct, cash missed | 41 s | 1,189 MiB |
| nota-03-tulisan-tangan | handwritten warung note (simulated script) | **4/4** | all correct | 56 s | 1,190 MiB |
| nota-04-panjang | long grocery receipt, 12 items | **12/12** | all correct | 74 s | 1,224 MiB |
| nota-05-diskon-ppn | discount + 11% VAT | **3/3** | all correct incl. discount & VAT | 38 s | 1,224 MiB |

**26/28 items exact overall** after the deterministic correction layer
described below; shop name and grand total were correct in all five cases.

## Expectation vs model answer vs final result, per case

### nota-01-bersih (normal case)
Expected total Rp147.000. The model read every name, qty, subtotal, total,
cash and change correctly, but on all three qty>1 rows it copied the
**subtotal into `harga_satuan`** (e.g. Susu UHT: qty 2, unit price read as
37.800 instead of 18.900). NotaKu's validator detects exactly this pattern
(unit price == subtotal, subtotal divisible by qty), repairs it
deterministically (37.800/2 = 18.900) and flags each repaired row
`[diperbaiki]` for human review. Final: 5/5 items exact, 3 transparent flags.

### nota-02-miring-blur (hard case — honest failure)
Expected total Rp76.600. On the degraded photo the model made real OCR
errors: "Air Mineral 600ml, 4 × 4.000 = 16.000" became
"Air Mineral, 4 × 600 = 2.400" (the 600ml size swallowed the price), and
"Biskuit Cokelat 2 × 9.800" became "2 × 9.000". Cash (Rp100.000) was missed
entirely (read as 0). What saved the user: the grand total was still read
correctly (76.600) and the arithmetic validator flagged the inconsistency —
`[ragu] total: items sum to 61.400, receipt total reads 76.600
(difference 15.200)` — so the two wrong rows are exactly what a human is
asked to re-check against the photo. 2/4 items exact; no silent wrong CSV.

### nota-03-tulisan-tangan (hard case)
Handwritten warung note (blue ink, ruled paper, simulated script font).
Expected total Rp77.000. Model: **4/4 items exact**, shop, date, total, cash
and change all correct, zero correction flags. Caveat, stated plainly: this
is a rendered script font, not real handwriting; real handwriting variance
will be worse, which is why the correction UI exists.

### nota-04-panjang
12-item monthly grocery receipt, total Rp686.000. **12/12 items exact**,
zero flags, 74 s (longest output). Long receipts are not a problem for the
850M model at `-c 4096`.

### nota-05-diskon-ppn
Receipt with Rp25.700 discount and Rp25.443 VAT (11%). Model read discount
as **−25.700** (sign included) and again copied subtotal into unit price on
the qty-2 row. Parser normalises discount to a positive amount; validator
repairs the unit price with a flag. Final: **3/3 items exact**, discount,
VAT, total Rp256.743, cash and change all correct.

## What the parser had to handle (observed, not hypothetical)

- Numbers emitted as strings (`"68000"`), sometimes with Indonesian thousand
  separators (`"9.000"`, `"76.600"`) — see `results/nota-02-miring-blur-raw.txt`.
- A leading empty `<think>` block before the JSON (nota-02 raw output).
- Negative discount sign (nota-05, first run).
- Unit price copied from subtotal on qty>1 rows (nota-01, nota-05).

## A rejected experiment, reported honestly

We tried clarifying the prompt ("unit price is per item, not the subtotal").
It fixed nota-01 (5/5 with zero flags) but **broke both hard cases**
(nota-02 and nota-03 dropped to 0/4) and roughly doubled latency. The change
was reverted; the deterministic correction layer handles the unit-price
pattern more safely. Logs: `results/eval-eksperimen-prompt-ditolak.log`,
pre-fix baseline: `results/eval-run1-sebelum-perbaikan.json`
(22/28 items exact before the correction layer, 26/28 after).

## Reproduce exactly

```bash
./setup.sh        # official qvac/VisionPsy2-850M-GGUF weights + llama.cpp b13507
python3 samples/make_samples.py
python3 eval.py   # ~4 minutes on this VM; writes results/eval.json
./run.sh samples/nota-01-bersih.png
./run.sh serve    # http://127.0.0.1:8765
```

Model: `qvac/VisionPsy2-850M-GGUF`, `VisionPsy2-850M-q4_k_m-imat.gguf`
(463,741,120 bytes) + `mmproj-VisionPsy2-850M-q8.gguf` (113,564,288 bytes).
Runtime: llama.cpp release `b13507` (commit fe01f8efb), `llama-mtmd-cli`,
`-n 1024 --temp 0 -t 4 -c 4096`. The `-c 4096` flag matters: default context
peaks at ~3.9 GB RAM, `-c 4096` at ~1.2 GB with identical output.
Prompt (Indonesian, verbatim in `notaku.py`): asks for strict JSON with
`toko, tanggal, items[{nama, qty, harga_satuan, subtotal}], diskon, pajak,
total, tunai, kembali`, integer rupiah, 0 for absent fields.
