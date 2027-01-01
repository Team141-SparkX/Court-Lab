"""All distances are expressed in the original metric unit."""
from math import exp, isfinite, ulp
from statistics import median, quantiles

from app.schemas.reference_profile import Distribution


class Unsupported(ValueError):
    """No numerically defensible comparison."""


def robust_statistics(samples):
    """Inclusive linear quartiles, for independently checking distribution summaries."""
    if len(samples) < 2 or not all(map(isfinite, samples)):
        raise Unsupported("invalid_samples")
    centre = median(samples)
    q1, _, q3 = quantiles(samples, n=4, method="inclusive")
    mad = median(abs(x - centre) for x in samples)
    if not all(map(isfinite, (centre, q1, q3, mad))):
        raise Unsupported("numeric_range")
    return centre, q1, q3, mad


def compare(x: float, ref: Distribution):
    scale = 1.4826 * ref.mad if ref.mad is not None else (ref.q3 - ref.q1) / 1.349
    if not isfinite(scale) or scale < max(ref.resolution, ulp(ref.median)):
        raise Unsupported("insufficient_dispersion")
    difference = x - ref.median
    distance = abs(difference)
    if ref.method == "interval":
        distance = max(0.0, ref.lower - x, x - ref.upper)
    if not all(map(isfinite, (difference, distance))):
        raise Unsupported("numeric_range")
    z = distance / scale
    similarity = 100 * exp(-0.5 * z * z)
    return dict(difference=difference, distance=distance, scale=scale, similarity=similarity)
