---
venue: ICRA
year: 2023
repo: kopp-j__clutter-ds
url: https://www.github.com/kopp-j/clutter-ds
commit: 76327c1
paper: Tackling Clutter in Radar Data - Label Generation and Detection Using PointNet++
languages: Python
ros: none
upstream_docker: none
replication_files: Dockerfile, docker/fetch_sequences.py, docker/run_demo.py
base_image: python:3.10-slim
gpu_required: "no"
data: downloaded RadarScenes sequences 81, 90, 96 (radar_data.h5 + scenes.json, 50 MB) by HTTP range reads from the 11 GB Zenodo zip
demo: runs the upstream clutter label generation on 3 RadarScenes sequences, checks the labels and prints the class distribution next to Table I
run_command: docker build -t osrr/kopp-j__clutter-ds:demo . && docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void osrr/kopp-j__clutter-ds:demo
result: partial
result_detail: 3 of 158 RadarScenes sequences (443,395 detections) relabeled, all checks pass; moving 1.66 % / clutter 6.35 % / stationary 91.98 % vs Table I (full set) 3.35 / 5.57 / 91.08 %; PointNet++ detector not released (no code or weights)
fixes: "@unqiue typo in src/clutter_labels.py (NameError on import) fixed in the image copy; radar_scenes installed with --no-deps (avoids PySide6/Qt); remote-zip fetcher to avoid downloading the 11 GB archive"
image_size: 219 MB
build_minutes: 1
work_minutes: 45
date: "2026-12-16"
---

## Summary

