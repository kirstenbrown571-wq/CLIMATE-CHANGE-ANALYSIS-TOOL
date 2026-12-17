"""Reference geography: county / country lookup and representative points."""
from functools import lru_cache
import geopandas as gpd
from acsis import config


@lru_cache(maxsize=1)
def counties() -> gpd.GeoDataFrame:
    gdf = gpd.read_file(config.REF_DIR / 'kenya_counties.geojson')
    if len(gdf) != 47:
        raise ValueError(f"Expected 47 counties, found {len(gdf)}")
    # representative_point is guaranteed to lie inside the polygon (centroid may not)
    pts = gdf.geometry.representative_point()
    gdf["lon"], gdf["lat"] = pts.x, pts.y
    return gdf.sort_values("county").reset_index(drop=True)


@lru_cache(maxsize=1)
def countries() -> gpd.GeoDataFrame:
    return gpd.read_file(config.REF_DIR / 'africa_countries.geojson')


def county_point(name: str) -> tuple[float, float]:
    row = counties().loc[counties()["county"] == name]
    if row.empty:
        raise KeyError(f"Unknown county: {name}")
    r = row.iloc[0]
    return float(r["lat"]), float(r["lon"])
