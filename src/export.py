"""
export.py
---------
Save processed arrays as Cloud Optimized GeoTIFFs (COG).

COGs are standard GeoTIFFs with internal tiling and overviews.
They can be:
  - Opened directly in QGIS, ArcGIS, or any GIS tool
  - Served via HTTP range requests for web mapping (TiTiler, MapLibre)
  - Uploaded to cloud storage and queried without full download
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles


# ------------------------------------------------------------------
# Export a single-band index (NDVI / NDWI)
# ------------------------------------------------------------------
def export_index_as_cog(
    array: np.ndarray,
    meta: dict,
    output_path: str | Path,
    nodata: float = np.nan,
) -> Path:
    """
    Save a single-band float32 index array (NDVI / NDWI) as a COG.

    Parameters
    ----------
    array : np.ndarray, shape (H, W)
        Float32 index values.
    meta : dict
        Rasterio metadata from load_bands() — carries CRS and transform.
    output_path : str or Path
        Destination file path, e.g. "outputs/ndvi.tif".
    nodata : float
        No-data value. Default np.nan.

    Returns
    -------
    Path
        Path to the written COG file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = output_path.with_suffix(".tmp.tif")

    write_meta = meta.copy()
    write_meta.update(
        {
            "driver": "GTiff",
            "dtype": "float32",
            "count": 1,
            "nodata": nodata,
        }
    )

    # Write intermediate GeoTIFF
    with rasterio.open(tmp_path, "w", **write_meta) as dst:
        dst.write(array[np.newaxis, :, :])

    # Convert to COG
    cog_translate(
        input=str(tmp_path),
        output=str(output_path),
        profile=cog_profiles.get("deflate"),
        overview_resampling=Resampling.average,
        quiet=True,
    )

    tmp_path.unlink(missing_ok=True)

    print(f"COG saved {output_path} ({_file_size_mb(output_path):.1f} MB)")
    return output_path


# ------------------------------------------------------------------
# Export an RGB composite (False Color / True Color)
# ------------------------------------------------------------------
def export_rgb_as_cog(
    rgb_array: np.ndarray,
    meta: dict,
    output_path: str | Path,
) -> Path:
    """
    Save a 3-band uint8 RGB composite as a COG.

    Parameters
    ----------
    rgb_array : np.ndarray, shape (3, H, W)
        uint8 RGB image from make_false_color() or make_true_color().
    meta : dict
        Rasterio metadata from load_bands().
    output_path : str or Path

    Returns
    -------
    Path
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tmp_path = output_path.with_suffix(".tmp.tif")

    write_meta = meta.copy()
    write_meta.update(
        {
            "driver": "GTiff",
            "dtype": "uint8",
            "count": 3,
            "nodata": None,
        }
    )

    with rasterio.open(tmp_path, "w", **write_meta) as dst:
        dst.write(rgb_array)

    cog_translate(
        input=str(tmp_path),
        output=str(output_path),
        profile=cog_profiles.get("jpeg"),  # JPEG compression for RGB
        overview_resampling=Resampling.average,
        quiet=True,
    )

    tmp_path.unlink(missing_ok=True)

    print(f"COG saved {output_path} ({_file_size_mb(output_path):.1f} MB)")
    return output_path


# ------------------------------------------------------------------
# Helper
# ------------------------------------------------------------------
def _file_size_mb(path: Path) -> float:
    return path.stat().st_size / 1e6
