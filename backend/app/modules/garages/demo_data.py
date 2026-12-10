"""Fictional demo garages for development and demonstrations.

Everything here is invented: names, addresses, phone numbers, emails, prices
and reviews. These garages are stored with `is_demo = true`, shown with a
"Demo" label, never shown as verified, and hidden in production (see
`SHOW_DEMO_DATA`). Remove them with `python -m app.modules.garages.cli remove-demo`.

Phone numbers use the unassigned operator code 00 (+994 00 ...); emails use
the reserved `.example` domain, so neither can reach a real person.
Coordinates are approximate points in the named districts.
Photos are generic CC0 stock photos (see frontend/public/demo/garages/CREDITS.md),
not pictures of these garages.
"""

from dataclasses import dataclass
from datetime import time

_MON_FRI = (0, 1, 2, 3, 4)
_MON_SAT = (0, 1, 2, 3, 4, 5)
_EVERY_DAY = (0, 1, 2, 3, 4, 5, 6)

PHOTO_DIR = "/demo/garages"


@dataclass(frozen=True)
class DemoReview:
    author: str
    rating: int
    comment: str
    days_ago: int


@dataclass(frozen=True)
class DemoGarage:
    slug: str
    name: str
    description: str
    phone: str
    address_line: str
    city: str
    district: str | None
    latitude: str
    longitude: str
    # Category code -> "from" price in AZN (None = price on request).
    services: dict[str, int | None]
    # (weekdays, opens, closes) in Baku time; empty = hours not listed.
    hours: tuple[tuple[tuple[int, ...], time, time], ...] = ()
    photos: tuple[tuple[str, str], ...] = ()  # (file in PHOTO_DIR, alt text)
    reviews: tuple[DemoReview, ...] = ()
    is_accepting_requests: bool = True
    service_radius_km: str = "15"

    @property
    def email(self) -> str:
        return f"{self.slug}@mufta-demo.example"


R = DemoReview

