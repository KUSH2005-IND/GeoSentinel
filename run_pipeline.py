# run_pipeline.py
"""
CLI runner for the encroachment detection pipeline.
Outputs GeoJSON + summary to console.

Usage:
    python run_pipeline.py \
        --t1 data/t1 \
        --t2 data/t2 \
        --shapefile data/shapefiles/railway.shp \
        --buffer 100 \
        --threshold 0.15 \
        --date 2025-01-15

Then launch dashboard:
    streamlit run app.py
"""

import argparse
from pathlib import Path

from core.preprocessing import preprocess_epoch_pair
from core.detection import run_change_detection
from core.morphology import clean_detection_mask
from core.extraction import extract_detections, detections_to_geojson
from core.verification import verify_encroachments
from core.gis_utils import load_corridor, create_buffer


def run(args):
    print("=" * 60)
    print("ENCROACHMENT DETECTION PIPELINE")
    print("=" * 60)

    # 1. Geometry
    print("\n[1/5] Loading corridor geometry...")
    corridor_gdf = load_corridor(args.shapefile)
    buffer_utm, buffer_wgs84 = create_buffer(corridor_gdf, distance_m=args.buffer)

    # 2. Preprocessing
    print("\n[2/5] Loading and preprocessing image pair...")
    ep1, ep2 = preprocess_epoch_pair(args.t1, args.t2)

    # 3. Change Detection
    print("\n[3/5] Running NDBI change detection...")
    detection_result = run_change_detection(
        ep1, ep2,
        ndbi_threshold=args.threshold
    )

    # 4. Noise Removal
    print("\n[4/5] Morphological filtering...")
    clean_mask = clean_detection_mask(
        detection_result['binary_mask'],
        min_area_pixels=5
    )

    # 5. Extract + Verify
    print("\n[5/5] Extracting and verifying encroachments...")
    raw_detections = extract_detections(
        clean_mask,
        detection_result['transform'],
        corridor_gdf,
        observation_date=args.date
    )
    confirmed, rejected = verify_encroachments(
        raw_detections, buffer_utm, max_distance_m=args.buffer + 50
    )

    # Output
    Path("outputs").mkdir(exist_ok=True)
    if confirmed:
        detections_to_geojson(confirmed, "outputs/detections.geojson")

    print("\n" + "=" * 60)
    print("RESULTS SUMMARY")
    print("=" * 60)
    print(f"Total raw detections : {len(raw_detections)}")
    print(f"Confirmed in buffer  : {len(confirmed)}")
    print(f"Rejected             : {len(rejected)}")
    print()
    for d in confirmed:
        print(f"  {d['id']}  Lat={d['lat']}  Lon={d['lon']}  "
              f"Area={d['area_m2']:.0f}m2  Dist={d['distance_m']:.0f}m  "
              f"Conf={d['confidence']}")

    print("\nLaunch dashboard with:")
    print("  streamlit run app.py")
    print("=" * 60)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Encroachment Detection Pipeline')
    parser.add_argument('--t1', default='data/t1', help='T1 image directory')
    parser.add_argument('--t2', default='data/t2', help='T2 image directory')
    parser.add_argument('--shapefile', default='data/shapefiles/railway.shp')
    parser.add_argument('--buffer', type=float, default=100.0)
    parser.add_argument('--threshold', type=float, default=0.15)
    parser.add_argument('--date', default='2025-01-15')
    args = parser.parse_args()
    run(args)
