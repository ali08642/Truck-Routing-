"""Build a bounded grid from buffers around the returned route geometries."""

from dataclasses import dataclass
from math import cos, radians, sqrt

from .geo import distance_to_route_miles, simplify
from .sampling import LatLon

MILES_PER_DEGREE_LAT = 69.0
MAX_CELLS = 120
ROUTE_BUFFER_MILES = 35.0


@dataclass(frozen=True)
class Grid:
    cells: list[tuple[float, float]]  # (lat, lon) of each cell centre
    lat_step: float  # cell height in degrees
    lon_step: float  # cell width in degrees


def build_grid(
    routes: list[list[LatLon]],
    max_cells: int = MAX_CELLS,
    buffer_miles: float = ROUTE_BUFFER_MILES,
) -> Grid:
    points = [point for route in routes for point in route]
    if not routes or any(len(route) < 2 for route in routes) or max_cells < 4:
        raise ValueError("Heatmap grid needs routes with at least two points and four cells.")
    south_edge, north_edge = min(p[0] for p in points), max(p[0] for p in points)
    west_edge, east_edge = min(p[1] for p in points), max(p[1] for p in points)
    mid_lat = (south_edge + north_edge) / 2
    lat_pad = buffer_miles / MILES_PER_DEGREE_LAT
    lon_pad = buffer_miles / max(1.0, MILES_PER_DEGREE_LAT * cos(radians(mid_lat)))
    south = max(-85.0, south_edge - lat_pad)
    north = min(85.0, north_edge + lat_pad)
    west, east = west_edge - lon_pad, east_edge + lon_pad

    # Use the full fixed cell budget for a roughly square grid, then keep only
    # cells whose centers fall inside a buffer of at least one route.
    mid_lat = (south + north) / 2
    height_mi = (north - south) * MILES_PER_DEGREE_LAT
    width_mi = (east - west) * MILES_PER_DEGREE_LAT * cos(radians(mid_lat))
    n_lon = round(sqrt(max_cells * width_mi / height_mi))
    n_lon = max(2, min(max_cells // 2, n_lon))
    n_lat = max(2, max_cells // n_lon)  # integer division keeps n_lat * n_lon <= max_cells

    lat_step = (north - south) / n_lat
    lon_step = (east - west) / n_lon

    route_shapes = [simplify(route, 3.0) for route in routes]
    cell_diagonal_miles = sqrt((lat_step * MILES_PER_DEGREE_LAT) ** 2 + (lon_step * MILES_PER_DEGREE_LAT * cos(radians(mid_lat))) ** 2) / 2
    cells = []
    for row in range(n_lat):
        for column in range(n_lon):
            cell = (south + (row + 0.5) * lat_step, west + (column + 0.5) * lon_step)
            if min(distance_to_route_miles(cell, route) for route in route_shapes) <= buffer_miles + cell_diagonal_miles:
                cells.append(cell)
    if not cells:
        cells = [min(points, key=lambda point: distance_to_route_miles(point, route_shapes[0]))]
    return Grid(cells, lat_step, lon_step)
