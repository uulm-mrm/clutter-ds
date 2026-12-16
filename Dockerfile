# Radar clutter data set: automatic clutter label generation for RadarScenes
# (Kopp, Kellner, Piroli, Dietmayer, "Tackling Clutter in Radar Data - Label Generation and
#  Detection Using PointNet++", ICRA 2023). CPU only; the repository contains only the
# label-generation script (no PointNet++ code or weights).
#
# Build:   docker build -t osrr/kopp-j__clutter-ds:demo .
#
# Demo (fetches 3 small RadarScenes sequences, ~50 MB of radar data, via HTTP range requests
# from the 11 GB Zenodo zip, CC BY-NC-SA 4.0; runs the upstream script; prints the class
# distribution next to Table I and "[demo] RESULT: PASS|FAIL"):
#          docker run --rm osrr/kopp-j__clutter-ds:demo
#          docker run --rm -e CLUTTER_SEQUENCES="sequence_81 sequence_125" osrr/kopp-j__clutter-ds:demo
#
# Keep the relabeled data on the host (directory must be writable by uid 1000):
#          docker run --rm -v <data>:/data -e CLUTTER_DATA=/data osrr/kopp-j__clutter-ds:demo
#
# Full data set (after downloading and extracting RadarScenes.zip to <radarscenes>):
#          docker run --rm -v <radarscenes>:/data osrr/kopp-j__clutter-ds:demo \
#              python3 src/generate_clutter_labels.py --dataset-path /data --yes

FROM python:3.10-slim

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONUNBUFFERED=1

# radar_scenes pulls in PySide6/pyqtgraph for its viewer; the label generation only needs
# radar_scenes.sequence / radar_scenes.labels, h5py and numpy.
RUN pip install "numpy<2" "h5py>=3.1" \
    && pip install --no-deps radar_scenes==1.0.4

COPY . /clutter-ds
WORKDIR /clutter-ds

# Upstream bug: src/clutter_labels.py decorates the enum with "@unqiue" (NameError on import).
RUN sed -i 's/^@unqiue$/@unique/' src/clutter_labels.py \
    && python3 -c "import sys; sys.path.insert(0, 'src'); import clutter_labels; print(list(clutter_labels.ClutterLabel))" \
    && useradd -m -u 1000 demo

USER demo
CMD ["python3", "docker/run_demo.py"]
