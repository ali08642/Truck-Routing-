from routing_core.heatmap import MAX_CELLS, ROUTE_BUFFER_MILES, build_grid
from routing_core.geo import distance_to_route_miles
from routing_core.sampling import haversine_miles


def test_cell_count_is_capped_for_trip_shapes():
    routes = [
        [[33.75, -84.39], [37.0, -86.0], [41.88, -87.63]],
        [[34.05, -118.24], [37.5, -100.0], [40.71, -74.0]],
        [[32.78, -96.8], [32.78, -96.8]],
        [[32.0, -100.0], [32.0, -90.0]],
        [[30.0, -95.0], [45.0, -95.0]],
    ]
    for route in routes:
        grid = build_grid([route])
        assert 4 <= len(grid.cells) <= MAX_CELLS


def test_grid_cells_are_inside_route_buffer():
    routes = [
        [[33.75, -84.39], [37.0, -86.0], [41.88, -87.63]],
        [[33.75, -84.39], [36.0, -89.0], [41.88, -87.63]],
    ]
    grid = build_grid(routes)
    half_diagonal = ((grid.lat_step * 69) ** 2 + (grid.lon_step * 55) ** 2) ** 0.5 / 2
    assert all(
        min(distance_to_route_miles(cell, route) for route in routes)
        <= ROUTE_BUFFER_MILES + half_diagonal
        for cell in grid.cells
    )
    assert all(
        min(haversine_miles(endpoint, cell) for cell in grid.cells)
        <= ROUTE_BUFFER_MILES + half_diagonal
        for route in routes
        for endpoint in [route[0], route[-1]]
    )


def test_cells_are_roughly_square_in_miles():
    grid = build_grid([[[33.75, -84.39], [41.88, -87.63]]])
    from math import cos, radians

    height = grid.lat_step * 69.0
    width = grid.lon_step * 69.0 * cos(radians(37.8))
    assert 0.5 < width / height < 2.0


def test_steps_are_positive():
    grid = build_grid([[[32.78, -96.8], [32.78, -96.8]]])
    assert grid.lat_step > 0 and grid.lon_step > 0
