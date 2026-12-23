from typing import Callable


def derivatives(f: Callable[[float], float], x: float, h: float = 1e-5) -> float:
    """Estimate the slope of f at x with the central difference method."""
    return (f(x + h) - f(x - h)) / (2 * h)
