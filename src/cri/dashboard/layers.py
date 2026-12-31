"""Precomputed map layer for the dashboard: the 640 Census 2011 districts as one small GeoJSON.

The full district master is about 10 MB of polygons; the maps need a fraction of that.
`build` simplifies the districts as a coverage (shared borders stay shared, so no slivers
open between neighbours), rounds coordinates to about 10 m and keeps the id, name, state
and bounding box of each district. The dashboard reads the file once and caches it.

    python -m cri.dashboard.layers            # writes data/processed/dashboard_districts.geojson
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from cri import config

FILE = "dashboard_districts.geojson"
TOLERANCE_DEG = 0.02  # about 2 km: invisible at the zoom levels of a state or India map
DECIMALS = 4


def layer_path() -> Path:
    return config.path("processed") / FILE


def simplify(gdf, tolerance: float = TOLERANCE_DEG) -> dict:
    """GeoJSON FeatureCollection of the districts in `gdf` (district_id, name, state,
    geometry in EPSG:4326), simplified as one coverage."""
    import shapely

    geoms = shapely.coverage_simplify(np.asarray(gdf.geometry.array), tolerance)
    geoms = shapely.set_precision(geoms, 10 ** -DECIMALS)
    features = []
    for row, geom in zip(gdf.itertuples(index=False), geoms, strict=True):
        if geom is None or geom.is_empty:
            continue
        minx, miny, maxx, maxy = (round(v, DECIMALS) for v in geom.bounds)
        features.append({
            "type": "Feature",
            "id": int(row.district_id),
            "properties": {"district_id": int(row.district_id), "name": row.name,
                           "state": row.state, "bbox": [minx, miny, maxx, maxy]},
            "geometry": shapely.geometry.mapping(geom),
        })
    return {"type": "FeatureCollection", "features": features}


def build(out: Path | None = None, tolerance: float = TOLERANCE_DEG) -> Path:
    """Simplify the district master into the dashboard GeoJSON and return its path."""
    from cri.geo.districts import load_districts

    out = Path(out or layer_path())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(simplify(load_districts(), tolerance), separators=(",", ":")))
    return out


def sample_layer() -> dict:
    """The layer for the contract sample of the district master (toy squares), so the maps
    render on a clean checkout and in CI."""
    import geopandas as gpd
    import shapely

    from cri import contracts

    spec = contracts.get_table("C1", "district_master")
    df = contracts.read_table(contracts.REPO_ROOT / spec.sample, spec)
    geom = df.pop("geometry")
    geom = shapely.from_wkt(geom.astype(str)) if not hasattr(geom, "geom_type") else geom
    gdf = gpd.GeoDataFrame(df, geometry=list(geom), crs="EPSG:4326")
    return simplify(gdf, tolerance=0)


def load(path: Path | None = None) -> dict | None:
    """The precomputed layer, building it first if the district master is there."""
    path = Path(path or layer_path())
    if not path.exists():
        try:
            build(path)
        except Exception:  # no district geometry on this checkout (the sample run)
            return None
    return json.loads(path.read_text())


def bounds(geojson: dict, district_ids) -> tuple[float, float, float, float] | None:
    """Bounding box (minx, miny, maxx, maxy) around the given districts."""
    ids = {int(d) for d in district_ids}
    boxes = [f["properties"]["bbox"] for f in geojson["features"]
             if f["properties"]["district_id"] in ids]
    if not boxes:
        return None
    b = np.array(boxes)
    return float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 2].max()), float(b[:, 3].max())


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tolerance", type=float, default=TOLERANCE_DEG)
    a = p.parse_args(argv)
    out = build(tolerance=a.tolerance)
    print(f"{out} ({out.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
