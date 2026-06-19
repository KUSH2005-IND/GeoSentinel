# core/gis_utils.py
import geopandas as gpd
import numpy as np
from pyproj import CRS
from shapely.geometry import shape
import rasterio
from rasterio.mask import mask as rio_mask
import json


# UTM Zone 44N covers most of North India (UP, Delhi, Bihar region)
# Change to 43N for Punjab/Rajasthan, 45N for Bengal/Assam
UTM_CRS = CRS.from_epsg(32644)
WGS84_CRS = CRS.from_epsg(4326)


def load_corridor(shapefile_path: str) -> gpd.GeoDataFrame:
    """Load railway or highway shapefile and validate geometry."""
    gdf = gpd.read_file(shapefile_path)
    print(f"[GIS] Loaded corridor: {len(gdf)} features, CRS={gdf.crs}")
    if gdf.crs is None:
        gdf = gdf.set_crs(WGS84_CRS)
        print("[GIS] Warning: No CRS found, assumed WGS84")
    return gdf


def create_buffer(corridor_gdf: gpd.GeoDataFrame, distance_m: float = 100) -> gpd.GeoDataFrame:
    """
    Create a monitoring buffer around the corridor.

    CRITICAL: Reproject to UTM before buffering so distance is in meters.
    Buffer in geographic (WGS84) coords gives degrees, not meters.
    """
    # Reproject to UTM for accurate metric buffering
    corridor_utm = corridor_gdf.to_crs(UTM_CRS)

    # Buffer all geometries and dissolve into single polygon
    buffered = corridor_utm.geometry.buffer(distance_m)
    dissolved = buffered.unary_union

    # Store as GeoDataFrame, reproject back to WGS84 for Folium/display
    buffer_utm = gpd.GeoDataFrame(geometry=[dissolved], crs=UTM_CRS)
    buffer_wgs84 = buffer_utm.to_crs(WGS84_CRS)

    print(f"[GIS] Buffer created: {distance_m}m around corridor")
    print(f"[GIS] Buffer area: {dissolved.area / 1e6:.2f} km2 (UTM)")
    return buffer_utm, buffer_wgs84


def get_buffer_bounds_wgs84(buffer_wgs84: gpd.GeoDataFrame):
    """Return (minx, miny, maxx, maxy) in WGS84 for map centering."""
    bounds = buffer_wgs84.total_bounds
    center_lat = (bounds[1] + bounds[3]) / 2
    center_lon = (bounds[0] + bounds[2]) / 2
    return bounds, center_lat, center_lon


def crop_raster_to_buffer(raster_path: str, buffer_wgs84: gpd.GeoDataFrame):
    """Crop a raster to the buffer polygon extent."""
    with rasterio.open(raster_path) as src:
        # Reproject buffer to match raster CRS if needed
        if buffer_wgs84.crs != src.crs:
            buffer_reproj = buffer_wgs84.to_crs(src.crs)
        else:
            buffer_reproj = buffer_wgs84

        geoms = [json.loads(buffer_reproj.to_json())['features'][0]['geometry']]
        out_image, out_transform = rio_mask(src, geoms, crop=True)
        out_meta = src.meta.copy()
        out_meta.update({
            "driver": "GTiff",
            "height": out_image.shape[1],
            "width": out_image.shape[2],
            "transform": out_transform
        })
    return out_image, out_transform, out_meta


def pixel_to_latlon(row, col, transform):
    """Convert pixel coordinates to (lat, lon) using raster affine transform."""
    x, y = rasterio.transform.xy(transform, row, col)
    return y, x  # lat, lon


def point_in_buffer(lat, lon, buffer_utm: gpd.GeoDataFrame) -> bool:
    """Check if a WGS84 point lies within the UTM buffer polygon."""
    from shapely.geometry import Point
    # Convert to UTM
    point_gdf = gpd.GeoDataFrame(
        geometry=[Point(lon, lat)],
        crs=WGS84_CRS
    ).to_crs(UTM_CRS)
    point_utm = point_gdf.geometry.iloc[0]
    return buffer_utm.geometry.iloc[0].contains(point_utm)


def distance_to_corridor(lat, lon, corridor_gdf: gpd.GeoDataFrame) -> float:
    """Return distance in meters from a WGS84 point to the nearest corridor segment."""
    from shapely.geometry import Point
    point_gdf = gpd.GeoDataFrame(
        geometry=[Point(lon, lat)],
        crs=WGS84_CRS
    ).to_crs(UTM_CRS)
    corridor_utm = corridor_gdf.to_crs(UTM_CRS)
    point_utm = point_gdf.geometry.iloc[0]
    distances = corridor_utm.geometry.distance(point_utm)
    return float(distances.min())
