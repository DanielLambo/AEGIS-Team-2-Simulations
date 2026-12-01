"""Sprint 3 design: how Navigation represents the ground.

Interfaces carry latitude and longitude. Inside Navigation everything is metres
east and north of one datum, laid over an occupancy grid. The grid starts from a
prior map and gains obstacles as the obstacle-information source reports them.
"""
import math

from .config import CELL_M, DATUM, INFLATE_M


class Geo:
    """Latitude/longitude at the interfaces, local metres inside."""

    def __init__(self, lat0=DATUM[0], lon0=DATUM[1]):
        self.lat0, self.lon0 = lat0, lon0
        self.m_per_deg_lat = 111_132.0
        self.m_per_deg_lon = 111_320.0 * math.cos(math.radians(lat0))

    def to_local(self, lat, lon):
        return ((lon - self.lon0) * self.m_per_deg_lon,
                (lat - self.lat0) * self.m_per_deg_lat)

    def to_latlon(self, x, y):
        return (round(self.lat0 + y / self.m_per_deg_lat, 6),
                round(self.lon0 + x / self.m_per_deg_lon, 6))


def _point_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


# Ground features are one of three shapes, all in metres:
#   ("box", centre_x, centre_y, length, width, angle_deg)   buildings, bridge decks
#   ("discs", [(x, y, radius), ...])                        tree stands, ponds
#   ("band", [(x, y), ...], half_width)                     a creek along a centreline
def inside_shape(shape, x, y):
    kind = shape[0]
    if kind == "box":
        _, cx, cy, length, width, angle = shape
        cos_a, sin_a = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        along = (x - cx) * cos_a + (y - cy) * sin_a
        across = -(x - cx) * sin_a + (y - cy) * cos_a
        return abs(along) <= length / 2 and abs(across) <= width / 2
    if kind == "discs":
        return any(math.hypot(x - a, y - b) <= r for a, b, r in shape[1])
    points, half = shape[1], shape[2]
    return any(_point_segment(x, y, *a, *b) <= half for a, b in zip(points, points[1:]))


def shape_bounds(shape):
    kind = shape[0]
    if kind == "box":
        reach = math.hypot(shape[3], shape[4]) / 2
        return shape[1] - reach, shape[2] - reach, shape[1] + reach, shape[2] + reach
    if kind == "discs":
        return (min(a - r for a, _, r in shape[1]), min(b - r for _, b, r in shape[1]),
                max(a + r for a, _, r in shape[1]), max(b + r for _, b, r in shape[1]))
    xs, ys, half = [p[0] for p in shape[1]], [p[1] for p in shape[1]], shape[2]
    return min(xs) - half, min(ys) - half, max(xs) + half, max(ys) + half


def shape_gap(shape, x, y):
    """Rough distance from a point to a feature, for the obstacle source's range check."""
    x0, y0, x1, y1 = shape_bounds(shape)
    reach = math.hypot(x1 - x0, y1 - y0) / 2
    return math.hypot(x - (x0 + x1) / 2, y - (y0 + y1) / 2) - reach


class GridMap:
    """Occupancy grid over the allowed operating area.

    hard[y][x]    a real obstacle, or ground outside the allowed area
    blocked[y][x] hard, or closer than INFLATE_M to something hard
    """

    def __init__(self, width_m, height_m, area, cell_m=CELL_M, inflate_m=INFLATE_M):
        self.cell_m, self.inflate_m, self.area = cell_m, inflate_m, list(area)
        self.nx, self.ny = int(width_m / cell_m), int(height_m / cell_m)
        self.obstacles = []
        self.version = 0     # bumps whenever the map changes
        self.hard = [[False] * self.nx for _ in range(self.ny)]
        self.blocked = [[False] * self.nx for _ in range(self.ny)]
        reach = int(math.ceil(inflate_m / cell_m))      # clearance band, in cells
        self.halo = [(dx, dy) for dx in range(-reach, reach + 1)
                     for dy in range(-reach, reach + 1)
                     if math.hypot(dx, dy) * cell_m <= inflate_m + 1e-9]
        for cy in range(self.ny):
            for cx in range(self.nx):
                x, y = self.centre((cx, cy))
                inside = self.inside_area(x, y)
                self.hard[cy][cx] = not inside
                self.blocked[cy][cx] = (not inside
                                        or self.boundary_distance(x, y) < inflate_m)

    # -- geometry ------------------------------------------------------------
    def cell(self, x, y):
        return (min(self.nx - 1, max(0, int(x / self.cell_m))),
                min(self.ny - 1, max(0, int(y / self.cell_m))))

    def centre(self, c):
        return ((c[0] + 0.5) * self.cell_m, (c[1] + 0.5) * self.cell_m)

    def inside_area(self, x, y):
        inside, pts = False, self.area
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
                inside = not inside
        return inside

    def boundary_distance(self, x, y):
        pts = self.area
        return min(_point_segment(x, y, ax, ay, bx, by)
                   for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]))

    # -- obstacles -----------------------------------------------------------
    def add_obstacle(self, name, shape, keep_clear=()):
        """Mark a feature as hard ground and put the clearance band around it.

        keep_clear lists shapes the feature does not cover: the creek runs under
        the bridge deck and through the ford, so those stay drivable.
        """
        if any(o["name"] == name for o in self.obstacles):
            return
        self.obstacles.append({"name": name, "shape": shape})
        self.version += 1
        x0, y0, x1, y1 = shape_bounds(shape)
        cx0, cy0 = self.cell(x0, y0)
        cx1, cy1 = self.cell(x1, y1)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                x, y = self.centre((cx, cy))
                if not inside_shape(shape, x, y) or any(inside_shape(k, x, y) for k in keep_clear):
                    continue
                self.hard[cy][cx] = True
                for dx, dy in self.halo:
                    if 0 <= cx + dx < self.nx and 0 <= cy + dy < self.ny:
                        self.blocked[cy + dy][cx + dx] = True

    def open_lane(self, lane):
        """A marked crossing lane is drivable right up to its edges (no clearance band)."""
        x0, y0, x1, y1 = shape_bounds(lane)
        cx0, cy0 = self.cell(x0, y0)
        cx1, cy1 = self.cell(x1, y1)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                if inside_shape(lane, *self.centre((cx, cy))) and not self.hard[cy][cx]:
                    self.blocked[cy][cx] = False

    # -- queries the planner and follower use ---------------------------------
    def is_free(self, c):
        return (0 <= c[0] < self.nx and 0 <= c[1] < self.ny
                and not self.blocked[c[1]][c[0]])

    def line_free(self, a, b):
        """True when the straight segment a to b stays on free cells."""
        steps = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (self.cell_m / 2)))
        for i in range(steps + 1):
            t = i / steps
            if not self.is_free(self.cell(a[0] + t * (b[0] - a[0]),
                                          a[1] + t * (b[1] - a[1]))):
                return False
        return True

    def nearest_free(self, c, reach=6):
        """Closest free cell, for a vehicle resting inside a clearance band."""
        if self.is_free(c):
            return c
        ring = [(c[0] + dx, c[1] + dy) for r in range(1, reach + 1)
                for dx in range(-r, r + 1) for dy in range(-r, r + 1)
                if max(abs(dx), abs(dy)) == r]
        free = [n for n in ring if self.is_free(n)]
        return min(free, key=lambda n: (n[0] - c[0]) ** 2 + (n[1] - c[1]) ** 2,
                   default=None)


