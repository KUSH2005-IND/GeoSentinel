# core/detection.py
import numpy as np
from core.indices import compute_ndbi, compute_ndvi, compute_change_score


def run_change_detection(
    ep1: dict,
    ep2: dict,
    ndbi_threshold: float = 0.15,
    ndvi_mask_threshold: float = 0.4
) -> dict:
    """
    Full change detection pipeline.

    Parameters:
        ep1              : Preprocessed T1 band dict
        ep2              : Preprocessed T2 band dict
        ndbi_threshold   : Minimum ΔNDBI to flag as change (tune via Streamlit slider)
        ndvi_mask_threshold : NDVI above this in T2 → exclude as vegetation, not structure

    Returns:
        dict with raw_change, binary_mask, ndbi_t1, ndbi_t2, metadata
    """
    # --- Compute indices ---
    ndbi_t1 = compute_ndbi(ep1['swir'], ep1['nir'])
    ndbi_t2 = compute_ndbi(ep2['swir'], ep2['nir'])
    ndvi_t2 = compute_ndvi(ep2['nir'], ep2['red'])

    # --- Change score ---
    delta = compute_change_score(ndbi_t1, ndbi_t2)

    # --- Threshold: only positive NDBI increase = new built-up ---
    raw_mask = (delta > ndbi_threshold).astype(np.uint8)

    # --- Vegetation exclusion mask ---
    # If T2 has high NDVI, the change is likely seasonal vegetation, not construction
    vegetation_mask = (ndvi_t2 > ndvi_mask_threshold).astype(np.uint8)
    final_mask = raw_mask & (~vegetation_mask.astype(bool)).astype(np.uint8)

    # Diagnostic stats
    changed_pixels = int(final_mask.sum())
    changed_area_m2 = changed_pixels * 10 * 10  # Sentinel-2 at 10m/pixel
    print(f"[Detection] Changed pixels: {changed_pixels} ({changed_area_m2:,} m2)")

    return {
        'raw_change': delta,
        'binary_mask': final_mask,
        'ndbi_t1': ndbi_t1,
        'ndbi_t2': ndbi_t2,
        'ndvi_t2': ndvi_t2,
        'threshold_used': ndbi_threshold,
        'transform': ep1['transform'],
        'crs': ep1['crs']
    }
