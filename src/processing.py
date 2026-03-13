"""
processing.py
-------------
Load Sentinel-2 band files and compute spectral indices.

Indices computed:
    NDVI  — Normalized Difference Vegetation Index
            (NIR - Red) / (NIR + Red)  →  B08, B04

    NDWI  — Normalized Difference Water Index (Gao, 1996)
            (NIR - SWIR) — approximated here as:
            (Green - NIR) / (Green + NIR)  →  B03, B08

    False Color composite  →  B08 (R), B04 (G), B03 (B)
    True Color composite   →  B04 (R), B03 (G), B02 (B)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.enums import Resampling


# ------------------------------------------------------------------
# Band loading
# ------------------------------------------------------------------
def load_band(path: str | Path) -> tuple[np.ndarray, dict]:
    """
    Load a single Sentinel-2 JP2 band.

    Parameters
    ----------
    path : str or Path
        Path to the .jp2 band file.

    Returns
    -------
    array : np.ndarray, shape (height, width), dtype float32
        Reflectance values scaled to [0, 1] (raw values ÷ 10000).
    meta : dict
        Rasterio metadata for writing output files later.
    """
    with rasterio.open(path) as src:
        raw = src.read(1).astype(np.float32)
        meta = src.meta.copy()

    # Sentinel-2 L2A surface reflectance is stored as integer × 10000
    # Scale to [0, 1] for computation
    array = raw / 10_000.0

    # Clamp to valid reflectance range
    array = np.clip(array, 0.0, 1.0)

    meta.update({"dtype": "float32", "count": 1})
    return array, meta


def load_bands(band_paths: dict[str, Path]) -> tuple[dict[str, np.ndarray], dict]:
    """
    Load multiple bands at once.

    Parameters
    ----------
    band_paths : dict
        Mapping of band name → file path, e.g. {"B04": Path("...B04_10m.jp2")}

    Returns
    -------
    bands : dict
        Mapping of band name → float32 array.
    meta : dict
        Rasterio metadata from the first band (all 10m bands share the same grid).
    """
    bands = {}
    meta = None
    for band_name, path in band_paths.items():
        arr, m = load_band(path)
        bands[band_name] = arr
        if meta is None:
            meta = m

    return bands, meta


# ------------------------------------------------------------------
# Spectral indices
# ------------------------------------------------------------------
def compute_ndvi(bands: dict[str, np.ndarray]) -> np.ndarray:
    """
    Compute NDVI from B08 (NIR) and B04 (Red).

    NDVI = (NIR - Red) / (NIR + Red)

    Returns float32 array in range [-1, 1].
    NaN where both bands are zero (no-data areas).
    """
    nir = bands["B08"]
    red = bands["B04"]
    return _safe_normalized_difference(nir, red)


def compute_ndwi(bands: dict[str, np.ndarray]) -> np.ndarray:
    """
    Compute NDWI (McFeeters / Gao approximation) using B03 (Green) and B08 (NIR).

    NDWI = (Green - NIR) / (Green + NIR)

    Returns float32 array in range [-1, 1].
    Positive values → open water. Negative values → vegetation / soil.
    """
    green = bands["B03"]
    nir = bands["B08"]
    return _safe_normalized_difference(green, nir)


def make_false_color(bands: dict[str, np.ndarray]) -> np.ndarray:
    """
    Build a false-color composite: NIR → Red channel, Red → Green, Green → Blue.

    This is the classic vegetation false-color: healthy vegetation appears
    bright red. Water is dark blue-black.

    Returns uint8 array of shape (3, H, W), values 0–255.
    """
    r = bands["B08"]
    g = bands["B04"]
    b = bands["B03"]
    return _stack_rgb(r, g, b)


def make_true_color(bands: dict[str, np.ndarray]) -> np.ndarray:
    """
    Build a true-color composite: B04 (Red), B03 (Green), B02 (Blue).

    Applies a mild gamma correction so the image doesn't look too dark.
    Returns uint8 array of shape (3, H, W), values 0–255.
    """
    r = bands["B04"]
    g = bands["B03"]
    b = bands["B02"]
    return _stack_rgb(r, g, b, gamma=2.2)


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------
def _safe_normalized_difference(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """(a - b) / (a + b), safely handling division by zero."""
    denominator = a + b
    with np.errstate(invalid="ignore", divide="ignore"):
        result = np.where(denominator == 0, np.nan, (a - b) / denominator)
    return result.astype(np.float32)


def _stack_rgb(
    r: np.ndarray,
    g: np.ndarray,
    b: np.ndarray,
    gamma: float = 1.0,
    percentile_stretch: tuple = (2, 98),
) -> np.ndarray:
    """
    Stack three float arrays into a display-ready (3, H, W) uint8 image.

    Applies percentile stretch to enhance contrast, then optional gamma.
    """
    def stretch(arr):
        lo, hi = np.nanpercentile(arr, percentile_stretch)
        arr = np.clip((arr - lo) / (hi - lo + 1e-8), 0, 1)
        return arr

    r_s = stretch(r)
    g_s = stretch(g)
    b_s = stretch(b)

    if gamma != 1.0:
        r_s = np.power(r_s, 1.0 / gamma)
        g_s = np.power(g_s, 1.0 / gamma)
        b_s = np.power(b_s, 1.0 / gamma)

    rgb = np.stack([r_s, g_s, b_s], axis=0)
    return (rgb * 255).astype(np.uint8)
