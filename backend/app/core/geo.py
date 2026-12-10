"""Azerbaijan geography shared by all location features (owner decision 2026-12-10).

The bounding box is a sanity check, not the exact border: being a rectangle,
it also covers small border areas of neighbouring countries. It includes
Nakhchivan and the Absheron peninsula with a small margin.
"""

import math
from datetime import timedelta, timezone

# Baku city centre: the default map centre.
BAKU_LAT = 40.4093
BAKU_LON = 49.8671

AZ_LAT_MIN = 38.3
AZ_LAT_MAX = 42.0
AZ_LON_MIN = 44.7
AZ_LON_MAX = 50.9

# Azerbaijan has used UTC+4 all year since abolishing daylight saving in 2016.
# A fixed offset avoids depending on a timezone database in the container.
BAKU_TZ = timezone(timedelta(hours=4), "Asia/Baku")

_EARTH_RADIUS_KM = 6371.0088


def in_azerbaijan(lat: float, lon: float) -> bool:
    return AZ_LAT_MIN <= lat <= AZ_LAT_MAX and AZ_LON_MIN <= lon <= AZ_LON_MAX


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))
