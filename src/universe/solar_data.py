from __future__ import annotations

from dataclasses import dataclass


AU_KM = 149_597_870.7
EARTH_RADIUS_KM = 6_371.0084
SUN_MASS_KG = 1.9885e30
J2000_JD = 2_451_545.0


@dataclass(frozen=True)
class OrbitalElements:
    a: float
    a_rate: float
    e: float
    e_rate: float
    inclination: float
    inclination_rate: float
    mean_longitude: float
    mean_longitude_rate: float
    longitude_perihelion: float
    longitude_perihelion_rate: float
    longitude_node: float
    longitude_node_rate: float
    b: float = 0.0
    c: float = 0.0
    s: float = 0.0
    f: float = 0.0


@dataclass(frozen=True)
class SimpleOrbit:
    semi_major_axis_au: float
    eccentricity: float
    inclination_degrees: float
    orbital_period_days: float
    phase_degrees: float = 0.0


@dataclass(frozen=True)
class RingSpec:
    inner_radius_multiple: float
    outer_radius_multiple: float
    rgba: tuple[int, int, int, int]


@dataclass(frozen=True)
class BodySpec:
    key: str
    name: str
    kind: str
    radius_km: float
    mass_kg: float
    rotation_period_days: float
    color_rgb: tuple[int, int, int]
    axis_tilt_degrees: float = 0.0
    orbital_elements: OrbitalElements | None = None
    simple_orbit: SimpleOrbit | None = None
    ring: RingSpec | None = None
    atmosphere_rgba: tuple[int, int, int, int] | None = None


@dataclass(frozen=True)
class MoonSpec:
    key: str
    name: str
    parent_key: str
    radius_km: float
    mass_kg: float
    orbit_radius_km: float
    orbital_period_days: float
    color_rgb: tuple[int, int, int]
    phase_degrees: float = 0.0
    inclination_degrees: float = 0.0


SUN = BodySpec(
    key="sun",
    name="Sun",
    kind="star",
    radius_km=695_700.0,
    mass_kg=SUN_MASS_KG,
    rotation_period_days=25.38,
    color_rgb=(255, 213, 91),
    axis_tilt_degrees=7.25,
)


