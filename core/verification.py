# core/verification.py
from core.gis_utils import point_in_buffer
import geopandas as gpd


def verify_encroachments(
    detections: list,
    buffer_utm: gpd.GeoDataFrame,
    max_distance_m: float = 150.0
) -> tuple:
    """
    Filter detections to only those inside the monitoring buffer.

    Two conditions must both be true:
        1. Centroid lies within the buffer polygon (spatial containment)
        2. Distance to corridor is within max_distance_m (redundant safety check)

    Returns:
        confirmed  : list of verified encroachments
        rejected   : list of detections outside buffer (for debug visibility)
    """
    confirmed = []
    rejected = []

    for det in detections:
        inside = point_in_buffer(det['lat'], det['lon'], buffer_utm)
        close_enough = det['distance_m'] <= max_distance_m

        if inside and close_enough:
            det['status'] = 'CONFIRMED'
            confirmed.append(det)
        else:
            det['status'] = 'OUTSIDE_BUFFER'
            det['rejection_reason'] = (
                'Outside polygon' if not inside
                else f"Distance {det['distance_m']:.0f}m > {max_distance_m}m"
            )
            rejected.append(det)

    print(f"[Verification] Confirmed: {len(confirmed)}, Rejected: {len(rejected)}")
    return confirmed, rejected
