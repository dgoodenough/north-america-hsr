"""Small geometry helpers: great-circle distance and points along a great circle."""
import math

R_KM = 6371.0


def km(a, b):
    """Great-circle km between (lat, lon) points."""
    (la1, lo1), (la2, lo2) = a, b
    h = (math.sin(math.radians(la2 - la1) / 2) ** 2
         + math.cos(math.radians(la1)) * math.cos(math.radians(la2)) * math.sin(math.radians(lo2 - lo1) / 2) ** 2)
    return R_KM * 2 * math.asin(math.sqrt(min(1.0, h)))


def along(a, b, f):
    """The point a fraction f of the way from a to b along the great circle."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    d = km(a, b) / R_KM
    if d == 0:
        return a
    s1, s2 = math.sin((1 - f) * d) / math.sin(d), math.sin(f * d) / math.sin(d)
    x = s1 * math.cos(la1) * math.cos(lo1) + s2 * math.cos(la2) * math.cos(lo2)
    y = s1 * math.cos(la1) * math.sin(lo1) + s2 * math.cos(la2) * math.sin(lo2)
    z = s1 * math.sin(la1) + s2 * math.sin(la2)
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))


def offset(p, bearing_to, d_km, side):
    """A point d_km to the left (side -1) or right (+1) of p, perpendicular to the direction to `bearing_to`."""
    la, lo = map(math.radians, p)
    la2, lo2 = map(math.radians, bearing_to)
    brg = math.atan2(math.sin(lo2 - lo) * math.cos(la2),
                     math.cos(la) * math.sin(la2) - math.sin(la) * math.cos(la2) * math.cos(lo2 - lo))
    brg += side * math.pi / 2
    dr = d_km / R_KM
    la3 = math.asin(math.sin(la) * math.cos(dr) + math.cos(la) * math.sin(dr) * math.cos(brg))
    lo3 = lo + math.atan2(math.sin(brg) * math.sin(dr) * math.cos(la), math.cos(dr) - math.sin(la) * math.sin(la3))
    return math.degrees(la3), math.degrees(lo3)
