# scripts/generate_demo_data.py
"""
Generate synthetic Sentinel-2 bands and a railway shapefile for demo purposes.
This allows the dashboard to run immediately without downloading real satellite data.

Usage:
    python scripts/generate_demo_data.py

Creates:
    data/t1/B04.tif, B08.tif, B11.tif  — Baseline epoch (synthetic)
    data/t2/B04.tif, B08.tif, B11.tif  — Monitoring epoch (with simulated encroachments)
    data/shapefiles/railway.shp         — Synthetic railway centerline (Delhi-Meerut corridor)
"""

import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.crs import CRS
import geopandas as gpd
from shapely.geometry import LineString
from pathlib import Path
import sys


def create_synthetic_raster(filepath, data, transform, crs):
    """Write a single-band GeoTIFF."""
    Path(filepath).parent.mkdir(parents=True, exist_ok=True)
    profile = {
        'driver': 'GTiff',
        'dtype': 'float32',
        'width': data.shape[1],
        'height': data.shape[0],
        'count': 1,
        'crs': crs,
        'transform': transform,
    }
    with rasterio.open(filepath, 'w', **profile) as dst:
        dst.write(data.astype(np.float32), 1)
    print(f"  [OK] Created: {filepath}  ({data.shape[1]}x{data.shape[0]})")