PLANETS: tuple[BodySpec, ...] = (
    BodySpec(
        key="mercury",
        name="Mercury",
        kind="planet",
        radius_km=2_439.4,
        mass_kg=0.330103e24,
        rotation_period_days=58.6462,
        color_rgb=(153, 143, 132),
        axis_tilt_degrees=0.034,
        orbital_elements=OrbitalElements(
            0.38709927,
            0.00000037,
            0.20563593,
            0.00001906,
            7.00497902,
            -0.00594749,
            252.25032350,
            149472.67411175,
            77.45779628,
            0.16047689,
            48.33076593,
            -0.12534081,
        ),
    ),
    BodySpec(
        key="venus",
        name="Venus",
        kind="planet",
        radius_km=6_051.8,
        mass_kg=4.86731e24,
        rotation_period_days=-243.018,
        color_rgb=(222, 181, 105),
        axis_tilt_degrees=177.4,
        atmosphere_rgba=(255, 210, 126, 42),
        orbital_elements=OrbitalElements(
            0.72333566,
            0.00000390,
            0.00677672,
            -0.00004107,
            3.39467605,
            -0.00078890,
            181.97909950,
            58517.81538729,
            131.60246718,
            0.00268329,
            76.67984255,
            -0.27769418,
        ),
    ),
    BodySpec(
        key="earth",
        name="Earth",
        kind="planet",
        radius_km=6_371.0084,
        mass_kg=5.97217e24,
        rotation_period_days=0.99726968,
        color_rgb=(68, 126, 205),
        axis_tilt_degrees=23.44,
        atmosphere_rgba=(92, 170, 255, 48),
        orbital_elements=OrbitalElements(
            1.00000261,
            0.00000562,
            0.01671123,
            -0.00004392,
            -0.00001531,
            -0.01294668,
            100.46457166,
            35999.37244981,
            102.93768193,
            0.32327364,
            0.0,
            0.0,
        ),
    ),
    BodySpec(
        key="mars",
        name="Mars",
        kind="planet",
        radius_km=3_389.50,
        mass_kg=0.641691e24,
        rotation_period_days=1.02595676,
        color_rgb=(196, 92, 57),
        axis_tilt_degrees=25.19,
        atmosphere_rgba=(210, 105, 75, 24),
        orbital_elements=OrbitalElements(
            1.52371034,
            0.00001847,
            0.09339410,
            0.00007882,
            1.84969142,
            -0.00813131,
            -4.55343205,
            19140.30268499,
            -23.94362959,
            0.44441088,
            49.55953891,
            -0.29257343,
        ),
    ),
    BodySpec(
        key="jupiter",
        name="Jupiter",
        kind="planet",
        radius_km=69_911.0,
        mass_kg=1_898.125e24,
        rotation_period_days=0.41354,
        color_rgb=(214, 171, 126),
        axis_tilt_degrees=3.13,
        atmosphere_rgba=(232, 201, 166, 22),
        orbital_elements=OrbitalElements(
            5.20288700,
            -0.00011607,
            0.04838624,
            -0.00013253,
            1.30439695,
            -0.00183714,
            34.39644051,
            3034.74612775,
            14.72847983,
            0.21252668,
            100.47390909,
            0.20469106,
        ),
    ),
    BodySpec(
        key="saturn",
        name="Saturn",
        kind="planet",
        radius_km=58_232.0,
        mass_kg=568.317e24,
        rotation_period_days=0.44401,
        color_rgb=(224, 197, 139),
        axis_tilt_degrees=26.73,
        ring=RingSpec(66970 / 60268, 140230 / 60268, (214, 191, 142, 138)),
        atmosphere_rgba=(241, 219, 170, 18),
        orbital_elements=OrbitalElements(
            9.53667594,
            -0.00125060,
            0.05386179,
            -0.00050991,
            2.48599187,
            0.00193609,
            49.95424423,
            1222.49362201,
            92.59887831,
            -0.41897216,
            113.66242448,
            -0.28867794,
        ),
    ),
    BodySpec(
        key="uranus",
        name="Uranus",
        kind="planet",
        radius_km=25_362.0,
        mass_kg=86.8099e24,
        rotation_period_days=-0.71833,
        color_rgb=(131, 210, 213),
        axis_tilt_degrees=97.77,
        ring=RingSpec(1.55, 1.95, (155, 211, 214, 58)),
        atmosphere_rgba=(150, 232, 235, 26),
        orbital_elements=OrbitalElements(
            19.18916464,
            -0.00196176,
            0.04725744,
            -0.00004397,
            0.77263783,
            -0.00242939,
            313.23810451,
            428.48202785,
            170.95427630,
            0.40805281,
            74.01692503,
            0.04240589,
        ),
    ),
    BodySpec(
        key="neptune",
        name="Neptune",
        kind="planet",
        radius_km=24_622.0,
        mass_kg=102.4092e24,
        rotation_period_days=0.67125,
        color_rgb=(74, 111, 214),
        axis_tilt_degrees=28.32,
        atmosphere_rgba=(76, 124, 255, 28),
        orbital_elements=OrbitalElements(
            30.06992276,
            0.00026291,
            0.00859048,
            0.00005105,
            1.77004347,
            0.00035372,
            -55.12002969,
            218.45945325,
            44.96476227,
            -0.32241464,
            131.78422574,
            -0.00508664,
        ),
    ),
)


DWARF_BODIES: tuple[BodySpec, ...] = (
    BodySpec(
        key="ceres",
        name="Ceres",
        kind="dwarf",
        radius_km=469.7,
        mass_kg=9.38416e20,
        rotation_period_days=0.37809042,
        color_rgb=(124, 116, 105),
        axis_tilt_degrees=4.0,
        simple_orbit=SimpleOrbit(2.7675, 0.0758, 10.59, 1681.63, 35.0),
    ),
    BodySpec(
        key="pluto",
        name="Pluto",
        kind="dwarf",
        radius_km=1_188.3,
        mass_kg=1.30246e22,
        rotation_period_days=-6.3872,
        color_rgb=(181, 156, 132),
        axis_tilt_degrees=119.6,
        simple_orbit=SimpleOrbit(39.482, 0.2488, 17.16, 90_560.0, 238.0),
    ),
)


