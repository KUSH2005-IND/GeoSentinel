# core/preprocessing.py
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject, Resampling as WarpResampling
import cv2
from pathlib import Path


def load_band(tif_path: str) -> tuple:
    """
    Load a single Sentinel-2 band GeoTIFF.
    Returns (array float32, transform, crs, meta).
    """
    with rasterio.open(tif_path) as src:
        data = src.read(1).astype(np.float32)
        transform = src.transform
        crs = src.crs
        meta = src.meta.copy()
    return data, transform, crs, meta


def upsample_band(band_array, src_transform, src_crs, target_shape, target_transform):
    """
    Upsample a band (e.g., B11 at 20m) to match a higher-resolution band (e.g., B08 at 10m).
    Uses bilinear interpolation.
    """
    destination = np.zeros(target_shape, dtype=np.float32)
    reproject(
        source=band_array,
        destination=destination,
        src_transform=src_transform,
        src_crs=src_crs,
        dst_transform=target_transform,
        dst_crs=src_crs,
        resampling=WarpResampling.bilinear
    )
    return destination


def normalize_band(band: np.ndarray, percentile_low=2, percentile_high=98) -> np.ndarray:
    """
    Percentile-based normalization to [0, 1].
    More robust than min-max for satellite imagery with outliers.
    """
    p_low = np.percentile(band[band > 0], percentile_low)
    p_high = np.percentile(band[band > 0], percentile_high)
    normalized = np.clip((band - p_low) / (p_high - p_low + 1e-8), 0, 1)
    return normalized


def align_images(band_t1, transform_t1, crs_t1, band_t2, transform_t2, crs_t2):
    """
    Align T2 band to T1 spatial grid using reprojection.
    Ensures pixel-to-pixel correspondence for change detection.
    """
    target_shape = band_t1.shape
    aligned_t2 = np.zeros(target_shape, dtype=np.float32)
    reproject(
        source=band_t2,
        destination=aligned_t2,
        src_transform=transform_t2,
        src_crs=crs_t2,
        dst_transform=transform_t1,
        dst_crs=crs_t1,
        resampling=WarpResampling.bilinear
    )
    return aligned_t2


def load_sentinel2_epoch(data_dir: str) -> dict:
    """
    Load all required Sentinel-2 bands for one epoch (T1 or T2).
    Handles the 20m→10m upsampling for B11.

    Expected files in data_dir:
        B04.tif  — Red (10m)
        B08.tif  — NIR (10m)
        B11.tif  — SWIR1 (20m) — will be upsampled to 10m

    Returns dict with keys: red, nir, swir, transform, crs, meta
    """
    base = Path(data_dir)

    red, t_10m, crs, meta = load_band(str(base / 'B04.tif'))
    nir, _, _, _ = load_band(str(base / 'B08.tif'))
    swir_20m, t_20m, crs_20m, _ = load_band(str(base / 'B11.tif'))

    # Upsample SWIR from 20m to 10m grid
    swir = upsample_band(swir_20m, t_20m, crs_20m, red.shape, t_10m)

    print(f"[Preprocessing] Loaded epoch from {data_dir}")
    print(f"  Shape: {red.shape}, Transform: {t_10m}")

    return {
        'red': red,
        'nir': nir,
        'swir': swir,
        'transform': t_10m,
        'crs': crs,
        'meta': meta
    }


def preprocess_epoch_pair(t1_dir: str, t2_dir: str) -> tuple:
    """
    Full preprocessing pipeline for an image pair.
    Returns aligned, normalized band dicts for T1 and T2.
    """
    ep1 = load_sentinel2_epoch(t1_dir)
    ep2 = load_sentinel2_epoch(t2_dir)

    # Align T2 to T1 spatial grid
    for band_key in ['red', 'nir', 'swir']:
        ep2[band_key] = align_images(
            ep1[band_key], ep1['transform'], ep1['crs'],
            ep2[band_key], ep2['transform'], ep2['crs']
        )
    ep2['transform'] = ep1['transform']
    ep2['crs'] = ep1['crs']

    print("[Preprocessing] Alignment complete. Both epochs on same grid.")
    return ep1, ep2