DEMO_GARAGES: tuple[DemoGarage, ...] = (
    DemoGarage(
        slug="nesimi-motor-klinika",
        name="Nəsimi Motor Klinika",
        description=(
            "Engine and electrical diagnostics for petrol and hybrid cars. "
            "Computer diagnostics with a printed report, and we explain every "
            "finding before any work starts."
        ),
        phone="+994000000101",
        address_line="Səməd Vurğun küç. 41",
        city="Bakı",
        district="Nəsimi r.",
        latitude="40.385000",
        longitude="49.827000",
        services={"DIAGNOSTICS": 20, "ENGINE": 40, "ELECTRICAL": 30, "OIL_SERVICE": 25},
        hours=((_MON_FRI, time(9), time(19)), ((5,), time(10), time(16))),
        photos=(
            ("workbench.jpg", "Workbench with mechanic's tools"),
            ("engine-bay.jpg", "Open engine bay"),
            ("oil-change.jpg", "Engine oil being topped up"),
        ),
        reviews=(
            R("Aysel M.", 5, "Found the misfire quickly and showed me the faulty coil.", 4),
            R("Rauf H.", 4, "Good diagnostics, a little wait at the reception.", 11),
            R("Elvin Q.", 5, "Clear price before the work. No surprises.", 23),
            R("Nigar Ə.", 5, "Hybrid battery check done properly.", 40),
            R("Tural S.", 4, "Fair price for the oil change.", 65),
        ),
    ),
    DemoGarage(
        slug="yasamal-texnik-servis",
        name="Yasamal Texnik Servis",
        description=(
            "Brakes, suspension and routine service. Original and quality "
            "aftermarket parts; you choose which."
        ),
        phone="+994000000102",
        address_line="Şərifzadə küç. 118",
        city="Bakı",
        district="Yasamal r.",
        latitude="40.393000",
        longitude="49.808000",
        services={"BRAKES": 25, "SUSPENSION": 35, "OIL_SERVICE": 30, "TYRES": 15},
        hours=((_MON_SAT, time(9), time(18)),),
        photos=(("repair-bay.jpg", "Car in a repair bay"), ("tyres.jpg", "Stacked tyres")),
        reviews=(
            R("Leyla K.", 4, "Brake pads replaced the same day.", 3),
            R("Orxan B.", 3, "Work was fine, but it took longer than promised.", 19),
            R("Günay R.", 4, "They let me keep the old parts to see the wear.", 37),
        ),
    ),
    DemoGarage(
        slug="nerimanov-avto-ustasi",
        name="Nərimanov Avto Ustası",
        description=(
            "Engine and gearbox repairs, including automatic transmissions. "
            "Diagnosis first, then a written estimate."
        ),
        phone="+994000000103",
        address_line="Təbriz küç. 76",
        city="Bakı",
        district="Nərimanov r.",
        latitude="40.403000",
        longitude="49.871000",
        services={"ENGINE": 50, "TRANSMISSION": 80, "DIAGNOSTICS": 25},
        hours=((_MON_FRI, time(8, 30), time(18)), ((5,), time(9), time(14))),
        photos=(
            ("engine-belts.jpg", "Engine belts and pulleys"),
            ("workbench.jpg", "Workbench with tools"),
        ),
        reviews=(
            R("Kamran İ.", 5, "Fixed the automatic gearbox jerking. Honest advice.", 6),
            R("Səbinə A.", 5, "Explained everything in plain words.", 15),
            R("Fuad N.", 4, "Good work; parts had to be ordered.", 28),
            R("Aysel M.", 5, "Second visit, same good service.", 52),
            R("Rəşad Z.", 4, "Timing belt done well.", 80),
            R("Nərmin H.", 5, "Fast and tidy.", 95),
        ),
    ),
    DemoGarage(
        slug="xetai-kuzov-ve-reng",
        name="Xətai Kuzov və Rəng",
        description=(
            "Body repair and paint: dents, scratches and panel replacement, "
            "with colour matching in a paint booth."
        ),
        phone="+994000000104",
        address_line="Babək pr. 22",
        city="Bakı",
        district="Xətai r.",
        latitude="40.383000",
        longitude="49.948000",
        services={"BODYWORK": 60, "DIAGNOSTICS": None},
        hours=((_MON_SAT, time(9), time(19)),),
        photos=(
            ("workshop.jpg", "Mechanic restoring a car body"),
            ("repair-bay.jpg", "Repair bay"),
        ),
        reviews=(
            R("Elvin Q.", 5, "Bumper looks like new, colour matches perfectly.", 9),
            R("Tural S.", 4, "Good result, took three days.", 33),
            R("Leyla K.", 5, "Scratch repair was cheaper than I expected.", 47),
            R("Orxan B.", 4, "Nice work on the door panel.", 71),
        ),
    ),
    DemoGarage(
        slug="bineqedi-teker-merkezi",
        name="Binəqədi Təkər Mərkəzi",
        description="Tyre fitting, balancing, alignment and seasonal tyre changes.",
        phone="+994000000105",
        address_line="Binəqədi şossesi 15",
        city="Bakı",
        district="Binəqədi r.",
        latitude="40.455000",
        longitude="49.828000",
        services={"TYRES": 10, "BRAKES": 20, "SUSPENSION": 30},
        hours=((_EVERY_DAY, time(8), time(21)),),
        photos=(("tyres.jpg", "Stacked tyres"), ("alloy-wheel.jpg", "Alloy wheel")),
        reviews=(
            R("Günay R.", 5, "Open on Sunday, quick balancing.", 2),
            R("Fuad N.", 4, "Alignment fixed the pulling to the right.", 14),
            R("Nigar Ə.", 3, "Busy on weekends, call ahead.", 26),
        ),
    ),
    DemoGarage(
        slug="sebail-elektro-avto",
        name="Səbail Elektro Avto",
        description=(
            "Auto electrics, hybrid systems and air conditioning. "
            "Warning lights, batteries, wiring and sensors."
        ),
        phone="+994000000106",
        address_line="Neftçilər pr. 90",
        city="Bakı",
        district="Səbail r.",
        latitude="40.356000",
        longitude="49.835000",
        services={"ELECTRICAL": 30, "AIR_CONDITIONING": 40, "DIAGNOSTICS": 20},
        hours=((_MON_FRI, time(10), time(19)),),
        photos=(
            ("engine-belts.jpg", "Engine belts and pulleys"),
            ("engine-bay.jpg", "Open engine bay"),
        ),
        reviews=(
            R("Kamran İ.", 5, "Found the wiring fault two other garages missed.", 8),
            R("Səbinə A.", 4, "AC works again; refill price was clear.", 30),
            R("Rəşad Z.", 5, "Very good with hybrids.", 44),
            R("Nərmin H.", 4, "Friendly staff.", 60),
        ),
    ),
    DemoGarage(
        slug="nizami-klima-servis",
        name="Nizami Klima Servis",
        description="Air conditioning service, leak tests and refills. Hours by appointment.",
        phone="+994000000107",
        address_line="Qara Qarayev pr. 37",
        city="Bakı",
        district="Nizami r.",
        latitude="40.380000",
        longitude="49.910000",
        services={"AIR_CONDITIONING": 35, "ELECTRICAL": 30},
        photos=(("repair-bay.jpg", "Service bay"),),
        reviews=(
            R("Aysel M.", 4, "AC is cold again before summer.", 12),
            R("Tural S.", 4, "Leak found and fixed.", 41),
            R("Elvin Q.", 3, "Good, but call first: hours vary.", 58),
        ),
    ),
    DemoGarage(
        slug="sumqayit-sahil-servis",
        name="Sumqayıt Sahil Servis",
        description="General repairs and maintenance for everyday cars.",
        phone="+994000000108",
        address_line="Sülh küç. 12",
        city="Sumqayıt",
        district=None,
        latitude="40.589000",
        longitude="49.668000",
        services={"OIL_SERVICE": 20, "BRAKES": 20, "ENGINE": 45, "TYRES": 12},
        hours=((_MON_SAT, time(9), time(18)),),
        photos=(("oil-change.jpg", "Engine oil being topped up"), ("tyres.jpg", "Stacked tyres")),
        reviews=(
            R("Orxan B.", 4, "Good prices compared with Baku.", 7),
            R("Leyla K.", 5, "Quick oil change while I waited.", 21),
            R("Fuad N.", 4, "Brake discs and pads done well.", 49),
        ),
    ),
    DemoGarage(
        slug="gence-mexanik-evi",
        name="Gəncə Mexanik Evi",
        description="Engine, gearbox and suspension work in Ganja.",
        phone="+994000000109",
        address_line="Atatürk pr. 210",
        city="Gəncə",
        district=None,
        latitude="40.682000",
        longitude="46.361000",
        services={"ENGINE": 40, "TRANSMISSION": None, "SUSPENSION": 30},
        hours=((_MON_FRI, time(9), time(18)), ((5,), time(9), time(15))),
        photos=(("engine-bay.jpg", "Open engine bay"), ("workshop.jpg", "Mechanic at work")),
        reviews=(
            R("Nigar Ə.", 5, "Reliable, my family has used them for years.", 16),
            R("Rauf H.", 4, "Suspension sorted, car is quiet now.", 39),
            R("Günay R.", 5, "Fair and fast.", 77),
        ),
        is_accepting_requests=False,
    ),
    DemoGarage(
        slug="xirdalan-yol-yoldasi",
        name="Xırdalan Yol Yoldaşı",
        description="Quick service on the way into Baku: diagnostics, oil and brakes.",
        phone="+994000000110",
        address_line="Heydər Əliyev pr. 5",
        city="Xırdalan",
        district=None,
        latitude="40.448000",
        longitude="49.755000",
        services={"DIAGNOSTICS": 15, "OIL_SERVICE": 22, "BRAKES": 22},
        hours=((_EVERY_DAY, time(8), time(20)),),
        photos=(("workbench.jpg", "Workbench with tools"), ("alloy-wheel.jpg", "Alloy wheel")),
        reviews=(
            R("Səbinə A.", 4, "Handy location, open every day.", 5),
            R("Kamran İ.", 4, "Oil change in 30 minutes.", 27),
            R("Rəşad Z.", 3, "Okay, but a short queue in the morning.", 54),
            R("Aysel M.", 5, "Diagnostics was cheap and useful.", 88),
        ),
    ),
)
