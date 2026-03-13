"""
visualization.py
----------------
Clean, publication-ready visualizations for Sentinel-2 outputs.

Functions:
    plot_index()       — Single-band index with colorbar (NDVI / NDWI)
    plot_rgb()         — RGB composite display
    plot_comparison()  — Side-by-side comparison of two outputs
    show_on_map()      — Interactive Folium map with output overlay
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import rasterio
from rasterio.plot import reshape_as_image
import folium
from folium.raster_layers import ImageOverlay


# ------------------------------------------------------------------
# Index plot (NDVI / NDWI)
# ------------------------------------------------------------------
def plot_index(
    array: np.ndarray,
    title: str = "Index",
    cmap: str = "RdYlGn",
    vmin: float = -1.0,
    vmax: float = 1.0,
    figsize: tuple = (10, 8),
    save_path: Optional[str | Path] = None,
) -> None:
    """
    Display a single-band index array with a colorbar.

    Parameters
    ----------
    array : np.ndarray
        2D float array (e.g. NDVI output from compute_ndvi()).
    title : str
        Plot title.
    cmap : str
        Matplotlib colormap. 'RdYlGn' works well for NDVI.
        Use 'RdYlBu' for NDWI.
    vmin, vmax : float
        Color scale range.
    figsize : tuple
    save_path : str or Path, optional
        If provided, save the figure to disk (PNG).

    Example
    -------
    >>> plot_index(ndvi, title="NDVI — Nairobi, Jan 2024", cmap="RdYlGn")
    """
    fig, ax = plt.subplots(figsize=figsize)

    im = ax.imshow(array, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="none")

    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label(title, fontsize=12)

    ax.set_title(title, fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Pixel column")
    ax.set_ylabel("Pixel row")

    _add_stats_annotation(ax, array)
    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"  ✓ Figure saved → {save_path}")

    plt.show()


# ------------------------------------------------------------------
# RGB composite plot
# ------------------------------------------------------------------
def plot_rgb(
    rgb_array: np.ndarray,
    title: str = "RGB Composite",
    figsize: tuple = (10, 8),
    save_path: Optional[str | Path] = None,
) -> None:
    """
    Display a (3, H, W) uint8 RGB array.

    Parameters
    ----------
    rgb_array : np.ndarray, shape (3, H, W)
        Output from make_false_color() or make_true_color().
    title : str
    figsize : tuple
    save_path : str or Path, optional
    """
    # Rasterio convention is (bands, H, W); imshow needs (H, W, bands)
    img = np.transpose(rgb_array, (1, 2, 0))

    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(img, interpolation="none")
    ax.set_title(title, fontsize=14, fontweight="bold", pad=12)
    ax.axis("off")

    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"  ✓ Figure saved → {save_path}")

    plt.show()


# ------------------------------------------------------------------
# Side-by-side comparison
# ------------------------------------------------------------------
def plot_comparison(
    arrays: list[np.ndarray],
    titles: list[str],
    cmaps: list[str] = None,
    vranges: list[tuple] = None,
    figsize: tuple = (18, 6),
    save_path: Optional[str | Path] = None,
) -> None:
    """
    Plot multiple arrays side-by-side for quick visual comparison.

    Parameters
    ----------
    arrays : list of np.ndarray
        2D or (3,H,W) arrays to compare.
    titles : list of str
    cmaps : list of str, optional
        One colormap per array. Ignored for RGB (3,H,W) arrays.
    vranges : list of (vmin, vmax) tuples, optional
    figsize : tuple
    save_path : str or Path, optional

    Example
    -------
    >>> plot_comparison(
    ...     arrays=[ndvi, ndwi],
    ...     titles=["NDVI", "NDWI"],
    ...     cmaps=["RdYlGn", "RdYlBu"],
    ... )
    """
    n = len(arrays)
    cmaps = cmaps or ["viridis"] * n
    vranges = vranges or [(-1, 1)] * n

    fig, axes = plt.subplots(1, n, figsize=figsize)
    if n == 1:
        axes = [axes]

    for ax, arr, title, cmap, (vmin, vmax) in zip(
        axes, arrays, titles, cmaps, vranges
    ):
        if arr.ndim == 3 and arr.shape[0] == 3:
            # RGB array
            ax.imshow(np.transpose(arr, (1, 2, 0)), interpolation="none")
        else:
            im = ax.imshow(arr, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="none")
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        ax.set_title(title, fontsize=12, fontweight="bold")
        ax.axis("off")

    plt.suptitle("Sentinel-2 Analysis Results", fontsize=15, fontweight="bold", y=1.02)
    plt.tight_layout()

    if save_path:
        plt.savefig(save_path, dpi=150, bbox_inches="tight")
        print(f"  ✓ Figure saved → {save_path}")

    plt.show()


# ------------------------------------------------------------------
# Interactive Folium map
# ------------------------------------------------------------------
def show_on_map(
    tif_path: str | Path,
    cmap_name: str = "RdYlGn",
    vmin: float = -1.0,
    vmax: float = 1.0,
    opacity: float = 0.7,
    title: str = "Index",
) -> folium.Map:
    """
    Overlay a GeoTIFF on an interactive Folium map (OpenStreetMap basemap).

    Parameters
    ----------
    tif_path : str or Path
        Path to a GeoTIFF (e.g. outputs/ndvi.tif).
    cmap_name : str
        Matplotlib colormap to apply.
    vmin, vmax : float
        Value range for colormap.
    opacity : float
        Layer transparency 0–1.
    title : str
        Layer name in the layer control.

    Returns
    -------
    folium.Map
        Call display(m) in a notebook cell to render it.

    Example
    -------
    >>> m = show_on_map("outputs/ndvi.tif", title="NDVI")
    >>> display(m)
    """
    from matplotlib.cm import get_cmap

    tif_path = Path(tif_path)

    with rasterio.open(tif_path) as src:
        data = src.read(1)
        bounds = src.bounds
        crs = src.crs

    # Convert to WGS84 bounds for Folium
    from rasterio.warp import transform_bounds
    west, south, east, north = transform_bounds(crs, "EPSG:4326", *bounds)

    center_lat = (south + north) / 2
    center_lon = (west + east) / 2

    # Apply colormap to get RGBA PNG
    cmap = plt.get_cmap(cmap_name)
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax)
    rgba = cmap(norm(data))
    rgba[..., 3] = np.where(np.isnan(data), 0, opacity)

    import io
    from PIL import Image
    import base64

    img_pil = Image.fromarray((rgba * 255).astype(np.uint8))
    buffer = io.BytesIO()
    img_pil.save(buffer, format="PNG")
    img_b64 = base64.b64encode(buffer.getvalue()).decode()
    img_url = f"data:image/png;base64,{img_b64}"

    m = folium.Map(location=[center_lat, center_lon], zoom_start=11)

    ImageOverlay(
        image=img_url,
        bounds=[[south, west], [north, east]],
        opacity=1.0,
        name=title,
    ).add_to(m)

    folium.LayerControl().add_to(m)

    return m


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------
def _add_stats_annotation(ax, array: np.ndarray) -> None:
    """Add min/max/mean statistics as a text box on the plot."""
    valid = array[~np.isnan(array)]
    if valid.size == 0:
        return
    stats = (
        f"Min: {valid.min():.3f}\n"
        f"Max: {valid.max():.3f}\n"
        f"Mean: {valid.mean():.3f}"
    )
    ax.text(
        0.02, 0.02, stats,
        transform=ax.transAxes,
        fontsize=9,
        verticalalignment="bottom",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.7),
    )