ASTEROID_BODIES: tuple[BodySpec, ...] = (
    BodySpec(
        key="vesta",
        name="4 Vesta",
        kind="asteroid",
        radius_km=261.385,
        mass_kg=2.59e20,
        rotation_period_days=0.2225886513,
        color_rgb=(165, 158, 145),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            2.361541280085,
            0.0,
            0.090167645047,
            0.0,
            7.144060599544,
            0.0,
            -2285.952307101792,
            9919.755919109353,
            255.239446921594,
            0.0,
            103.702298034214,
            0.0,
        ),
    ),
    BodySpec(
        key="ida",
        name="243 Ida",
        kind="asteroid",
        radius_km=16.0,
        mass_kg=1.0e17,
        rotation_period_days=0.1930833333,
        color_rgb=(134, 120, 103),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            2.862543414664,
            0.0,
            0.045548263774,
            0.0,
            1.130114887920,
            0.0,
            -1478.423544995568,
            7433.034958301208,
            437.336837642060,
            0.0,
            323.548316065356,
            0.0,
        ),
    ),
    BodySpec(
        key="mathilde",
        name="253 Mathilde",
        kind="asteroid",
        radius_km=26.4,
        mass_kg=1.033e17,
        rotation_period_days=17.4041666667,
        color_rgb=(92, 88, 84),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            2.646519093622,
            0.0,
            0.264370003489,
            0.0,
            6.740899232137,
            0.0,
            -1599.789084906811,
            8361.452964738417,
            337.092324880359,
            0.0,
            179.496020026610,
            0.0,
        ),
    ),
    BodySpec(
        key="eros",
        name="433 Eros",
        kind="asteroid",
        radius_km=8.42,
        mass_kg=6.69e15,
        rotation_period_days=0.2195833333,
        color_rgb=(154, 137, 115),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            1.458120998475,
            0.0,
            0.222835940707,
            0.0,
            10.828466513998,
            0.0,
            -4499.201117210529,
            20445.792647267102,
            483.199856249747,
            0.0,
            304.270102575332,
            0.0,
        ),
    ),
    BodySpec(
        key="gaspra",
        name="951 Gaspra",
        kind="asteroid",
        radius_km=6.1,
        mass_kg=0.0,
        rotation_period_days=0.2934166667,
        color_rgb=(148, 132, 111),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            2.210232960638,
            0.0,
            0.173420289601,
            0.0,
            4.105754340169,
            0.0,
            -2400.203362156037,
            10955.626599608888,
            383.024836437961,
            0.0,
            252.987864841208,
            0.0,
        ),
    ),
    BodySpec(
        key="bennu",
        name="101955 Bennu",
        kind="asteroid",
        radius_km=0.24222,
        mass_kg=7.329e10,
        rotation_period_days=0.1790025417,
        color_rgb=(116, 108, 98),
        axis_tilt_degrees=0.0,
        orbital_elements=OrbitalElements(
            1.126391025895,
            0.0,
            0.203745076242,
            0.0,
            6.034943770248,
            0.0,
            -3142.285595919938,
            30113.450820877431,
            68.283927036539,
            0.0,
            2.060866195696,
            0.0,
        ),
    ),
    # JPL SBDB osculating elements at JD 2461200.5, with the mean longitude
    # expressed at J2000 for the fallback outside the Horizons kernel.
    BodySpec(
        key="lutetia", name="21 Lutetia", kind="asteroid",
        radius_km=49.0, mass_kg=0.1134 / 6.67430e-20,
        rotation_period_days=8.1655 / 24, color_rgb=(120, 120, 120),
        orbital_elements=OrbitalElements(
            2.434430742712361, 0, .1647703512177245, 0, 3.064452891064415, 0,
            284.0589785249863, 9477.595359963741, 330.7188353020827, 0, 80.83855721319993, 0,
        ),
    ),
    BodySpec(
        key="itokawa", name="25143 Itokawa", kind="asteroid",
        radius_km=.165, mass_kg=2.1e-9 / 6.67430e-20,
        rotation_period_days=12.132 / 24, color_rgb=(120, 120, 120),
        orbital_elements=OrbitalElements(
            1.324052284342771, 0, .2801776414987972, 0, 1.620940810523569, 0,
            276.29374422614, 23628.52414500103, 231.91539974083912, 0, 69.07449749929083, 0,
        ),
    ),
    BodySpec(
        key="ryugu", name="162173 Ryugu", kind="asteroid",
        radius_km=.448, mass_kg=3.00e-8 / 6.67430e-20,
        rotation_period_days=7.63262 / 24, color_rgb=(74, 74, 74),
        orbital_elements=OrbitalElements(
            1.190918932702464, 0, .1910730046480051, 0, 5.866442486408568, 0,
            42.80408417774288, 27699.440649483433, 102.8987062114334, 0, 251.2897123995624, 0,
        ),
    ),
    BodySpec(
        key="steins", name="2867 Steins", kind="asteroid",
        radius_km=2.58, mass_kg=0.0,
        rotation_period_days=6.049 / 24, color_rgb=(177, 177, 177),
        orbital_elements=OrbitalElements(
            2.363141776987294, 0, .1467867767199327, 0, 9.9247485385748, 0,
            122.47817307514629, 9909.680021244842, 306.7307409185095, 0, 55.2936189517901, 0,
        ),
    ),
    # Volume-equivalent radii derived from the archived radar meshes.
    BodySpec(
        key="kleopatra", name="216 Kleopatra", kind="asteroid",
        radius_km=61.110660, mass_kg=0.0, rotation_period_days=5.385280 / 24,
        color_rgb=(114, 114, 114),
        orbital_elements=OrbitalElements(
            2.795272753074668, 0, .2501676832686795, 0, 13.11552664581115, 0,
            58.63259544582115, 7702.966544359606, 35.07961041336557, 0, 215.3098461839713, 0,
        ),
    ),
    BodySpec(
        key="toutatis", name="4179 Toutatis", kind="asteroid",
        radius_km=1.223992, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(115, 115, 115),
        orbital_elements=OrbitalElements(
            2.543047155641573, 0, .6246302247178447, 0, .4480836624628189, 0,
            342.09910831874686, 8876.92761358011, 43.2270183768826, 0, 125.3654799655549, 0,
        ),
    ),
    BodySpec(
        key="arrokoth", name="486958 Arrokoth", kind="asteroid",
        radius_km=20.0, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(156, 106, 91),
        # JPL Horizons heliocentric osculating elements at J2000.
        orbital_elements=OrbitalElements(
            44.07371296, 0, 0.0397168438, 0, 2.44839898, 0,
            266.73304519, 123.03391401, 348.64566128, 0, 159.20278222, 0,
        ),
    ),
    BodySpec(
        key="geographos", name="1620 Geographos", kind="asteroid",
        radius_km=1.29879118, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(175, 175, 175),
        orbital_elements=OrbitalElements(
            1.24580362270943, 0, 0.33551777757808, 0, 13.3367550603529, 0,
            244.930787500712, 25889.2765301753, 254.163934665608, 0, 337.134866298972, 0,
        ),
    ),
    BodySpec(
        key="bacchus", name="2063 Bacchus", kind="asteroid",
        radius_km=0.318603409, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(149, 149, 149),
        orbital_elements=OrbitalElements(
            1.07750077173387, 0, 0.349230985932874, 0, 9.43222263933031, 0,
            270.856338693031, 32186.0671984755, 88.414838975786, 0, 33.0224351721935, 0,
        ),
    ),
    BodySpec(
        key="castalia", name="4769 Castalia", kind="asteroid",
        radius_km=0.542237546, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(104, 104, 104),
        orbital_elements=OrbitalElements(
            1.06308849137437, 0, 0.483175801578995, 0, 8.8851904492414, 0,
            188.465385362249, 32842.7998403603, 86.9514863696591, 0, 325.49914101028, 0,
        ),
    ),
    BodySpec(
        key="golevka", name="6489 Golevka", kind="asteroid",
        radius_km=0.264994008, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(130, 130, 130),
        orbital_elements=OrbitalElements(
            2.4743784742261, 0, 0.619093911262577, 0, 2.26061219224534, 0,
            296.233352650763, 9249.00693705182, 278.332283601931, 0, 208.551948750663, 0,
        ),
    ),
    BodySpec(
        key="ky26", name="1998 KY26", kind="asteroid",
        # Santana-Ros et al. (2025), 11 +/- 2 m and 5.35 min.
        radius_km=.0055, mass_kg=0.0, rotation_period_days=5.3516 / 1440,
        color_rgb=(228, 228, 228),
        orbital_elements=OrbitalElements(
            1.22885981185905, 0, 0.200049822586221, 0, 1.49113138773007, 0,
            293.930773908007, 26426.5692800051, 294.185450550528, 0, 84.1821764999898, 0,
        ),
    ),
    BodySpec(
        key="ml14", name="52760 (1998 ML14)", kind="asteroid",
        radius_km=0.496060767, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(125, 125, 125),
        orbital_elements=OrbitalElements(
            2.40779640002228, 0, 0.623885674110855, 0, 2.42698549301735, 0,
            117.208036101456, 9635.28704632515, 358.985350081526, 0, 338.652767450771, 0,
        ),
    ),
    BodySpec(
        key="rashalom", name="2100 Ra-Shalom", kind="asteroid",
        radius_km=1.13986876, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(121, 121, 121),
        orbital_elements=OrbitalElements(
            0.832038095662327, 0, 0.436499569805015, 0, 15.7591021946234, 0,
            16.650407250836, 47432.8785611415, 166.842869832495, 0, 170.761374685009, 0,
        ),
    ),
    BodySpec(
        key="mithra", name="4486 Mithra", kind="asteroid",
        radius_km=0.845599768, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(177, 177, 177),
        orbital_elements=OrbitalElements(
            2.20524472633666, 0, 0.659849728257546, 0, 3.02960332734822, 0,
            201.880227927552, 10992.8198353925, 251.463990435249, 0, 82.1637660462902, 0,
        ),
    ),
    BodySpec(
        key="nereus", name="4660 Nereus", kind="asteroid",
        radius_km=0.16669294, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(234, 234, 234),
        orbital_elements=OrbitalElements(
            1.48511261197011, 0, 0.358743576825295, 0, 1.45354171052876, 0,
            53.1552713787441, 19890.9359587787, 112.66236654069, 0, 313.105557499926, 0,
        ),
    ),
    BodySpec(
        key="sk92", name="10115 (1992 SK)", kind="asteroid",
        radius_km=0.50247037, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(182, 182, 182),
        orbital_elements=OrbitalElements(
            1.24851602445795, 0, 0.32488215503224, 0, 15.3184122207678, 0,
            49.3540378183179, 25804.9556672453, 242.595052661402, 0, 8.86900833652135, 0,
        ),
    ),
    BodySpec(
        key="wt24", name="33342 (1998 WT24)", kind="asteroid",
        radius_km=0.207658785, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(253, 253, 253),
        orbital_elements=OrbitalElements(
            0.718698114279611, 0, 0.417632334135359, 0, 7.36842109321953, 0,
            28.0649743536469, 59084.6327529974, 249.169666399332, 0, 81.6575529594556, 0,
        ),
    ),
    BodySpec(
        key="yorp", name="54509 YORP", kind="asteroid",
        radius_km=0.0563884957, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(125, 125, 125),
        orbital_elements=OrbitalElements(
            1.0058920794812, 0, 0.229983985206545, 0, 1.59935532438988, 0,
            89.7043109013757, 35683.4811367981, 197.170244915544, 0, 278.183610820972, 0,
        ),
    ),
    BodySpec(
        key="ev5", name="341843 (2008 EV5)", kind="asteroid",
        radius_km=0.202607808, mass_kg=0.0, rotation_period_days=0.0,
        color_rgb=(124, 124, 124),
        orbital_elements=OrbitalElements(
            0.959766615732392, 0, 0.0828913523456423, 0, 7.44786488863473, 0,
            260.457561482275, 38286.5152166982, 329.118553105274, 0, 93.1879207482954, 0,
        ),
    ),
    BodySpec(
        key="psyche", name="16 Psyche", kind="asteroid",
        radius_km=113.186909, mass_kg=1.601 / 6.67430e-20,
        rotation_period_days=4.195948 / 24, color_rgb=(117, 117, 117),
        orbital_elements=OrbitalElements(
            2.925720466462538, 0, .1349324738201893, 0, 3.098749116151128, 0,
            358.13179556953673, 7193.579603981599, 20.008064205339224, 0, 149.9753859305033, 0,
        ),
    ),
    BodySpec(
        key="betulia", name="1580 Betulia", kind="asteroid",
        radius_km=2.69490927, mass_kg=0.0, rotation_period_days=6.13836 / 24,
        color_rgb=(97, 97, 97),
        orbital_elements=OrbitalElements(
            2.19475815079975, 0, 0.487636671923554, 0, 52.1906441101896, 0,
            315.99821118654, 11071.699568517, 221.928090042857, 0, 62.2208360199816, 0,
        ),
    ),
    BodySpec(
        key="hw1", name="8567 (1996 HW1)", kind="asteroid",
        radius_km=1.01158877, mass_kg=0.0, rotation_period_days=8.76243 / 24,
        color_rgb=(132, 132, 132),
        orbital_elements=OrbitalElements(
            2.04553942890542, 0, 0.4490435144687, 0, 8.44930485824876, 0,
            3.19446307414955, 12305.0254345889, 354.371509407093, 0, 177.088737892221, 0,
        ),
    ),
    BodySpec(
        key="da1950", name="29075 (1950 DA)", kind="asteroid",
        radius_km=.649114124, mass_kg=0.0,
        rotation_period_days=2.1216 / 24, color_rgb=(92, 92, 92),
        orbital_elements=OrbitalElements(
            1.698452772804431, 0, .507568426265487, 0, 12.15583902281257, 0,
            12.438084330016409, 16263.502674420744, 221.36716827595512, 0, 356.5443018677842, 0,
        ),
    ),
)