def generate_demo_data():
    print("=" * 60)
    print("GENERATING SYNTHETIC DEMO DATA")
    print("=" * 60)

    # ── AOI: Delhi-Meerut Expressway region ──
    # Approx bounding box (WGS84)
    west, south = 77.25, 28.60
    east, north = 77.45, 28.72

    # Image dimensions (at ~10m resolution, this is roughly 20km × 13km)
    width_10m = 200   # pixels
    height_10m = 120  # pixels
    width_20m = 100   # B11 at 20m
    height_20m = 60

    crs = CRS.from_epsg(4326)

    # Affine transforms
    transform_10m = from_bounds(west, south, east, north, width_10m, height_10m)
    transform_20m = from_bounds(west, south, east, north, width_20m, height_20m)

    np.random.seed(42)

    # ── Railway line (diagonal through AOI) ──
    # Simulates a railway running roughly SW to NE
    railway_coords = [
        (77.27, 28.62),
        (77.30, 28.64),
        (77.33, 28.66),
        (77.36, 28.67),
        (77.39, 28.69),
        (77.42, 28.70),
    ]

    # ── Generate T1 (baseline) bands ──
    print("\n[T1] Generating baseline epoch bands...")

    # Realistic-ish surface reflectance values (Sentinel-2 L2A scale: 0-10000)
    # Vegetation-dominated landscape
    base_red = np.random.normal(800, 200, (height_10m, width_10m)).clip(200, 2000)
    base_nir = np.random.normal(3000, 500, (height_10m, width_10m)).clip(1000, 5000)
    base_swir_20m = np.random.normal(1800, 300, (height_20m, width_20m)).clip(500, 3500)

    # Add spatial structure — simulate fields/vegetation patches
    for i in range(5):
        cx, cy = np.random.randint(20, width_10m - 20), np.random.randint(10, height_10m - 10)
        r = np.random.randint(8, 25)
        Y, X = np.ogrid[:height_10m, :width_10m]
        patch = ((X - cx) ** 2 + (Y - cy) ** 2) < r ** 2
        base_nir[patch] *= 1.3  # Vegetation has high NIR
        base_red[patch] *= 0.6  # Vegetation has low Red

    # Existing built-up areas (scattered)
    for i in range(3):
        cx, cy = np.random.randint(20, width_10m - 20), np.random.randint(10, height_10m - 10)
        r = np.random.randint(5, 12)
        Y, X = np.ogrid[:height_10m, :width_10m]
        patch = ((X - cx) ** 2 + (Y - cy) ** 2) < r ** 2
        base_swir_20m_upscaled = np.random.normal(2800, 200, (height_10m, width_10m))
        # Increase SWIR in built-up
        base_nir[patch] *= 0.7
        base_red[patch] *= 1.4

    create_synthetic_raster('data/t1/B04.tif', base_red, transform_10m, crs)
    create_synthetic_raster('data/t1/B08.tif', base_nir, transform_10m, crs)
    create_synthetic_raster('data/t1/B11.tif', base_swir_20m, transform_20m, crs)

    # ── Generate T2 (monitoring) bands ──
    print("\n[T2] Generating monitoring epoch bands (with simulated encroachments)...")

    # Start from T1 baseline + small random variation
    t2_red = base_red + np.random.normal(0, 50, base_red.shape)
    t2_nir = base_nir + np.random.normal(0, 100, base_nir.shape)
    t2_swir_20m = base_swir_20m + np.random.normal(0, 80, base_swir_20m.shape)

    # ── Simulate encroachments near the railway ──
    # These are new built-up areas: high SWIR, low NIR → positive NDBI change
    encroachment_specs_geo = [
        # (lon, lat, radius, description)
        (77.290, 28.6336, 6, "Small warehouse near station"),         # Inside buffer (~33m north)
        (77.315, 28.6496, 9, "Construction site alongside track"),  # Inside buffer (~44m south)
        (77.345, 28.6665, 5, "Informal settlement expansion"),      # Outside buffer (~166m north)
        (77.375, 28.6805, 7, "New commercial building"),             # Inside buffer (~55m north)
        (77.405, 28.6975, 4, "Minor structure (near boundary)"),     # Outside buffer (~270m north)
    ]

    print("  Injecting encroachment signatures:")
    for lon, lat, radius, desc in encroachment_specs_geo:
        # Convert lon, lat to pixel coords using rasterio's rowcol
        cy, cx = rasterio.transform.rowcol(transform_10m, lon, lat)
        
        # Ensure they are within bounds
        cy = np.clip(cy, 0, height_10m - 1)
        cx = np.clip(cx, 0, width_10m - 1)

        Y, X = np.ogrid[:height_10m, :width_10m]
        patch = ((X - cx) ** 2 + (Y - cy) ** 2) < radius ** 2

        # Built-up signature: increase SWIR significantly, decrease NIR
        t2_nir[patch] *= 0.2    # Reduced vegetation NIR
        t2_red[patch] *= 2.2    # Higher red reflectance (bare soil/concrete)

        # Also adjust SWIR at 20m resolution
        cy_20, cx_20 = rasterio.transform.rowcol(transform_20m, lon, lat)
        cy_20 = np.clip(cy_20, 0, height_20m - 1)
        cx_20 = np.clip(cx_20, 0, width_20m - 1)
        
        r_20 = max(2, radius // 2)
        Y20, X20 = np.ogrid[:height_20m, :width_20m]
        patch_20 = ((X20 - cx_20) ** 2 + (Y20 - cy_20) ** 2) < r_20 ** 2
        t2_swir_20m[patch_20] *= 1.8  # Higher SWIR for built-up

        pixel_count = int(patch.sum())
        area_m2 = pixel_count * 100
        print(f"    - {desc}: ~{area_m2}m2 at pixel ({cx},{cy}), geo ({lon:.4f},{lat:.4f})")

    t2_red = t2_red.clip(200, 4000)
    t2_nir = t2_nir.clip(500, 5000)
    t2_swir_20m = t2_swir_20m.clip(500, 5000)

    create_synthetic_raster('data/t2/B04.tif', t2_red, transform_10m, crs)
    create_synthetic_raster('data/t2/B08.tif', t2_nir, transform_10m, crs)
    create_synthetic_raster('data/t2/B11.tif', t2_swir_20m, transform_20m, crs)

    # ── Generate Railway Shapefile ──
    print("\n[Shapefile] Generating railway centerline...")

    line = LineString(railway_coords)
    gdf = gpd.GeoDataFrame(
        {'name': ['Delhi-Meerut Railway'], 'type': ['rail']},
        geometry=[line],
        crs='EPSG:4326'
    )

    shp_dir = Path('data/shapefiles')
    shp_dir.mkdir(parents=True, exist_ok=True)
    gdf.to_file(str(shp_dir / 'railway.shp'))
    print(f"  [OK] Created: data/shapefiles/railway.shp")
    print(f"  [OK] Railway length: {line.length:.4f} deg (~{line.length * 111:.1f} km approx)")

    # ── Create outputs dir ──
    Path('outputs').mkdir(exist_ok=True)

    print("\n" + "=" * 60)
    print("DEMO DATA GENERATION COMPLETE")
    print("=" * 60)
    print("\nNext steps:")
    print("  1. python run_pipeline.py")
    print("  2. streamlit run app.py")
    print("=" * 60)


if __name__ == '__main__':
    generate_demo_data()
