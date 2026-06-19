# core/extraction.py
import numpy as np
import cv2
import geopandas as gpd
from shapely.geometry import box
from core.gis_utils import pixel_to_latlon, distance_to_corridor


def extract_detections(
    clean_mask: np.ndarray,
    transform,
    corridor_gdf: gpd.GeoDataFrame,
    observation_date: str = "2025-01-01"
) -> list:
    """
    Convert binary mask → list of detection dicts with geospatial attributes.

    For each connected component:
        - Compute centroid in pixel space
        - Convert to lat/lon using raster transform
        - Compute bounding box in geographic coords
        - Compute area in m²
        - Compute distance to nearest corridor segment
        - Assign unique detection ID

    Returns:
        List of dicts, each representing one potential encroachment.
    """
    mask_255 = (clean_mask * 255).astype(np.uint8)
    contours, _ = cv2.findContours(mask_255, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    detections = []

    for idx, cnt in enumerate(contours):
        # Bounding box in pixel space
        px, py, pw, ph = cv2.boundingRect(cnt)

        # Centroid
        M = cv2.moments(cnt)
        if M['m00'] == 0:
            continue
        cx_px = int(M['m10'] / M['m00'])
        cy_px = int(M['m01'] / M['m00'])

        # Convert corners and centroid to geographic coords
        lat_center, lon_center = pixel_to_latlon(cy_px, cx_px, transform)
        lat_tl, lon_tl = pixel_to_latlon(py, px, transform)
        lat_br, lon_br = pixel_to_latlon(py + ph, px + pw, transform)

        # Area estimate: pixel count × pixel size
        # Sentinel-2 at 10m/pixel → 1 pixel = 100 m²
        area_pixels = cv2.contourArea(cnt)
        area_m2 = area_pixels * 100  # 10m × 10m per pixel

        # Distance to corridor
        dist_m = distance_to_corridor(lat_center, lon_center, corridor_gdf)

        detection = {
            'id': f"ENC-{idx+1:04d}",
            'lat': round(lat_center, 6),
            'lon': round(lon_center, 6),
            'area_m2': round(area_m2, 1),
            'distance_m': round(dist_m, 1),
            'bbox_latlon': [
                [lat_tl, lon_tl],
                [lat_br, lon_br]
            ],
            'bbox_pixels': [px, py, pw, ph],
            'first_observed': observation_date,
            'confidence': _compute_confidence(area_m2, dist_m)
        }

        detections.append(detection)
        print(f"  [{detection['id']}] Area={area_m2:.0f}m2  Dist={dist_m:.0f}m  "
              f"Lat={lat_center:.5f}  Lon={lon_center:.5f}")

    print(f"[Extraction] Total detections: {len(detections)}")
    return detections


def _compute_confidence(area_m2: float, distance_m: float) -> str:
    """
    Heuristic confidence score based on detection size and proximity to corridor.
    Not a probabilistic model — serves as a visual indicator in the dashboard.
    """
    if area_m2 > 2000 and distance_m < 50:
        return 'HIGH'
    elif area_m2 > 500 and distance_m < 100:
        return 'MEDIUM'
    else:
        return 'LOW'


def detections_to_geojson(detections: list, output_path: str):
    """Save detections as GeoJSON for downstream use / audit trail."""
    import json
    from shapely.geometry import Point

    features = []
    for d in detections:
        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [d['lon'], d['lat']]
            },
            "properties": {k: v for k, v in d.items() if k not in ['bbox_latlon', 'bbox_pixels']}
        }
        features.append(feature)

    geojson = {
        "type": "FeatureCollection",
        "features": features
    }

    with open(output_path, 'w') as f:
        json.dump(geojson, f, indent=2)

    print(f"[Extraction] Saved {len(detections)} detections -> {output_path}")
