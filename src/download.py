"""
download.py
-----------
Download specific Sentinel-2 bands directly from CDSE S3 storage.

Uses s3fs to access individual JP2 band files without downloading
the entire product (~1 GB). Only the bands you need are fetched.

Sentinel-2 L2A 10m bands used in this kit:
    B02 — Blue
    B03 — Green
    B04 — Red
    B08 — NIR (Near-Infrared)
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from tqdm import tqdm


# Bands we care about for NDVI, NDWI, and false-color
BANDS_10M = ["B02", "B03", "B04", "B08"]

# S3 bucket that holds all Sentinel data on CDSE
EODATA_BUCKET = "eodata"


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------
def download_bands(
    product: dict,
    output_dir: str | Path,
    bands: list[str] = None,
    fs=None,
) -> dict[str, Path]:
    """
    Download selected bands from a Sentinel-2 L2A product via CDSE S3.

    Parameters
    ----------
    product : dict
        A product dict as returned by search.search_sentinel2().
        Must contain the 's3_path' key.
    output_dir : str or Path
        Local directory to save downloaded .jp2 files.
    bands : list of str, optional
        Band names to download. Defaults to ["B02","B03","B04","B08"].
    fs : s3fs.S3FileSystem, optional
        Authenticated filesystem. Build one with auth.get_s3_filesystem().

    Returns
    -------
    dict
        Mapping of band name → local file Path, e.g. {"B04": Path("...B04_10m.jp2")}

    Example
    -------
    >>> from src.auth import get_s3_filesystem
    >>> fs = get_s3_filesystem()
    >>> paths = download_bands(product=results[0], output_dir="./data", fs=fs)
    >>> paths["B08"]
    PosixPath('data/T37MBV_20240115T075141_B08_10m.jp2')
    """
    if bands is None:
        bands = BANDS_10M

    s3_path = product.get("s3_path")
    if not s3_path:
        raise ValueError("Product does not have an 's3_path'. Cannot use S3 download.")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Locate the R10m band directory inside the .SAFE structure
    band_dir = _find_band_directory(s3_path=s3_path, fs=fs)

    downloaded = {}
    for band in bands:
        remote_path, filename = _find_band_file(band_dir, band, fs)
        local_path = output_dir / filename

        if local_path.exists():
            print(f"  ✓ {band} already exists, skipping.")
            downloaded[band] = local_path
            continue

        print(f"  ↓ Downloading {band} ({filename}) ...")
        _stream_file(remote_path, local_path, fs)
        downloaded[band] = local_path
        print(f"  ✓ {band} saved → {local_path}")

    return downloaded


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------
def _find_band_directory(s3_path: str, fs) -> str:
    """
    Navigate the .SAFE product tree to find the R10m IMG_DATA directory.

    Sentinel-2 L2A structure:
      PRODUCT.SAFE/
        GRANULE/
          L2A_T{tile}_.../
            IMG_DATA/
              R10m/     ← we want this
              R20m/
              R60m/
    """
    # Strip leading slash and bucket prefix if present
    safe_path = s3_path.lstrip("/")
    if not safe_path.startswith(EODATA_BUCKET):
        safe_path = f"{EODATA_BUCKET}/{safe_path.lstrip('/')}"

    granule_dir = f"{safe_path}/GRANULE"
    granules = fs.ls(granule_dir)

    if not granules:
        raise FileNotFoundError(f"No granules found under {granule_dir}")

    # Take the first granule (single-tile products have exactly one)
    granule = granules[0]
    band_dir = f"{granule}/IMG_DATA/R10m"

    return band_dir


def _find_band_file(band_dir: str, band: str, fs) -> tuple[str, str]:
    """
    Find the exact file path for a given band in the R10m directory.
    Returns (remote_path, filename).
    """
    files = fs.ls(band_dir)
    pattern = re.compile(rf".*_{band}_10m\.jp2$", re.IGNORECASE)
    matches = [f for f in files if pattern.match(f)]

    if not matches:
        raise FileNotFoundError(
            f"Band {band} not found in {band_dir}.\nAvailable: {files}"
        )

    remote_path = matches[0]
    filename = os.path.basename(remote_path)
    return remote_path, filename


def _stream_file(remote_path: str, local_path: Path, fs) -> None:
    """Stream a file from S3 to disk with a progress bar."""
    info = fs.info(remote_path)
    total_bytes = info.get("size", 0)

    with fs.open(remote_path, "rb") as remote_file:
        with open(local_path, "wb") as local_file:
            with tqdm(
                total=total_bytes,
                unit="B",
                unit_scale=True,
                desc=local_path.name,
                leave=False,
            ) as pbar:
                chunk_size = 1024 * 1024  # 1 MB chunks
                while True:
                    chunk = remote_file.read(chunk_size)
                    if not chunk:
                        break
                    local_file.write(chunk)
                    pbar.update(len(chunk))