# ---- The demonstration site --------------------------------------------------
# A synthetic 600 m x 400 m range anchored at a Huntsville, Alabama datum.
# A creek winds through it from south to north. The north bridge is the primary
# crossing and the south ford is the alternate. Shapes are invented, not surveyed.
def creek_x(y):
    """Where the creek's centreline is at northing y."""
    return 299.0 + 9.0 * math.sin((y - 40.0) / 52.0) + 4.0 * math.sin(y / 21.0 + 0.6)


BRIDGE_Y, FORD_Y = 312.0, 82.0
SITE = {
    "name": "AO HSV-2",
    "size": (600.0, 400.0),
    "area": [(20, 20), (580, 20), (580, 290), (505, 380), (20, 380)],
    "start": (60.0, 200.0, 0.0),
    "sites": {"Supply Point Alpha": (530.0, 255.0),
              "Supply Point Bravo": (575.0, 82.0)},
    "creek": ("band", [(round(creek_x(y), 1), float(y)) for y in range(-10, 411, 10)], 7.0),
    # deck = the surface that is not water; lane = the part Navigation may drive on
    "crossings": [
        {"name": "North bridge", "deck": ("box", round(creek_x(BRIDGE_Y), 1), BRIDGE_Y, 36, 12, 0),
         "lane": ("box", round(creek_x(BRIDGE_Y), 1), BRIDGE_Y, 36, 8, 0)},
        {"name": "South ford", "deck": ("box", round(creek_x(FORD_Y), 1), FORD_Y, 36, 16, 0),
         "lane": ("box", round(creek_x(FORD_Y), 1), FORD_Y, 36, 10, 0)},
    ],
    "obstacles": [
        ("Motor pool", ("box", 158, 180, 74, 50, 82)),
        ("Storage yard", ("box", 208, 272, 56, 32, -14)),
        ("Compound", ("box", 415, 210, 66, 54, 6)),
        ("Tree line", ("discs", [(364, 266, 12), (381, 274, 13), (398, 267, 12), (413, 273, 11),
                                 (373, 257, 9), (405, 282, 9)])),
        ("Pond", ("discs", [(447, 72, 25), (466, 63, 20), (436, 57, 17)])),
        ("Oak stand", ("discs", [(108, 304, 10), (120, 314, 8), (99, 316, 7)])),
        ("Thicket", ("discs", [(243, 52, 11), (256, 61, 8)])),
        ("Pines", ("discs", [(92, 92, 10), (104, 84, 7)])),
        ("Cedars", ("discs", [(516, 168, 9), (526, 176, 7)])),
        ("Scrub", ("discs", [(468, 322, 9), (458, 330, 7)])),
    ],
    # Things that can happen during a scenario; Navigation does not know them
    # until its obstacle source sees them or a prior report adds them.
    "hazards": {
        "bridge": ("North bridge blocked", ("box", round(creek_x(BRIDGE_Y), 1), BRIDGE_Y, 30, 16, 0)),
        "ford": ("South ford flooded", ("discs", [(round(creek_x(FORD_Y), 1), FORD_Y, 16)])),
    },
}


def lay_out_site(grid):
    """Put the prior map onto a grid: the creek with its crossings, then everything else."""
    decks = [c["deck"] for c in SITE["crossings"]]
    grid.add_obstacle("Creek", SITE["creek"], keep_clear=decks)
    for crossing in SITE["crossings"]:
        grid.open_lane(crossing["lane"])
    for name, shape in SITE["obstacles"]:
        grid.add_obstacle(name, shape)
    return grid


def build_site():
    """The prior map Navigation starts every mission with."""
    return Geo(), lay_out_site(GridMap(*SITE["size"], SITE["area"]))


def site_latlon(name):
    """Destination names from Team 1 resolve to coordinates here (IF-T1)."""
    xy = SITE["sites"].get(name)
    return Geo().to_latlon(*xy) if xy else None