The repository releases only the automatic label generation of the paper (Sec. III): a single script that rewrites
the RadarScenes labels into *moving object*, *stationary* and *clutter*. The PointNet++ clutter detector (Sec. IV-V,
the paper's other half) is not released (no code, no weights), and training it is out of scope anyway. The script
was containerized (CPU only, `python:3.10-slim`), run on three real RadarScenes sequences fetched without downloading
the full 11 GB archive, and its output checked. The class distribution is close to Table I for clutter/stationary;
moving objects are under-represented in these three short sequences. Result `partial`: the released part works, but
Table I is computed on all 158 sequences (not reproduced) and the detection results are not reproducible from this
repository.

## Repository

- `src/generate_clutter_labels.py` (149 lines): iterates over `data/sequences.json`, opens each
  `radar_data.h5` in `r+` mode and relabels each scene (sensor scan): original object classes -> moving object;
  background detections within 0.3 m range and 2°-4° azimuth of an object detection -> moving object (only if
  themselves moving, |v| >= 0.5 m/s); remaining background: |vr_compensated| >= 0.5 m/s -> clutter, else stationary
  (|vr| used when vr_compensated is NaN). Parameters match Sec. III of the paper.
- `src/clutter_labels.py`: `ClutterLabel` enum (CLUTTER=0, MOVING_OBJECT=1, STATIONARY=2).
- Dependencies: `radar_scenes` (PyPI, 1.0.4), h5py, numpy. No Docker files upstream.

## Steps

1. Read README and the two source files; read the paper (arXiv 2303.09530): Table I gives the class ratios of the
   relabeled data set (moving 3.35 %, clutter 5.57 %, stationary 91.08 %).
2. Data: RadarScenes is open on Zenodo (record 4559821, CC BY-NC-SA 4.0, no registration) but is one 11 GB zip.
   Zenodo honours HTTP `Range` (206), so `docker/fetch_sequences.py` wraps a range-request file object around
   `zipfile.ZipFile` and extracts only `data/sequences.json` and the chosen sequences' `scenes.json` + `radar_data.h5`
   (camera images skipped). `--list` prints per-sequence sizes. First attempts: `io.BufferedReader` needs
   `readinto` (NotImplementedError) -> added; Zenodo dropped a connection (`http.client.IncompleteRead`) -> retry
   also on `HTTPException`. Zenodo is slow (about 10 min for the 3 smallest sequences, ~50 MB).
3. Dockerfile: `python:3.10-slim`, `numpy<2`, `h5py`, `radar_scenes==1.0.4 --no-deps` (its requirements include
   PySide6/pyqtgraph for the viewer, not needed; `radar_scenes.sequence`/`labels` import fine without them).
   Upstream bug: `src/clutter_labels.py` uses `@unqiue` -> `NameError` on import, so the script cannot run as
   shipped; fixed by `sed` on the image's copy (tracked file untouched), checked at build time. Non-root `USER demo`.
4. `docker/run_demo.py`: fetch (skipped if present), trim `sequences.json` to the fetched sequences (the script
   iterates over all 158 otherwise), back up the original h5 files (restored on re-run), run the upstream script with
   `--yes`, then check: labels only in {0,1,2}; every original object detection -> moving; no clutter with
   |v| < 0.5 m/s; all non-float fields unchanged. Prints per-sequence and total class ratios vs Table I.
5. Run with pre-fetched data mounted (`CLUTTER_DATA`): PASS in ~3 min (label generation ~2 min, pure-Python loops).
   Re-run on the same directory: identical numbers. Default run (self-fetching into a temp dir inside the container): PASS with identical numbers.
6. All containers run with `--cpus=3` and `-e NVIDIA_VISIBLE_DEVICES=void`; no compilation (nothing to parallelise).

## Result

```
[demo] running src/generate_clutter_labels.py on 3 sequences
Starting automatic relabeling of the RadarScenes data set for clutter detection.
Provided command line arguments: {'dataset_path': PosixPath('/data'), 'yes': True}
Success! Original labels of RadarScenes data set were replaced with newly generated annotations regarding clutter.
[demo] sequence_81: 85863 detections; moving=1159 (1.35 %) clutter=5076 (5.91 %) stationary=79628 (92.74 %); background->moving (tolerance search)=9
[demo] sequence_90: 197787 detections; moving=3212 (1.62 %) clutter=13561 (6.86 %) stationary=181014 (91.52 %); background->moving (tolerance search)=7
[demo] sequence_96: 159745 detections; moving=3005 (1.88 %) clutter=9533 (5.97 %) stationary=147207 (92.15 %); background->moving (tolerance search)=2
[demo] total 443395 detections in 3 sequences
[demo] class           this run  paper (Tab. I)
[demo] MOVING_OBJECT      1.66%           3.35%
[demo] CLUTTER            6.35%           5.57%
[demo] STATIONARY        91.98%          91.08%
[demo] RESULT: PASS
```

The default self-fetching run (`docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void osrr/kopp-j__clutter-ds:demo`, fetch into a temp dir inside the container, as non-root user) printed the 7 `[fetch]` lines and then exactly the same numbers and `[demo] RESULT: PASS`.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/kopp-j__clutter-ds.git
cd kopp-j__clutter-ds
docker build -t osrr/kopp-j__clutter-ds:demo .
# self-contained: fetches 3 sequences (~50 MB) from Zenodo into a temp dir, ~10-15 min in total
docker run --rm --cpus=3 osrr/kopp-j__clutter-ds:demo
# keep the data (directory writable by uid 1000); other sequences via CLUTTER_SEQUENCES
docker run --rm -v <data>:/data -e CLUTTER_DATA=/data -e CLUTTER_SEQUENCES="sequence_81 sequence_90" osrr/kopp-j__clutter-ds:demo
# full data set (after downloading and extracting RadarScenes.zip to <radarscenes>)
docker run --rm -v <radarscenes>:/data osrr/kopp-j__clutter-ds:demo python3 src/generate_clutter_labels.py --dataset-path /data --yes
```

## Limitations / notes

- Only 3 of 158 sequences (the smallest ones, chosen for download time) were relabeled; Table I is for the whole
  data set, so the ratios are only indicative. Moving objects are rarer in these short sequences (1.66 % vs 3.35 %);
  clutter (6.35 % vs 5.57 %) and stationary (91.98 % vs 91.08 %) are close.
- The PointNet++ clutter detector, its training and the evaluation (Sec. IV-V, Tables II-IV) are not in the
  repository; not attempted (training is out of scope; no released weights).
- Upstream bug: `@unqiue` typo in `src/clutter_labels.py` makes the script crash on import as shipped.
- Minor difference to the paper's description: the tolerance search only re-assigns background detections that are
  themselves moving (|v| >= 0.5 m/s); slow background near an object stays stationary. In the 3 sequences this
  re-assigned only 2-9 detections per sequence.
- The script processes detections in pure-Python loops (~2 min for 443 k detections on 3 CPUs); the full 119 M
  detections would take roughly 8-10 h.
- RadarScenes is CC BY-NC-SA 4.0; the data are downloaded at run time, not redistributed.

## Reviewer note (2026-12-16)
Partial confirmed. The repo contains only the label-generation script. It ran on 3 of the 158 RadarScenes sequences: clutter 6.35% vs 5.57% and stationary 91.98% vs 91.08% are close to Table I (full set), moving is 1.66% vs 3.35%. The PointNet++ detector (the paper's second half) is not released, so it was not run; training is out of scope anyway. Upstream bug: the `@unqiue` typo in src/clutter_labels.py raises a NameError on import; the image patches its own copy.
