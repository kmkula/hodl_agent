"""Small geo helpers."""
import math


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def centroid(points: list[tuple[float, float]]) -> tuple[float, float]:
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def leg_minutes(d_km: float) -> int:
    """Door-to-door estimate: walk up to 2 km (4.5 km/h), else transit/taxi (~16 km/h + 10 min wait)."""
    return round(d_km / 4.5 * 60) if d_km <= 2.0 else round(10 + d_km / 16 * 60)
