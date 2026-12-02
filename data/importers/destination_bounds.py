"""Geographic bounding boxes for the 35 confirmed Voyage destinations (VOY-60).

Bounding boxes are defined explicitly for cities, islands, and ski/seaside resorts
before running offline Overpass queries.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DestinationBounds:
    """Confirmed destination entry with explicit geographic bounding box."""

    slug: str
    name: str
    country: str
    primary_category: str
    south: float
    west: float
    north: float
    east: float
    center_lat: float
    center_lon: float
    coverage_notes: str = ""

    def as_overpass_bbox(self) -> str:
        """Return bounding box formatted as 'south,west,north,east' for Overpass QL."""
        return f"{self.south:.5f},{self.west:.5f},{self.north:.5f},{self.east:.5f}"

    def contains(self, lat: float, lon: float, tolerance_deg: float = 0.02) -> bool:
        """Check whether coordinates fall within the destination bounding box."""
        return (
            (self.south - tolerance_deg) <= lat <= (self.north + tolerance_deg)
            and (self.west - tolerance_deg) <= lon <= (self.east + tolerance_deg)
        )


ALL_DESTINATIONS: tuple[DestinationBounds, ...] = (
    # City Break & Cultural Tourism (17 destinations)
    DestinationBounds(
        slug="paris",
        name="Paris",
        country="France",
        primary_category="city_break_cultural",
        south=48.8156,
        west=2.2241,
        north=48.9022,
        east=2.4699,
        center_lat=48.8566,
        center_lon=2.3522,
        coverage_notes="Central Paris arrondissements inside Boulevard Peripherique.",
    ),
    DestinationBounds(
        slug="rome",
        name="Rome",
        country="Italy",
        primary_category="city_break_cultural",
        south=41.8400,
        west=12.4200,
        north=41.9500,
        east=12.5600,
        center_lat=41.9028,
        center_lon=12.4964,
        coverage_notes="Historic center, Vatican surroundings, Trastevere, and major parks.",
    ),
    DestinationBounds(
        slug="barcelona",
        name="Barcelona",
        country="Spain",
        primary_category="city_break_cultural",
        south=41.3500,
        west=2.1100,
        north=41.4400,
        east=2.2300,
        center_lat=41.3874,
        center_lon=2.1686,
        coverage_notes="Urban Barcelona including Montjuic, Eixample, Gothic Quarter, and beaches.",
    ),
    DestinationBounds(
        slug="madrid",
        name="Madrid",
        country="Spain",
        primary_category="city_break_cultural",
        south=40.3800,
        west=-3.7450,
        north=40.4650,
        east=-3.6550,
        center_lat=40.4168,
        center_lon=-3.7038,
        coverage_notes="Central Madrid including Retiro, Prado, Sol, and Chamberi.",
    ),
    DestinationBounds(
        slug="lisbon",
        name="Lisbon",
        country="Portugal",
        primary_category="city_break_cultural",
        south=38.6900,
        west=-9.2300,
        north=38.7750,
        east=-9.0900,
        center_lat=38.7223,
        center_lon=-9.1393,
        coverage_notes="Baixa, Alfama, Bairro Alto, Belem, and Parque das Nacoes.",
    ),
    DestinationBounds(
        slug="amsterdam",
        name="Amsterdam",
        country="Netherlands",
        primary_category="city_break_cultural",
        south=52.3300,
        west=4.8300,
        north=52.4050,
        east=4.9600,
        center_lat=52.3676,
        center_lon=4.9041,
        coverage_notes="Canal ring, Museum Quarter, Jordaan, De Pijp, and Amsterdam Noord.",
    ),
    DestinationBounds(
        slug="prague",
        name="Prague",
        country="Czechia",
        primary_category="city_break_cultural",
        south=50.0550,
        west=14.3700,
        north=50.1150,
        east=14.4800,
        center_lat=50.0755,
        center_lon=14.4378,
        coverage_notes="Old Town, Mala Strana, Hradcany, New Town, and Vysehrad.",
    ),
    DestinationBounds(
        slug="vienna",
        name="Vienna",
        country="Austria",
        primary_category="city_break_cultural",
        south=48.1650,
        west=16.3000,
        north=48.2400,
        east=16.4300,
        center_lat=48.2082,
        center_lon=16.3738,
        coverage_notes="Innere Stadt, Schonbrunn, Belvedere, Prater, and Danube Canal.",
    ),
    DestinationBounds(
        slug="florence",
        name="Florence",
        country="Italy",
        primary_category="city_break_cultural",
        south=43.7450,
        west=11.2150,
        north=43.8000,
        east=11.2950,
        center_lat=43.7696,
        center_lon=11.2558,
        coverage_notes="Historic center, Oltrarno, Piazzale Michelangelo, and Boboli Gardens.",
    ),
    DestinationBounds(
        slug="venice",
        name="Venice",
        country="Italy",
        primary_category="city_break_cultural",
        south=45.4150,
        west=12.2950,
        north=45.4650,
        east=12.3850,
        center_lat=45.4408,
        center_lon=12.3155,
        coverage_notes="Historic lagoon islands, Giudecca, Murano, and Lido waterfront.",
    ),
    DestinationBounds(
        slug="athens",
        name="Athens",
        country="Greece",
        primary_category="city_break_cultural",
        south=37.9450,
        west=23.6950,
        north=38.0150,
        east=23.7750,
        center_lat=37.9838,
        center_lon=23.7275,
        coverage_notes="Acropolis, Plaka, Monastiraki, Kolonaki, and National Garden.",
    ),
    DestinationBounds(
        slug="istanbul",
        name="Istanbul",
        country="Türkiye",
        primary_category="city_break_cultural",
        south=40.9850,
        west=28.9200,
        north=41.0750,
        east=29.0600,
        center_lat=41.0082,
        center_lon=28.9784,
        coverage_notes="Sultanahmet, Beyoglu, Karakoy, Besiktas, and Kadikoy waterfront.",
    ),
    DestinationBounds(
        slug="tokyo",
        name="Tokyo",
        country="Japan",
        primary_category="city_break_cultural",
        south=35.6300,
        west=139.6850,
        north=35.7350,
        east=139.8150,
        center_lat=35.6762,
        center_lon=139.6503,
        coverage_notes="Central Tokyo wards: Shibuya, Shinjuku, Chiyoda, Minato, Taito, Chuo.",
    ),
    DestinationBounds(
        slug="new-york-city",
        name="New York City",
        country="United States",
        primary_category="city_break_cultural",
        south=40.6800,
        west=-74.0300,
        north=40.8050,
        east=-73.9200,
        center_lat=40.7128,
        center_lon=-74.0060,
        coverage_notes="Manhattan (Battery Park to Harlem) and Brooklyn waterfront/DUMBO.",
    ),
    DestinationBounds(
        slug="marrakech",
        name="Marrakech",
        country="Morocco",
        primary_category="city_break_cultural",
        south=31.5950,
        west=-8.0350,
        north=31.6650,
        east=-7.9550,
        center_lat=31.6295,
        center_lon=-7.9811,
        coverage_notes="Medina, Jemaa el-Fnaa, Gueliz, and Majorelle Garden.",
    ),
    DestinationBounds(
        slug="budapest",
        name="Budapest",
        country="Hungary",
        primary_category="city_break_cultural",
        south=47.4650,
        west=19.0100,
        north=47.5350,
        east=19.1050,
        center_lat=47.4979,
        center_lon=19.0402,
        coverage_notes="Buda Castle, Pest inner districts, Margaret Island, and City Park.",
    ),
    DestinationBounds(
        slug="bucharest",
        name="Bucharest",
        country="Romania",
        primary_category="city_break_cultural",
        south=44.3950,
        west=26.0400,
        north=44.4900,
        east=26.1650,
        center_lat=44.4268,
        center_lon=26.1025,
        coverage_notes="Old Town, Victoriei, Herastrau Park, Cotroceni, and Tineretului.",
    ),
    # Beach & Seaside Tourism (11 destinations)
    DestinationBounds(
        slug="santorini",
        name="Santorini",
        country="Greece",
        primary_category="beach_seaside",
        south=36.3250,
        west=25.3500,
        north=36.4850,
        east=25.5050,
        center_lat=36.3932,
        center_lon=25.4615,
        coverage_notes="Full Santorini island including Fira, Oia, Kamari, Perissa, and Akrotiri.",
    ),
    DestinationBounds(
        slug="palma-de-mallorca",
        name="Palma de Mallorca",
        country="Spain",
        primary_category="beach_seaside",
        south=39.5150,
        west=2.5750,
        north=39.6100,
        east=2.7650,
        center_lat=39.5696,
        center_lon=2.6502,
        coverage_notes="Palma old town, Paseo Maritimo, Bellver, Cala Major, and Playa de Palma.",
    ),
    DestinationBounds(
        slug="zakynthos",
        name="Zakynthos",
        country="Greece",
        primary_category="beach_seaside",
        south=37.6300,
        west=20.6100,
        north=37.9400,
        east=21.0100,
        center_lat=37.7870,
        center_lon=20.8999,
        coverage_notes="Full Zakynthos island including Zakynthos Town, Laganas, and Navagio area.",
    ),
    DestinationBounds(
        slug="antalya",
        name="Antalya",
        country="Türkiye",
        primary_category="beach_seaside",
        south=36.8300,
        west=30.6000,
        north=36.9350,
        east=30.8200,
        center_lat=36.8969,
        center_lon=30.7133,
        coverage_notes="Kaleici old town, Konyaalti Beach, Lara Beach, and Duden Waterfalls.",
    ),
    DestinationBounds(
        slug="dubai",
        name="Dubai",
        country="United Arab Emirates",
        primary_category="beach_seaside",
        south=25.0500,
        west=55.1000,
        north=25.2900,
        east=55.3400,
        center_lat=25.2048,
        center_lon=55.2708,
        coverage_notes="Downtown Dubai, Dubai Marina, Palm Jumeirah, JBR, and Deira/Al Fahidi.",
    ),
    DestinationBounds(
        slug="mamaia",
        name="Mamaia",
        country="Romania",
        primary_category="beach_seaside",
        south=44.1700,
        west=28.6000,
        north=44.3000,
        east=28.6700,
        center_lat=44.2440,
        center_lon=28.6227,
        coverage_notes="Mamaia beach strip, Lake Siutghiol waterfront, and northern Constanta.",
    ),
    DestinationBounds(
        slug="ibiza",
        name="Ibiza",
        country="Spain",
        primary_category="beach_seaside",
        south=38.8400,
        west=1.1850,
        north=39.1250,
        east=1.6550,
        center_lat=38.9067,
        center_lon=1.4206,
        coverage_notes=(
            "Full Ibiza island including Ibiza Town (Eivissa), San Antonio, "
            "Santa Eularia, Playa d'en Bossa, and northern coves."
        ),
    ),
    DestinationBounds(
        slug="tenerife",
        name="Tenerife",
        country="Spain",
        primary_category="beach_seaside",
        south=27.9900,
        west=-16.9300,
        north=28.6000,
        east=-16.1100,
        center_lat=28.2916,
        center_lon=-16.6291,
        coverage_notes=(
            "Full Tenerife island including Santa Cruz, La Laguna, Puerto de la Cruz, "
            "Costa Adeje, Los Cristianos, and Teide National Park."
        ),
    ),
    DestinationBounds(
        slug="mykonos",
        name="Mykonos",
        country="Greece",
        primary_category="beach_seaside",
        south=37.3800,
        west=25.2550,
        north=37.4950,
        east=25.4950,
        center_lat=37.4467,
        center_lon=25.3289,
        coverage_notes=(
            "Full Mykonos island (Chora, Little Venice, Ornos, Psarou, "
            "Paradise, Elia, Ano Mera) and nearby Delos."
        ),
    ),
    DestinationBounds(
        slug="miami",
        name="Miami",
        country="United States",
        primary_category="beach_seaside",
        south=25.6900,
        west=-80.2900,
        north=25.8900,
        east=-80.1100,
        center_lat=25.7617,
        center_lon=-80.1918,
        coverage_notes=(
            "Miami Beach, Downtown Miami, Brickell, Wynwood, Little Havana, "
            "Coconut Grove, Coral Gables, and Key Biscayne."
        ),
    ),
    DestinationBounds(
        slug="punta-cana",
        name="Punta Cana",
        country="Dominican Republic",
        primary_category="beach_seaside",
        south=18.4300,
        west=-68.5600,
        north=18.7850,
        east=-68.3000,
        center_lat=18.5601,
        center_lon=-68.3725,
        coverage_notes=(
            "Punta Cana resort coastline including Cap Cana, Punta Cana Village, "
            "Cabeza de Toro, Bavaro, Arena Gorda, and Macao Beach."
        ),
    ),
    # Mountain & Ski Tourism (4 destinations)
    DestinationBounds(
        slug="val-thorens",
        name="Val Thorens",
        country="France",
        primary_category="mountain_ski",
        south=45.2600,
        west=6.5100,
        north=45.3450,
        east=6.6450,
        center_lat=45.2980,
        center_lon=6.5800,
        coverage_notes="Val Thorens ski resort, Les Menuires valley access, and surrounding peaks.",
    ),
    DestinationBounds(
        slug="cortina-dampezzo",
        name="Cortina d'Ampezzo",
        country="Italy",
        primary_category="mountain_ski",
        south=46.4800,
        west=12.0400,
        north=46.5950,
        east=12.2300,
        center_lat=46.5405,
        center_lon=12.1357,
        coverage_notes="Cortina town center, Tofane, Faloria, and Cristallo ski/hiking areas.",
    ),
    DestinationBounds(
        slug="bansko",
        name="Bansko",
        country="Bulgaria",
        primary_category="mountain_ski",
        south=41.7600,
        west=23.4000,
        north=41.8600,
        east=23.5400,
        center_lat=41.8383,
        center_lon=23.4885,
        coverage_notes="Bansko old town, gondola base, and Pirin ski/mountain trails.",
    ),
    DestinationBounds(
        slug="poiana-brasov",
        name="Poiana Brașov",
        country="Romania",
        primary_category="mountain_ski",
        south=45.5550,
        west=25.5050,
        north=45.6600,
        east=25.6300,
        center_lat=45.5955,
        center_lon=25.5535,
        coverage_notes="Poiana Brasov resort, Postavaru Massif slopes, and nearby Brasov access.",
    ),
    # Nature & Adventure Tourism (3 destinations)
    DestinationBounds(
        slug="interlaken",
        name="Interlaken",
        country="Switzerland",
        primary_category="nature_adventure",
        south=46.6300,
        west=7.7800,
        north=46.7200,
        east=7.9400,
        center_lat=46.6863,
        center_lon=7.8632,
        coverage_notes="Interlaken, Harder Kulm, Lake Thun/Brienz shores, and Wilderswil.",
    ),
    DestinationBounds(
        slug="bled",
        name="Bled",
        country="Slovenia",
        primary_category="nature_adventure",
        south=46.3300,
        west=14.0400,
        north=46.4100,
        east=14.1600,
        center_lat=46.3683,
        center_lon=14.1146,
        coverage_notes="Lake Bled, Bled Castle, Bled Island, and Vintgar Gorge.",
    ),
    DestinationBounds(
        slug="tromso",
        name="Tromsø",
        country="Norway",
        primary_category="nature_adventure",
        south=69.6100,
        west=18.8500,
        north=69.7100,
        east=19.0600,
        center_lat=69.6492,
        center_lon=18.9553,
        coverage_notes="Tromsoya island, Arctic Cathedral, Fjellheisen cable car, and harbor.",
    ),
)

DESTINATIONS_BY_SLUG: dict[str, DestinationBounds] = {
    destination.slug: destination for destination in ALL_DESTINATIONS
}


def get_destination_bounds(slug: str) -> DestinationBounds:
    """Look up destination bounding box by slug."""
    normalized = slug.strip().lower()
    if normalized not in DESTINATIONS_BY_SLUG:
        known = ", ".join(sorted(DESTINATIONS_BY_SLUG))
        raise KeyError(f"Unknown destination slug '{slug}'. Expected one of: {known}")
    return DESTINATIONS_BY_SLUG[normalized]


def list_destination_slugs() -> list[str]:
    """Return all 35 confirmed destination slugs in catalog order."""
    return [destination.slug for destination in ALL_DESTINATIONS]
