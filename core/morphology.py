# core/morphology.py
import numpy as np
import cv2


def clean_detection_mask(
    binary_mask: np.ndarray,
    min_area_pixels: int = 5,
    open_iterations: int = 2,
    close_iterations: int = 2
) -> np.ndarray:
    """
    Remove noise from binary change mask using morphological operations.

    Pipeline:
        1. Erosion+Dilation (OPEN)  → removes isolated small pixels / salt noise
        2. Dilation+Erosion (CLOSE) → fills small holes inside detected regions
        3. Area filter              → drops components below minimum size

    Parameters:
        binary_mask      : uint8 mask from detection (0 or 1)
        min_area_pixels  : drop components smaller than this
                           At Sentinel-2 10m/pixel: 5px = 500m², 15px = 1500m²
        open_iterations  : morphological opening strength
        close_iterations : morphological closing strength
    """
    # Scale to 0/255 for OpenCV
    mask_255 = (binary_mask * 255).astype(np.uint8)

    kernel_3 = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    kernel_5 = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))

    # Step 1: Remove isolated noise pixels
    opened = cv2.morphologyEx(
        mask_255,
        cv2.MORPH_OPEN,
        kernel_3,
        iterations=open_iterations
    )

    # Step 2: Fill small holes within detected regions
    closed = cv2.morphologyEx(
        opened,
        cv2.MORPH_CLOSE,
        kernel_5,
        iterations=close_iterations
    )

    # Step 3: Area filter — drop undersized components
    contours, _ = cv2.findContours(
        closed,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    filtered = np.zeros_like(closed)
    kept = 0
    for cnt in contours:
        if cv2.contourArea(cnt) >= min_area_pixels:
            cv2.drawContours(filtered, [cnt], -1, 255, -1)
            kept += 1

    print(f"[Morphology] Contours found: {len(contours)}, kept after area filter: {kept}")

    # Return as binary (0/1)
    return (filtered > 0).astype(np.uint8)
