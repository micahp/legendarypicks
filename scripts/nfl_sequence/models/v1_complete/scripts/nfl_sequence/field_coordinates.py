"""Conversions between Gridiron's absolute x coordinates and SLC yardlines."""
from __future__ import annotations

import math


def offense_relative_depth_from_x(absolute_x, absolute_los_x, direction):
    """Convert Gridiron absolute x coordinates into yards advanced from the LOS."""
    if (direction not in (-1, 1) or isinstance(absolute_x, bool)
            or not isinstance(absolute_x, (int, float)) or not math.isfinite(absolute_x)
            or isinstance(absolute_los_x, bool) or not isinstance(absolute_los_x, (int, float))
            or not math.isfinite(absolute_los_x) or not 0 <= absolute_los_x <= 100):
        raise ValueError('gridiron_contact_coordinate_frame_invalid')
    return (absolute_x - absolute_los_x) * direction
