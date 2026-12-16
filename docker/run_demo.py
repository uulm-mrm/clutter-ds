#!/usr/bin/env python3
"""Headless demo: clutter label generation (Kopp et al., ICRA 2023) on RadarScenes sequences.

1. Fetch a few RadarScenes sequences (radar_data.h5 + scenes.json) with docker/fetch_sequences.py,
   unless they are already present in the data directory.
2. Keep a copy of the original labels, then run the upstream script
   src/generate_clutter_labels.py --dataset-path <dir> --yes (it overwrites the labels in place).
3. Check the result (only labels 0/1/2, every original object detection -> moving object,
   no low-velocity background detection -> clutter) and print the class distribution next to
   Table I of the paper (moving object 3.35 %, clutter 5.57 %, stationary 91.08 % on all 158 sequences).

Environment:
  CLUTTER_DATA       data directory (default: a fresh temporary directory); must contain or receives data/...
  CLUTTER_SEQUENCES  space-separated sequence names (default: "sequence_81 sequence_90 sequence_96")
"""
import json
import os
import subprocess  # nosec B404 (runs the repository's own scripts)
import sys
import tempfile
from pathlib import Path

import h5py
import numpy as np

REPO = Path(__file__).resolve().parent.parent
PAPER_RATIOS = {"MOVING_OBJECT": 3.35, "CLUTTER": 5.57, "STATIONARY": 91.08}
NAMES = {0: "CLUTTER", 1: "MOVING_OBJECT", 2: "STATIONARY"}
STATIC_ORIGINAL = 11  # radar_scenes.labels.Label.STATIC


def main():
    sequences = os.environ.get("CLUTTER_SEQUENCES", "sequence_81 sequence_90 sequence_96").split()
    data_root = os.environ.get("CLUTTER_DATA")
    if data_root:
        root = Path(data_root)
        root.mkdir(parents=True, exist_ok=True)
    else:
        root = Path(tempfile.mkdtemp(prefix="clutter_ds_"))
    data_dir = root / "data"

    # 1. data
    subprocess.run([sys.executable, str(REPO / "docker" / "fetch_sequences.py"), str(root), *sequences],
                   check=True)  # nosec B603
    # restrict sequences.json to the sequences that are present (the upstream script iterates over all)
    seq_json = data_dir / "sequences.json"
    full_json = data_dir / "sequences_full.json"
    if not full_json.exists():
        seq_json.rename(full_json)
    meta = json.loads(full_json.read_text())
    meta["sequences"] = {k: v for k, v in meta["sequences"].items() if k in sequences}
    seq_json.write_text(json.dumps(meta, indent=1))

    # keep the original labels (the upstream script overwrites radar_data.h5 in place)
    originals = {}
    for seq in sequences:
        h5_path = data_dir / seq / "radar_data.h5"
        backup = data_dir / seq / "radar_data_original.h5"
        if backup.exists():  # re-run on an already relabeled directory: restore the original first
            h5_path.write_bytes(backup.read_bytes())
        else:
            backup.write_bytes(h5_path.read_bytes())
        with h5py.File(h5_path, "r") as f:
            originals[seq] = f["radar_data"][:]

    # 2. upstream label generation
    print(f"[demo] running src/generate_clutter_labels.py on {len(sequences)} sequences", flush=True)
    subprocess.run([sys.executable, str(REPO / "src" / "generate_clutter_labels.py"),
                    "--dataset-path", str(root), "--yes"], check=True)  # nosec B603

    # 3. checks and statistics
    ok = True
    totals = np.zeros(3, dtype=np.int64)
    for seq in sequences:
        with h5py.File(data_dir / seq / "radar_data.h5", "r") as f:
            new = f["radar_data"][:]
        old = originals[seq]
        new_lab = new["label_id"].astype(int)
        old_lab = old["label_id"].astype(int)
        vel = np.where(np.isnan(old["vr_compensated"]), old["vr"], old["vr_compensated"])
        counts = np.bincount(new_lab, minlength=3)[:3]
        totals += counts
        bad_values = int(np.sum((new_lab < 0) | (new_lab > 2)))
        obj_not_moving = int(np.sum((old_lab != STATIC_ORIGINAL) & (new_lab != 1)))
        slow_clutter = int(np.sum((np.abs(vel) < 0.5) & (new_lab == 0)))
        bg_to_moving = int(np.sum((old_lab == STATIC_ORIGINAL) & (new_lab == 1)))
        unchanged_other = int(np.sum([np.any(old[k] != new[k]) for k in old.dtype.names if k != "label_id"
                                      and old[k].dtype.kind != "f"]))
        pct = 100.0 * counts / max(1, counts.sum())
        print(f"[demo] {seq}: {len(new)} detections; moving={counts[1]} ({pct[1]:.2f} %) "
              f"clutter={counts[0]} ({pct[0]:.2f} %) stationary={counts[2]} ({pct[2]:.2f} %); "
              f"background->moving (tolerance search)={bg_to_moving}", flush=True)
        if bad_values or obj_not_moving or slow_clutter or unchanged_other:
            ok = False
            print(f"[demo] {seq}: CHECK FAILED bad_values={bad_values} objects_not_moving={obj_not_moving} "
                  f"clutter_below_0.5m/s={slow_clutter} other_fields_changed={unchanged_other}")
    pct = 100.0 * totals / max(1, totals.sum())
    print(f"[demo] total {totals.sum()} detections in {len(sequences)} sequences")
    print(f"[demo] {'class':<14}{'this run':>10}{'paper (Tab. I)':>16}")
    for idx in (1, 0, 2):
        print(f"[demo] {NAMES[idx]:<14}{pct[idx]:>9.2f}%{PAPER_RATIOS[NAMES[idx]]:>15.2f}%")
    print(f"[demo] output: {data_dir}")
    print(f"[demo] RESULT: {'PASS' if ok and totals.sum() > 0 else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
