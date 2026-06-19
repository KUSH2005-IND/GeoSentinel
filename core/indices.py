# core/indices.py
import numpy as np


def compute_ndbi(swir: np.ndarray, nir: np.ndarray) -> np.ndarray:
    """
    Normalized Difference Built-up Index.
    NDBI = (SWIR - NIR) / (SWIR + NIR)
    Range: [-1, 1]
    High NDBI (+) → built-up / impervious surfaces
    Low NDBI (-)  → vegetation / water
    """
    numerator = swir - nir
    denominator = swir + nir + 1e-8
    return np.clip(numerator / denominator, -1, 1)


def compute_ndvi(nir: np.ndarray, red: np.ndarray) -> np.ndarray:
    """
    Normalized Difference Vegetation Index.
    NDVI = (NIR - Red) / (NIR + Red)
    Used as a supplementary mask to exclude vegetation-dominated changes.
    """
    numerator = nir - red
    denominator = nir + red + 1e-8
    return np.clip(numerator / denominator, -1, 1)


def compute_change_score(ndbi_t1: np.ndarray, ndbi_t2: np.ndarray) -> np.ndarray:
    """
    Signed NDBI change: positive = new built-up, negative = demolition/vegetation gain.
    For encroachment detection we care about POSITIVE changes only.
    """
    return ndbi_t2 - ndbi_t1