COMET_BODIES: tuple[BodySpec, ...] = (
    BodySpec(
        key="67p",
        name="67P/Churyumov-Gerasimenko",
        kind="comet",
        radius_km=1.7,
        mass_kg=6.622e-7 / 6.67430e-20,
        rotation_period_days=0.0,
        color_rgb=(86, 83, 78),
        # Horizons osculating elements at JD 2457305.5, re-expressed at J2000
        # for the approximate trajectory when the SPK is outside coverage.
        orbital_elements=OrbitalElements(
            3.4622494901, 0.0, .6409081309, 0.0, 7.0402949375, 0.0,
            -809.5122237554, 5588.004639225, 62.9338234738, 0.0, 50.1355737716, 0.0,
        ),
    ),
    BodySpec(
        key="wild2", name="81P/Wild 2", kind="comet",
        radius_km=2.0, mass_kg=0.0, rotation_period_days=0.0, color_rgb=(65, 65, 65),
        orbital_elements=OrbitalElements(
            3.449745576963111, 0, .5373989073846863, 0, 3.237004173608168, 0,
            328.1331203786265, 5618.413497699442, 177.83545170120587, 0, 136.1102208500619, 0,
        ),
    ),
    BodySpec(
        key="hartley2", name="103P/Hartley 2", kind="comet",
        radius_km=.8, mass_kg=0.0, rotation_period_days=0.0, color_rgb=(72, 72, 72),
        orbital_elements=OrbitalElements(
            3.475652487146584, 0, .6935978573940613, 0, 13.59946797122405, 0,
            159.90549614462157, 5555.712684096956, 41.06401817509641, 0, 219.7421743331336, 0,
        ),
    ),
    BodySpec(
        key="tempel1", name="9P/Tempel 1", kind="comet",
        radius_km=3.0, mass_kg=0.0, rotation_period_days=0.0, color_rgb=(79, 79, 79),
        orbital_elements=OrbitalElements(
            3.146093060556979, 0, .509695954322409, 0, 10.47345884586652, 0,
            257.95758239544045, 6451.147196087292, 247.95104002413655, 0, 68.75311527942465, 0,
        ),
    ),
)


