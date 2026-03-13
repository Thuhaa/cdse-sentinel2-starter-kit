"""
search.py
---------
Search for Sentinel-2 L2A products using the CDSE OData catalogue API.
"""

from __future__ import annotations

import requests
from datetime import date
from typing import Any

ODATA_BASE = "https://catalogue.dataspace.copernicus.eu/odata/v1"


# ------------------------------------------------------------------
# Main search function
# ------------------------------------------------------------------
def search_sentinel2(
    bbox: tuple[float, float, float, float],
    start_date: str,
    end_date: str,
    max_cloud_cover: float = 20.0,
    max_results: int = 10,
    token: str = None,
) -> list[dict[str, Any]]:
    """
    Search for Sentinel-2 L2A products within a bounding box and date range.

    Parameters
    ----------
    bbox : tuple
        (west, south, east, north) in EPSG:4326 decimal degrees.
        Example: (36.70, -1.35, 37.10, -1.15) — Nairobi area
    start_date : str
        ISO format date string: "YYYY-MM-DD"
    end_date : str
        ISO format date string: "YYYY-MM-DD"
    max_cloud_cover : float
        Maximum acceptable cloud cover percentage (0–100). Default 20.
    max_results : int
        Maximum number of products to return. Default 10.
    token : str, optional
        OAuth2 access token. Public catalogue access works without a token,
        but providing one increases rate limits.

    Returns
    -------
    list of dict
        Each dict contains product metadata: Name, Id, S3Path, CloudCover, etc.

    Example
    -------
    >>> results = search_sentinel2(
    ...     bbox=(36.70, -1.35, 37.10, -1.15),
    ...     start_date="2024-01-01",
    ...     end_date="2024-03-01",
    ...     max_cloud_cover=15,
    ... )
    >>> print(results[0]["Name"])
    """
    west, south, east, north = bbox

    # Build OData filter string
    aoi_wkt = f"POLYGON(({west} {south},{east} {south},{east} {north},{west} {north},{west} {south}))"

    filters = [
        "Collection/Name eq 'SENTINEL-2'",
        "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' and att/OData.CSC.StringAttribute/Value eq 'S2MSI2A')",
        f"OData.CSC.Intersects(area=geography'SRID=4326;{aoi_wkt}')",
        f"ContentDate/Start gt {start_date}T00:00:00.000Z",
        f"ContentDate/Start lt {end_date}T23:59:59.000Z",
        f"Attributes/OData.CSC.DoubleAttribute/any(att:att/Name eq 'cloudCover' and att/OData.CSC.DoubleAttribute/Value lt {max_cloud_cover})",
    ]

    params = {
        "$filter": " and ".join(filters),
        "$orderby": "ContentDate/Start desc",
        "$top": max_results,
        "$expand": "Attributes",
    }

    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    response = requests.get(
        f"{ODATA_BASE}/Products",
        params=params,
        headers=headers,
        timeout=30,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Search failed [{response.status_code}]: {response.text}"
        )

    data = response.json()
    products = data.get("value", [])

    # Parse into clean dicts
    return [_parse_product(p) for p in products]


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------
def _parse_product(raw: dict) -> dict:
    """Extract the most useful fields from a raw OData product entry."""
    attrs = {a["Name"]: a.get("Value") for a in raw.get("Attributes", [])}

    return {
        "id": raw.get("Id"),
        "name": raw.get("Name"),
        "s3_path": raw.get("S3Path"),
        "size_mb": round(raw.get("ContentLength", 0) / 1e6, 1),
        "sensing_date": raw.get("ContentDate", {}).get("Start"),
        "cloud_cover": attrs.get("cloudCover"),
        "tile_id": _extract_tile(raw.get("Name", "")),
        "platform": attrs.get("platformShortName"),
    }


def _extract_tile(product_name: str) -> str:
    """Extract MGRS tile ID from product name, e.g. T37MBV."""
    parts = product_name.split("_")
    for part in parts:
        if part.startswith("T") and len(part) == 6:
            return part
    return "UNKNOWN"


def print_results(products: list[dict]) -> None:
    """Pretty-print search results in the notebook."""
    if not products:
        print("No products found. Try relaxing your filters.")
        return

    print(f"Found {len(products)} product(s):\n")
    print(f"{'#':<4} {'Name':<65} {'Date':<25} {'Cloud%':<10} {'Size (MB)'}")
    print("-" * 115)
    for i, p in enumerate(products, 1):
        name = p["name"] or "N/A"
        date_str = (p["sensing_date"] or "")[:19]
        cloud = f"{p['cloud_cover']:.1f}" if p["cloud_cover"] is not None else "N/A"
        size = p["size_mb"]
        print(f"{i:<4} {name:<65} {date_str:<25} {cloud:<10} {size}")