MOONS: tuple[MoonSpec, ...] = (
    MoonSpec("moon", "Moon", "earth", 1_737.4, 7.342e22, 384_400.0, 27.321661, (190, 190, 185), 12.0, 5.14),
    MoonSpec("phobos", "Phobos", "mars", 11.3, 1.0659e16, 9_376.0, 0.31891, (142, 128, 112), 45.0, 1.1),
    MoonSpec("deimos", "Deimos", "mars", 6.2, 1.4762e15, 23_463.0, 1.26244, (128, 119, 106), 160.0, 1.8),
    MoonSpec("io", "Io", "jupiter", 1_821.6, 8.9319e22, 421_700.0, 1.769, (236, 209, 92), 0.0, 0.04),
    MoonSpec("europa", "Europa", "jupiter", 1_560.8, 4.7998e22, 671_100.0, 3.551, (205, 194, 174), 70.0, 0.47),
    MoonSpec("ganymede", "Ganymede", "jupiter", 2_634.1, 1.4819e23, 1_070_400.0, 7.155, (164, 143, 119), 150.0, 0.2),
    MoonSpec("callisto", "Callisto", "jupiter", 2_410.3, 1.0759e23, 1_882_700.0, 16.689, (126, 118, 103), 230.0, 0.2),
    MoonSpec("pan", "Pan", "saturn", 14.0, .00028 / 6.67430e-20, 133_600.0, .575051,
             (175, 174, 171), 146.6, 0.0),
    MoonSpec("daphnis", "Daphnis", "saturn", 3.8, 0.0, 136_500.0, .594080,
             (175, 174, 171), 153.6, 0.0),
    MoonSpec("atlas", "Atlas", "saturn", 15.1, .00037 / 6.67430e-20, 137_700.0, .604602,
             (175, 174, 171), 289.1, 0.0),
    MoonSpec("prometheus", "Prometheus", "saturn", 43.1, .01071 / 6.67430e-20, 139_400.0, .615878,
             (175, 174, 171), 135.4, 0.0),
    MoonSpec("pandora", "Pandora", "saturn", 40.6, .00926 / 6.67430e-20, 141_700.0, .631369,
             (175, 174, 171), 123.9, 0.0),
    MoonSpec("janus", "Janus", "saturn", 89.2, .12662 / 6.67430e-20, 151_500.0, .697353,
             (175, 174, 171), 111.7, .2),
    MoonSpec("epimetheus", "Epimetheus", "saturn", 58.2, .03514 / 6.67430e-20, 151_400.0, .697012,
             (175, 174, 171), 197.2, .3),
    MoonSpec("mimas", "Mimas", "saturn", 198.2, 2.50349 / 6.67430e-20, 186_000.0, .942422, (200, 201, 200), 275.3, 1.6),
    MoonSpec("enceladus", "Enceladus", "saturn", 252.1, 1.0802e20, 238_020.0, 1.370, (215, 222, 226), 20.0, 0.0),
    MoonSpec("telesto", "Telesto", "saturn", 12.4, 0.0, 295_000.0, 1.887802,
             (195, 194, 190), 60.0, 1.2),
    MoonSpec("calypso", "Calypso", "saturn", 10.7, 0.0, 295_000.0, 1.887803,
             (195, 194, 190), 300.0, 1.5),
    MoonSpec("tethys", "Tethys", "saturn", 531.1, 41.21353 / 6.67430e-20, 295_000.0, 1.887802, (214, 214, 210), 0.0, 1.1),
    MoonSpec("dione", "Dione", "saturn", 561.4, 73.11607 / 6.67430e-20, 377_700.0, 2.736916, (205, 205, 202), 212.0, 0.0),
    MoonSpec("helene", "Helene", "saturn", 18.0, .00048 / 6.67430e-20, 377_600.0, 2.736916,
             (195, 194, 190), 272.0, .2),
    MoonSpec("rhea", "Rhea", "saturn", 763.8, 2.3065e21, 527_108.0, 4.518, (184, 178, 168), 92.0, 0.35),
    MoonSpec("titan", "Titan", "saturn", 2_574.7, 1.3452e23, 1_221_870.0, 15.945, (212, 148, 74), 180.0, 0.33),
    MoonSpec("hyperion", "Hyperion", "saturn", 135.0, .37049 / 6.67430e-20, 1_481_500.0, 21.276658,
             (181, 163, 145), 214.0, .6),
    MoonSpec("iapetus", "Iapetus", "saturn", 734.5, 1.8056e21, 3_560_850.0, 79.3215, (133, 127, 121), 260.0, 15.47),
    MoonSpec("phoebe", "Phoebe", "saturn", 106.5, .55479 / 6.67430e-20, 12_929_400.0, 550.303910,
             (99, 96, 93), 308.0, 175.2),
    MoonSpec("miranda", "Miranda", "uranus", 235.8, 6.59e19, 129_900.0, 1.413, (170, 176, 172), 40.0, 4.2),
    MoonSpec("ariel", "Ariel", "uranus", 578.9, 83.5 / 6.67430e-20, 190_929.0, 2.520379,
             (187, 186, 182), 193.5, 0.0),
    MoonSpec("umbriel", "Umbriel", "uranus", 584.7, 85.1 / 6.67430e-20, 265_986.0, 4.144177,
             (142, 141, 138), 253.0, .1),
    MoonSpec("titania", "Titania", "uranus", 788.9, 3.527e21, 435_910.0, 8.706, (165, 162, 155), 130.0, 0.1),
    MoonSpec("oberon", "Oberon", "uranus", 761.4, 3.014e21, 583_520.0, 13.463, (140, 136, 131), 240.0, 0.1),
    MoonSpec("larissa", "Larissa", "neptune", 96.0, .25484 / 6.67430e-20, 73_600.0, .5549,
             (122, 122, 122), 317.4, .2),
    MoonSpec("proteus", "Proteus", "neptune", 208.0, 2.58342 / 6.67430e-20, 117_700.0, 1.1229,
             (122, 122, 122), 355.5, .6),
    MoonSpec("triton", "Triton", "neptune", 1_353.4, 2.139e22, 354_759.0, -5.877, (187, 184, 176), 85.0, 156.9),
    MoonSpec("charon", "Charon", "pluto", 606.0, 1.586e21, 19_600.0, 6.387222, (161, 157, 152), 0.0, 112.0),
    MoonSpec("styx", "Styx", "pluto", 5.2, 0.0, 43_200.0, 20.16, (190, 190, 190), 320.6, 112.0),
    MoonSpec("nix", "Nix", "pluto", 18.0, 0.0015 / 6.67430e-20, 49_300.0, 24.85, (177, 177, 177), 9.6, 112.0),
    MoonSpec("kerberos", "Kerberos", "pluto", 6.0, 0.0, 58_300.0, 32.17, (177, 177, 177), 262.5, 112.0),
    MoonSpec("hydra", "Hydra", "pluto", 18.5, 0.0020 / 6.67430e-20, 65_200.0, 38.20, (212, 212, 212), 228.6, 112.0),
)


DART_BODIES = (
    BodySpec("didymos", "65803 Didymos", "asteroid", .45, 0., 0., (155, 155, 155)),
    BodySpec("dimorphos", "Dimorphos", "asteroid", .093, 0., 0., (155, 155, 155)),
)
SOLAR_BODIES: tuple[BodySpec, ...] = (SUN, *PLANETS, *DWARF_BODIES, *ASTEROID_BODIES, *COMET_BODIES, *DART_BODIES)
BODIES_BY_KEY = {body.key: body for body in SOLAR_BODIES}
MOONS_BY_PARENT: dict[str, tuple[MoonSpec, ...]] = {}
for moon in MOONS:
    MOONS_BY_PARENT.setdefault(moon.parent_key, ())
    MOONS_BY_PARENT[moon.parent_key] = (*MOONS_BY_PARENT[moon.parent_key], moon)
