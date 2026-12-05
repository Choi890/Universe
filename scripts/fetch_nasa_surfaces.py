"""Download the public source products used by the observed surfaces."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

import numpy as np
from PIL import Image, ImageChops, ImageFilter


ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
MOON_KIT = "https://svs.gsfc.nasa.gov/vis/a000000/a004700/a004720"
MOLA = "https://pds-geosciences.wustl.edu/mgs/urn-nasa-pds-mgs_mola_topography_derived/meg004"
SATURN_CASSINI = "science/Cassini_ISS_RGB_Saturn_global_color_map_original.fits"
GALAXY_ASSETS = (
    "https://raw.githubusercontent.com/Addey34/galaxy-3d/"
    "963a3a730434d78cb43d881d6a846f6bfee03f2f/public/assets"
)
OPAL_MAPS = {
    "jupiter": ("missions/hlsp", 32, 2025, "f395n-f502n-f631n", "ab"),
    "saturn": ("missions/hlsp", 32, 2025, "f395n-f502n-f631n", "ab"),
    "uranus": ("missions/hlsp", 32, 2024, "f657n-f547m-f467m", "ab"),
    "neptune": ("hlsps", 25, 2018, "f467m-f547m-f657n", "abc"),
}
URLS = {
    "science/phobos_275.bds": "https://naif.jpl.nasa.gov/pub/naif/EXOMARS2016/kernels/dsk/phobos_k275_dlr_v02.bds",
    "science/phobos_gaskell_512.bds": "https://naif.jpl.nasa.gov/pub/naif/EXOMARS2016/kernels/dsk/phobos_m003_gas_v01.bds",
    "science/phobos_viking_40ppd.tif": "https://planetarymaps.usgs.gov/mosaic/Phobos_Viking_Mosaic_40ppd_DLRcontrol.tif",
    "science/europa_galileo_voyager.tif": (
        "https://planetarymaps.usgs.gov/mosaic/Europa_Voyager_GalileoSSI_global_mosaic_500m.tif"
    ),
    "science/callisto_galileo_voyager.tif": (
        "https://planetarymaps.usgs.gov/mosaic/Callisto_Voyager_GalileoSSI_global_mosaic_1km.tif"
    ),
    "science/rhea_cassini_voyager.tif": "https://planetarymaps.usgs.gov/mosaic/Rhea_Cassini_Voyager_mosaic_global_417m.tif",
    "science/iapetus_cassini_voyager.tif": "https://planetarymaps.usgs.gov/mosaic/Iapetus_Cassini_Voyager_mosaic_global_783m.tif",
    "science/dione_cassini_voyager.tif": "https://planetarymaps.usgs.gov/mosaic/Dione_Cassini_Voyager_mosaic_global_154m.tif",
    "science/tethys_cassini.tif": "https://planetarymaps.usgs.gov/mosaic/Tethys_Cassini_mosaic_global_293m.tif",
    "science/mimas_pia14926.jpg": "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/PIA14926.jpg",
    "science/titan_pia22770.tif": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/PIA22770.tif"
    ),
    "textures/titan_cassini_visible.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/PIA06230.jpg"
    ),
    "textures/phobos_hirise.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia10/pia10369/PIA10369.jpg"
    ),
    "textures/deimos_hirise.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/1/PIA11826.jpg"
    ),
    "science/deimos_005.bds": "https://naif.jpl.nasa.gov/pub/naif/EXOMARS2016/kernels/dsk/deimos_k005_tho_v02.bds",
    "science/eros_near_512.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/dsk/asteroids/eros/near-a-msi-5-erosshape-v1_0_512q.bds"
    ),
    "science/eros_near_64.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/dsk/asteroids/eros/near-a-msi-5-erosshape-v1_0_64q.bds"
    ),
    "science/ceres_dawn_256.bds": "https://naif.jpl.nasa.gov/pub/naif/DAWN/kernels/dsk/dawn_ceres_grv_icq0256_v2.bds",
    "science/vesta_dawn_256.bds": "https://naif.jpl.nasa.gov/pub/naif/DAWN/kernels/dsk/dawn_vesta_grv_icq0256_v1.bds",
    "textures/charon.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia19/pia19866/PIA19866.jpg"
    ),
    SATURN_CASSINI: "https://atmos.nmsu.edu/PDS/data/PDS4/co_iss_global-maps/data_derived/"
    "Cassini_ISS_RGB_Saturn_global_color_map_original.fits",
    "science/uranus_voyager_colors.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia00/pia00032/PIA00032.jpg"
    ),
    "science/pck00011.tpc": "https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc",
    "science/mercury_mdis.png": (
        "https://upload.wikimedia.org/wikipedia/commons/0/04/"
        "Mercury_-_complete_mono_basemap_2500mpp_equirectangular.png"
    ),
    "science/cassini_rings.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/0/PIA06175-1.jpg"
    ),
    "textures/neptune_voyager.png": (
        "https://assets.science.nasa.gov/content/dam/science/missions/webb/science/2020/02/"
        "STScI-01EVSTT4S1TW8QH9QCE3YPGF6T.png"
    ),
    "science/hera_dimorphos_crater.webp": (
        "https://media.esa.int/global/public/common/misc/2026/12/402940/"
        "image-thumb__402940__fit_large/shadow-dimorphos.a072388f.webp"
    ),
    "textures/sun_hmi_source.jpg": (
        "https://sdo.gsfc.nasa.gov/assets/img/browse/2026/09/13/20260913_001038_4096_HMII.jpg"
    ),
    "science/ldem_4.tif": f"{MOON_KIT}/ldem_4.tif",
    "science/ldem_16_uint.tif": f"{MOON_KIT}/ldem_16_uint.tif",
    "science/megr90n000cb.img": f"{MOLA}/megr90n000cb.img",
    "science/megr90n000cb.xml": f"{MOLA}/megr90n000cb.xml",
    "science/megr90n000eb.img": f"{MOLA.replace('meg004', 'meg016')}/megr90n000eb.img",
    "science/megr90n000eb.xml": f"{MOLA.replace('meg004', 'meg016')}/megr90n000eb.xml",
    "textures/moon_lroc.jpg": f"{MOON_KIT}/lroc_color_2k.jpg",
    "textures/venus_magellan.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/cds/3d/resources/image/venus/Venus.jpg"
    ),
    "science/pluto_color_mapmosaic.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/l/pluto_color_mapmosaic.jpg"
    ),
    "models/moons/phobos.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/mars/resources/gltf_files/24878_Phobos_1_1000.glb"
    ),
    "models/moons/hyperion.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/h/Hyperion_1_1000.glb"
    ),
    "models/moons/mimas.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/m/Mimas_1_1000.glb"
    ),
    "models/moons/deimos.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/mars/resources/gltf_files/24879_Deimos_1_1000.glb"
    ),
    "models/ceres/Ceres_1_1000.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/c/Ceres_1_1000.glb"
    ),
    "textures/ceres_nasa.jpg": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/c/ceres_th.jpg"
    ),
    "models/asteroids/ida/ida_shape_2k.glb": f"{GALAXY_ASSETS}/models/ida/ida_shape_2k.glb",
    "models/asteroids/arrokoth/arrokoth.glb": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/a/Arrokoth.glb"
    ),
    "textures/arrokoth_mvic.png": (
        "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/c/CA06_deconvolved.png"
    ),
    "textures/didymos_draco.png": (
        "https://www.nasa.gov/wp-content/uploads/2022/09/both_dart_0401929889_03770_01_iof_imagedisplay-final.png"
    ),
    "textures/dimorphos_draco.png": (
        "https://www.nasa.gov/wp-content/uploads/2022/09/all_dimorphos_dart_0401930040_12262_01_iof_imagedisplay-final.png"
    ),
    "science/mu69_porter_2024_v01.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/pds/data/nh-j_p_ss-spice-6-v1.0/"
        "nhsp_1000/data/dsk/mu69_porter_2024_v01.bds"
    ),
    "science/didymos_g_09309mm_spc_0000n00000_v003.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/spice_kernels/"
        "dsk/didymos_g_09309mm_spc_0000n00000_v003.bds"
    ),
    "science/didymos_g_02329mm_spc_0000n00000_v003.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/spice_kernels/"
        "dsk/didymos_g_02329mm_spc_0000n00000_v003.bds"
    ),
    "science/dimorphos_g_01940mm_spc_0000n00000_v004.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/spice_kernels/"
        "dsk/dimorphos_g_01940mm_spc_0000n00000_v004.bds"
    ),
    "science/dimorphos_g_00487mm_spc_0000n00000_v004.bds": (
        "https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/spice_kernels/"
        "dsk/dimorphos_g_00487mm_spc_0000n00000_v004.bds"
    ),
    "models/asteroids/mathilde/mathilde_shape_2k.glb": f"{GALAXY_ASSETS}/models/mathilde/mathilde_shape_2k.glb",
    "models/asteroids/bennu/bennu_shape_4k.glb": f"{GALAXY_ASSETS}/models/bennu/bennu_shape_4k.glb",
    "textures/bennu_ocams.jpg": (
        "https://svs.gsfc.nasa.gov/vis/a000000/a005000/a005069/"
        "Bennu_global_FB34_FB56_ShapeV28_GndControl_MinnaertPhase30_PAN_8bit_print.jpg"
    ),
    "textures/ida_galileo.jpg": f"{GALAXY_ASSETS}/textures/ida/ida_surface_2k.jpg",
}
for moon in ("pan", "atlas", "daphnis", "janus", "epimetheus", "prometheus", "pandora",
             "helene", "telesto", "calypso", "hyperion"):
    URLS[f"models/moons/{moon}.obj"] = (
        f"https://sbn.psi.edu/pds/shape-models/files/SATURN_SMALL_MOONS/{moon}_30k_plt.tab.obj"
    )
for pia in (21436, 21449):
    URLS[f"textures/cassini_pia{pia}.jpg"] = (
        f"https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia21/pia{pia}/PIA{pia}.jpg"
    )

URLS["textures/cassini_pia21056.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/2/PIA21056.jpg"
)

URLS["textures/cassini_pia12714.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/PIA12714.jpg"
)
URLS["textures/cassini_pia21335.png"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/2/PIA21335_full.png"
)

URLS["textures/cassini_pia17207.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/p/i/a/1/PIA17207.jpg"
)
URLS["textures/cassini_pia21055.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia21/pia21055/PIA21055.jpg"
)

for pia in ("09015", "07702", "12598"):
    URLS[f"textures/cassini_pia{pia}.jpg"] = (
        f"https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia{pia[:2]}/pia{pia}/PIA{pia}.jpg"
    )

for moon in ("phoebe", "mimas", "dione", "tethys"):
    URLS[f"models/moons/{moon}.obj"] = (
        f"https://sbn.psi.edu/pds/shape-models/files/{moon}/{moon}_ver64q.tab.obj"
    )
URLS["textures/cassini_pia18411.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia18/pia18411/PIA18411.jpg"
)
URLS["textures/cassini_pia14660.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia14/pia14660/PIA14660.jpg"
)
URLS["textures/cassini_pia07740.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia07/pia07740/PIA07740.jpg"
)
URLS["textures/proteus_voyager.jpg"] = "https://science.nasa.gov/wp-content/uploads/2023/05/pia03149-copy.jpg"

URLS["science/phoebe_cassini.img"] = (
    "https://planetarydata.jpl.nasa.gov/img/data/carto/coiss_3001/data/images/SP_1M_0_0_SIMP.IMG"
)

URANIAN_MOONS = ("ariel", "umbriel", "titania", "oberon", "miranda")
for index, moon in enumerate(URANIAN_MOONS, start=1):
    URLS[f"science/{moon}_voyager.tif"] = f"https://maps.jpl.nasa.gov/tmaps/pix/ura{index}vuu2.tif"

URLS["science/m31_heic1112f.jpg"] = (
    "https://cdn.esahubble.org/archives/images/publicationjpg/heic1112f.jpg"
)

URLS["science/67p_rosetta_199k.bds"] = (
    "https://naif.jpl.nasa.gov/pub/naif/ROSETTA/kernels/dsk/ROS_CG_K199_OSPCLPS_N_V1.BDS"
)
URLS["science/67p_rosetta_6k.bds"] = (
    "https://naif.jpl.nasa.gov/pub/naif/ROSETTA/kernels/dsk/ROS_CG_K006_OSPCLPS_N_V2.BDS"
)
for asteroid, filename in {
    "toutatis": "4179toutatis2.tab.obj",
    "geographos": "1620geographos.tab.obj",
    "bacchus": "2063bacchus.tab.obj",
    "castalia": "4769castalia.tab.obj",
    "golevka": "6489golevka.tab.obj",
    "ky26": "1998ky26.tab.obj",
    "ml14": "52760.tab.obj",
}.items():
    URLS[f"models/asteroids/{asteroid}/{asteroid}.obj"] = (
        f"https://sbn.psi.edu/pds/shape-models/files/RADAR/{filename}"
    )
for asteroid, filename in {
    "rashalom": "a2100rashalom.obj",
    "da1950": "a29075_1950da_retrogrademodel.obj",
    "mithra": "a4486mithra.obj",
    "nereus": "a4660nereus.obj",
    "sk92": "a10115_1992sk.obj",
    "wt24": "a33342_1998wt24.obj",
    "yorp": "a54509_yorp.obj",
    "ev5": "a341843_2008ev5.obj",
}.items():
    URLS[f"models/asteroids/{asteroid}/{asteroid}.obj"] = (
        f"https://sbn.psi.edu/pds/shape-models/files/obj/{filename}"
    )
URLS["models/asteroids/kleopatra/kleopatra.obj"] = (
    "https://echo.jpl.nasa.gov/asteroids/shapes/kleo.v2.7.1148.mod.wf"
)
URLS["models/asteroids/psyche/psyche.obj"] = (
    "https://echo.jpl.nasa.gov/asteroids/shapes/psyche.v.final.mod.wf"
)
URLS["models/asteroids/betulia/betulia.obj"] = (
    "https://echo.jpl.nasa.gov/asteroids/shapes/betulia.obj"
)
URLS["models/asteroids/hw1/hw1.obj"] = (
    "https://echo.jpl.nasa.gov/asteroids/shapes/1996hw1.obj"
)
URLS["models/asteroids/steins/steins.obj"] = (
    "https://sbn.psi.edu/pds/shape-models/files/steins/steins.obj"
)
URLS["models/asteroids/ryugu/ryugu.obj"] = (
    "https://data.darts.isas.jaxa.jp/pub/hayabusa2/paper/Watanabe_2019/SHAPE_SFM_49k_v20180804.obj"
)
URLS["textures/ryugu_hayabusa2.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/cds/apod/apod/2018/august/Ryugu_Hayabusa2_1024.jpg"
)
URLS["science/ryugu_onc_normal_albedo.tif"] = (
    "https://data.darts.isas.jaxa.jp/pub/hayabusa2/map_product/"
    "05_ONC_Normal_Albedo_v-band/v-band_Normal_albedo_map.tif"
)
URLS["models/asteroids/itokawa/itokawa.obj"] = (
    "https://sbn.psi.edu/pds/shape-models/files/itokawa/ver64q.tab.obj"
)
URLS["textures/itokawa_hayabusa.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/cds/apod/apod/2026/june/itokawa07_hayabusa_1080.jpg"
)
URLS["models/asteroids/lutetia/lutetia.obj"] = (
    "https://sbn.psi.edu/pds/shape-models/files/lutetia/lutetia_003k_cart.obj"
)
for comet, filename in {
    "wild2": "wild2_cart_full.tab.obj",
    "hartley2": "hartley2_2012_cart.obj",
    "tempel1": "tempel1_2012_cart.obj",
}.items():
    URLS[f"models/comets/{comet}.obj"] = f"https://sbn.psi.edu/pds/shape-models/files/{comet}/{filename}"
URLS["models/comets/67p.obj"] = (
    "https://sbn.psi.edu/pds/shape-models/files/67P/cg_mspcd_shap2_006k_cart.obj"
)
URLS["textures/rosetta_pia18419.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/pia18/pia18419/PIA18419.jpg"
)

for picture in ("PIA05578", "PIA13624", "PIA13860"):
    lower = picture.lower()
    URLS[f"textures/comet_{lower}.jpg"] = (
        "https://assets.science.nasa.gov/content/dam/science/psd/photojournal/pia/"
        f"{lower[:5]}/{lower}/{picture}.jpg"
    )

MARS_TILE_URL = "https://mars.asu.edu/data/mdim_color/large"
MARS_TILES = tuple(f"mars45{hemisphere}{longitude}.png"
                  for hemisphere in ("n", "s") for longitude in ("225", "315", "045", "135"))
URLS.update({f"science/viking/{tile}": f"{MARS_TILE_URL}/{tile}" for tile in MARS_TILES})
URLS["science/lroc_color_8k.tif"] = f"{MOON_KIT}/lroc_color_16bit_srgb_8k.tif"
URLS["science/earth_blue_marble.jpg"] = (
    "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/"
    "bmng-topography-bathymetry/december/world.topo.bathy.200412.3x21600x10800.jpg"
)
URLS["science/io_usgs.tif"] = (
    "https://planetarymaps.usgs.gov/mosaic/Io_GalileoSSI-Voyager_Global_Mosaic_ClrMerge_1km.tif"
)
URLS["science/ganymede_usgs.tif"] = (
    "https://planetarymaps.usgs.gov/mosaic/Ganymede_Voyager_GalileoSSI_Global_ClrMosaic_1435m.tif"
)
AKATSUKI = "https://data.darts.isas.jaxa.jp/pub/pds3/extras/vco_uvi_l3_v1.1/vcouvi_7010/data/l3b/netcdf"
VENUS_MAPS = (
    ("r0233", "20221213_030445"),
    ("r0235", "20221229_190447"),
    ("r0235", "20230104_070336"),
    ("r0238", "20230130_190445"),
    ("r0238", "20230203_190445"),
    ("r0240", "20230221_200447"),
    ("r0243", "20230326_080444"),
)
VENUS_FILES = tuple(f"{orbit}/uvi_{stamp}_365_l3b_v21.nc" for orbit, stamp in VENUS_MAPS)
URLS.update({f"science/akatsuki/{path}": f"{AKATSUKI}/{path}" for path in VENUS_FILES})
for planet, (archive, cycle, year, filters, rotations) in OPAL_MAPS.items():
    for rotation in rotations:
        URLS[f"science/opal/{planet}-{year}{rotation}.tif"] = (
            f"https://archive.stsci.edu/{archive}/opal/cycle{cycle}/{planet}/"
            f"hlsp_opal_hst_wfc3-uvis_{planet}-{year}{rotation}_{filters}_v1_globalmap.tif"
        )


def download(item: tuple[str, str]) -> None:
    relative_path, url = item
    destination = ASSET_DIR / relative_path
    if destination.is_file() and destination.stat().st_size:
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        request = Request(url, headers={"User-Agent": "UniverseSurfaceFetcher/1.0 (NASA mission imagery)"})
        with urlopen(request, timeout=60) as response:
            if response.headers.get_content_type() == "text/html":
                raise ValueError(f"Expected a data file from {url}")
            with NamedTemporaryFile(dir=destination.parent, delete=False) as output:
                temporary = Path(output.name)
                shutil.copyfileobj(response, output)
        if not temporary.stat().st_size:
            raise ValueError(f"Empty response from {url}")
        temporary.replace(destination)
        print(f"Downloaded {relative_path}")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def assemble_opal_texture(planet: str, year: int, rotations: str) -> None:
    maps = []
    for rotation in rotations:
        with Image.open(ASSET_DIR / "science" / "opal" / f"{planet}-{year}{rotation}.tif") as image:
            rgb = np.asarray(image.convert("RGB"))
            # The 721 × 361 products include both longitude endpoints and both poles.
            maps.append(rgb[:-1, :-1] if image.size == (721, 361) else rgb)

    if planet in {"saturn", "uranus", "neptune"}:
        surface = visible_light_cloud_map(planet, maps)
        Image.fromarray(surface).save(ASSET_DIR / "textures" / f"{planet}_opal.png")
        if planet == "uranus":
            uranus_true_color_image().save(ASSET_DIR / "textures" / "uranus_true_color.jpg", quality=96)
        return

    surface = np.zeros_like(maps[0])
    observed = np.zeros(surface.shape[:2], dtype=bool)
    for rgb in maps:
        valid = (rgb.min(axis=2) > 20) & (np.ptp(rgb, axis=2) < 155)
        fill = valid & ~observed
        surface[fill] = rgb[fill]
        observed |= valid
    observed &= observed.mean(axis=1)[:, None] > 0.72
    row_counts = observed.sum(axis=1)
    observed_rows = np.flatnonzero(row_counts)
    if not observed_rows.size:
        raise ValueError(f"No usable OPAL pixels for {planet}")
    # Use the mean observed color at each latitude for gaps and extend it to the poles.
    row_colors = (surface * observed[:, :, None]).sum(axis=1)[observed_rows] / row_counts[observed_rows, None]
    latitudes = np.arange(surface.shape[0])
    filled_colors = np.stack(
        [np.interp(latitudes, observed_rows, channel) for channel in row_colors.T], axis=1
    ).round().astype(np.uint8)
    coverage = coverage_confidence(observed, 3)
    surface = filled_colors[:, None, :] + (surface.astype(float) - filled_colors[:, None, :]) * coverage[:, :, None]
    surface = surface.round().astype(np.uint8)
    Image.fromarray(surface).save(ASSET_DIR / "textures" / f"{planet}_opal.png")


def coverage_confidence(mask: np.ndarray, blur: int) -> np.ndarray:
    margin = 4 * blur
    wrapped = np.pad(mask.astype(np.uint8) * 255, ((0, 0), (margin, margin)), mode="wrap")
    confidence = np.asarray(Image.fromarray(wrapped).filter(ImageFilter.GaussianBlur(blur)))[:, margin:-margin] / 255
    return confidence * mask


def uranus_true_color_image() -> Image.Image:
    with Image.open(ASSET_DIR / "science" / "uranus_voyager_colors.jpg") as image:
        # PIA00032 puts the true-color disk at left and the false-color disk at right.
        return image.convert("RGB").crop((0, 0, image.width // 2, image.height))


def visible_light_cloud_map(planet: str, maps: list[np.ndarray]) -> np.ndarray:
    # Masks exclude partially covered channels and Saturn's ring occultation.
    threshold = {"saturn": 58, "uranus": 45, "neptune": 45}[planet]
    channels = np.stack(maps).astype(np.float32)
    valid = (channels.min(axis=3) > threshold) & (np.ptp(channels, axis=3) < 125)
    if planet == "uranus":
        # A patch with only one or two filters cannot represent a cloud feature.
        # Reject their resampled fringes as well as the missing pixels themselves.
        covered = valid.copy()
        for axis in (1, 2):
            valid &= np.roll(covered, 2, axis=axis) & np.roll(covered, -2, axis=axis)
    samples = valid.sum(axis=0)
    luma = channels @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    combined = (luma * valid).sum(axis=0) / np.maximum(samples, 1)
    usable = samples > 0
    usable[usable.mean(axis=1) < 0.75] = False
    if planet == "saturn":
        # The 2025 previews retain a partially masked ring crossing around 2°N.
        latitude_degrees = 90 - (np.arange(len(usable)) + 0.5) * 180 / len(usable)
        usable[(latitude_degrees > -0.3) & (latitude_degrees < 4.8)] = False
    covered = np.flatnonzero(usable.any(axis=1))
    if not covered.size:
        raise ValueError(f"No unoccluded OPAL coverage for {planet}")

    rows = np.arange(combined.shape[0])
    filled = np.empty_like(combined)
    row_means = np.interp(
        rows, covered, (combined * usable).sum(axis=1)[covered] / usable.sum(axis=1)[covered]
    )
    for x in range(combined.shape[1]):
        known = usable[:, x]
        filled[:, x] = np.interp(rows, rows[known], combined[known, x]) if known.any() else row_means
    polar_distance = np.maximum(covered[0] - rows, rows - covered[-1])
    polar_blend = np.clip(polar_distance / 12, 0, 1)[:, None]
    filled = filled * (1 - polar_blend) + row_means[:, None] * polar_blend
    if planet == "uranus":
        # Only keep conservative local contrast near the edges of the Hubble
        # footprint. The latitude profile carries the broad visible bands.
        deviation = np.clip(filled - row_means[:, None], -13, 13)
        filled = row_means[:, None] + deviation * coverage_confidence(usable, 5)
    elif planet == "neptune":
        # Fade near poorly covered longitudes to avoid dragging narrow
        # preprocessed image edges all the way toward the pole.
        mask = np.pad(usable.astype(np.uint8) * 255, ((0, 0), (16, 16)), mode="wrap")
        confidence = np.asarray(Image.fromarray(mask).filter(ImageFilter.GaussianBlur(5)))[:, 16:-16] / 255
        filled = row_means[:, None] + (filled - row_means[:, None]) * confidence

    # Keep measured cloud contrast and use approximate visible-light colors.
    latitude = np.cos(np.linspace(0, np.pi, len(rows)))[:, None, None]
    if planet == "saturn":
        base = np.array([237, 213, 173]) + latitude**2 * np.array([-29, -10, 7])
        color = base + 0.84 * (filled[:, :, None] - 180)
    elif planet == "uranus":
        true_color = uranus_true_color_image()
        w, h = true_color.size
        disk_center = np.asarray(true_color.crop((w * 2 // 5, h * 2 // 5, w * 3 // 5, h * 3 // 5)))
        palette = np.median(disk_center, axis=(0, 1))
        # Only the Hubble luminance residual modulates the Voyager palette.
        # Longitude must become immaterial at the two poles.
        polar_fade = np.clip(np.sin(np.linspace(0, np.pi, len(rows))) / 0.12, 0, 1)[:, None]
        filled = row_means[:, None] + (filled - row_means[:, None]) * polar_fade
        color = palette + 0.29 * (filled[:, :, None] - np.median(row_means[covered]))
    else:
        # Median RGB of the inner disk in the reprocessed Neptune panel
        # published by Patrick Irwin (2024, doi:10.1093/mnras/stad3761).
        # Transfer chromaticity only: the Voyager disk has baked illumination.
        luminance = np.array([0.299, 0.587, 0.114])
        palette = np.array([174, 219, 238])
        base_luma = np.array([134, 180, 215]) @ luminance
        polar_luma = np.array([8, 4, 0]) @ luminance
        brightness = base_luma + latitude**2 * polar_luma + 0.84 * (filled[:, :, None] - 150)
        color = brightness * (palette / (palette @ luminance))
    return np.clip(color, 0, 255).astype(np.uint8)


def assemble_saturn_cassini() -> None:
    from astropy.io import fits

    with fits.open(ASSET_DIR / SATURN_CASSINI) as source:
        # Latitude increases south to north and the west longitude decreases
        # from 360 to 0. Drop duplicate endpoints and center longitude zero.
        rgb = np.moveaxis(source[0].data[:, :0:-1, :-1], 0, -1).copy()
    rgb = np.roll(rgb, rgb.shape[1] // 2, axis=1)
    observed = np.isfinite(rgb).all(axis=2) & (rgb.min(axis=2) > 0)
    usable = np.flatnonzero(observed.mean(axis=1) > 0.9)
    if len(usable) < rgb.shape[0] // 2:
        raise ValueError("Incomplete Cassini Saturn RGB map")
    mean_colors = np.array([rgb[row, observed[row]].mean(axis=0) for row in usable])
    rows = np.arange(rgb.shape[0])
    fill = np.column_stack([np.interp(rows, usable, band) for band in mean_colors.T])
    confidence = coverage_confidence(observed, 4)[:, :, None]
    safe_rgb = np.where(observed[:, :, None], rgb, fill[:, None, :])
    surface = fill[:, None, :] + (safe_rgb - fill[:, None, :]) * confidence
    # All channels share one display scale to retain the measured RGB ratios.
    white = np.percentile(rgb[observed], 99.9)
    Image.fromarray(np.clip(surface * (244 / white), 0, 255).astype(np.uint8)).save(
        ASSET_DIR / "textures" / "saturn_cassini.png"
    )


def assemble_mercury_texture() -> None:
    with Image.open(ASSET_DIR / "science" / "mercury_mdis.png") as image:
        surface = image.convert("L")
        surface.thumbnail((8192, 4096), Image.Resampling.LANCZOS)
        surface.save(
            ASSET_DIR / "textures" / "mercury_mdis.jpg", quality=95
        )


def assemble_sun_hmi() -> None:
    with Image.open(ASSET_DIR / "textures" / "sun_hmi_source.jpg") as image:
        disk = np.asarray(image.convert("L"), dtype=np.float32)
    row, column = np.array(disk.shape) // 2
    x_edges = np.flatnonzero(disk[row, :] > 15)
    y_edges = np.flatnonzero(disk[:, column] > 15)
    center_x = (x_edges[0] + x_edges[-1]) / 2
    center_y = (y_edges[0] + y_edges[-1]) / 2
    radius = (np.ptp(x_edges) + np.ptp(y_edges)) / 4

    # Derive limb darkening from the median of each ring on the observed disk.
    sample_radius = np.linspace(0.0, 0.99, 200)
    angle = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    radial_x = np.rint(center_x + radius * sample_radius[:, None] * np.cos(angle)).astype(int)
    radial_y = np.rint(center_y + radius * sample_radius[:, None] * np.sin(angle)).astype(int)
    radial_intensity = np.median(disk[radial_y, radial_x], axis=1)

    longitude, latitude = np.meshgrid(
        (np.arange(2048) + 0.5) / 2048 * 2 * np.pi - np.pi,
        np.pi / 2 - (np.arange(1024) + 0.5) / 1024 * np.pi,
    )
    x = -np.sin(longitude) * np.cos(latitude)
    y = np.sin(latitude)
    mu = np.cos(longitude) * np.cos(latitude)
    pixels = disk[np.rint(center_y - radius * y).astype(int), np.rint(center_x + radius * x).astype(int)]
    corrected = pixels / np.maximum(1, np.interp(np.hypot(x, y), sample_radius, radial_intensity))
    blend = np.clip((mu - 0.18) / 0.30, 0, 1)
    blend = blend * blend * (3 - 2 * blend)
    # The far side was outside the camera's view.
    brightness = 0.82 + (corrected - 1.0) * blend
    Image.fromarray(np.uint8(np.clip(brightness, 0, 1) * 255)).save(
        ASSET_DIR / "textures" / "sun_hmi.jpg", quality=95
    )


def assemble_saturn_rings() -> None:
    with Image.open(ASSET_DIR / "science" / "cassini_rings.jpg") as image:
        # Sample the ansa, where the rings reach their largest projected radius.
        scan = np.median(np.asarray(image.convert("RGB"))[473:480], axis=0)
    radii = np.linspace(66970, 140230, 4096)
    pixel = np.interp(radii, [74565, 117580, 122170, 133589, 136780], [0, 3943, 4250, 5411, 5710])
    colors = np.stack([np.interp(pixel, np.arange(len(scan)), channel) for channel in scan.T], axis=1)
    # D and F are outside the mosaic. Their opacity and color are illustrative.
    colors[radii < 74565] = (120, 109, 97)
    colors[radii > 136780] = (178, 167, 154)
    opacity = np.zeros(len(radii))
    for inner, outer, alpha in (
        (66970, 74510, 0.10), (74510, 92000, 0.40), (92000, 117580, 0.94),
        (117580, 122170, 0.16), (122170, 136780, 0.76), (140180, 140230, 0.55),
    ):
        band = (radii >= inner) & (radii <= outer)
        opacity[band] = alpha
    # A narrow observed gap in the A ring, approximately 325 km wide.
    opacity[np.abs(radii - 133589) < 162.5] *= 0.12
    texture = np.column_stack((colors, opacity * 255)).astype(np.uint8)
    Image.fromarray(np.tile(texture[None, :, :], (4, 1, 1))).save(
        ASSET_DIR / "textures" / "saturn_rings.png"
    )


def assemble_pluto_texture() -> None:
    with Image.open(ASSET_DIR / "science" / "pluto_color_mapmosaic.jpg") as image:
        surface = np.asarray(image.convert("RGB")).copy()
    # The black area is unobserved in the New Horizons mosaic. Use a neutral tone
    # drawn from the nearest observed latitudes and preserve the measured features.
    observed = surface.max(axis=2) >= 30
    southern_edge = observed.shape[0] - 1 - observed[::-1].argmax(axis=0)
    columns = np.arange(surface.shape[1])
    edge_colors = surface[np.maximum(0, southern_edge - 6), columns].astype(float)
    neutral_color = np.median(edge_colors, axis=0)
    for row in range(southern_edge.min() + 1, surface.shape[0]):
        missing = row > southern_edge
        blend = np.minimum((row - southern_edge[missing]) / 100.0, 1.0)[:, None]
        surface[row, missing] = edge_colors[missing] * (1 - blend) + neutral_color * blend
    image = Image.fromarray(surface)
    image.thumbnail((8192, 4096), Image.Resampling.LANCZOS)
    image.save(
        ASSET_DIR / "textures" / "pluto_new_horizons.jpg", quality=94
    )


def assemble_mars_texture() -> None:
    # NASA Viking MDIM tiles, in east-longitude order from 180 W to 180 E.
    surface = Image.new("RGB", (8192, 4096))
    for index, name in enumerate(MARS_TILES):
        with Image.open(ASSET_DIR / "science" / "viking" / name) as tile:
            tile = tile.convert("RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
            surface.paste(tile, ((index % 4) * 2048, (index // 4) * 2048))
    surface.save(ASSET_DIR / "textures" / "mars_viking.jpg", quality=95, subsampling=0)


def assemble_moon_texture() -> None:
    with Image.open(ASSET_DIR / "science" / "lroc_color_8k.tif") as image:
        image.convert("RGB").save(ASSET_DIR / "textures" / "moon_lroc_8k.jpg", quality=95, subsampling=0)


def assemble_terrestrial_and_jovian_mosaics() -> None:
    pixel_limit = Image.MAX_IMAGE_PIXELS
    try:
        # The official December map contains 21600 x 10800 pixels.
        Image.MAX_IMAGE_PIXELS = 21600 * 10800
        with Image.open(ASSET_DIR / "science" / "earth_blue_marble.jpg") as image:
            image.draft("RGB", (8192, 4096))
            image.thumbnail((8192, 4096), Image.Resampling.LANCZOS)
            image.save(ASSET_DIR / "textures" / "earth_blue_marble.jpg", quality=95, subsampling=0)
    finally:
        Image.MAX_IMAGE_PIXELS = pixel_limit

    for body in ("io", "ganymede"):
        with Image.open(ASSET_DIR / "science" / f"{body}_usgs.tif") as image:
            surface = image.convert("RGB").resize((8192, 4096), Image.Resampling.LANCZOS)
            if body == "ganymede":
                # Its GeoTIFF central meridian is 180 E. Runtime maps are centered at 0 E.
                surface = ImageChops.offset(surface, surface.width // 2)
            surface.save(ASSET_DIR / "textures" / f"{body}_usgs.jpg", quality=95, subsampling=0)


def assemble_venus_clouds() -> None:
    """Composite observed 365 nm cloud contrast in an approximate visible palette."""
    from netCDF4 import Dataset  # Only needed to regenerate this asset.

    total = np.zeros((1440, 2880), dtype=np.float32)
    weight = np.zeros_like(total)
    for filename in VENUS_FILES:
        with Dataset(ASSET_DIR / "science" / "akatsuki" / filename) as source:
            radiance = source["radiance"][0].filled(0).astype(np.float32)
            incident = source["inangle"][0].filled(180).astype(np.float32)
            emission = source["emangle"][0].filled(180).astype(np.float32)
        mu0 = np.maximum(np.cos(np.deg2rad(incident)), 0.01)
        mu = np.maximum(np.cos(np.deg2rad(emission)), 0.0)
        # Mitigate each acquisition's illumination before blending observations.
        contrast = radiance * (mu0 + mu) / mu0
        reference = np.median(contrast[(incident < 55) & (emission < 60) & (radiance > 0)])
        angle = np.maximum(incident, emission)
        coverage = np.clip((72 - angle) / 22, 0, 1)
        blend = coverage**2 * mu * mu0 * (radiance > 0)
        total += np.clip(contrast / reference - 1, -.55, .55) * blend
        weight += blend

    # Gradually return to neutral cloud tones outside the observed footprint.
    confidence = np.clip(weight / 0.12, 0, 1)
    contrast = total / np.maximum(weight, 1e-8) * confidence
    contrast = np.roll(contrast[::-1], 1440, axis=1)
    # The map measures UV contrast. Use a restrained warm display palette
    # while retaining the finer structure inside well-covered cloud regions.
    rgb = np.array([226, 222, 209]) + contrast[:, :, None] * np.array([76, 94, 113])
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(ASSET_DIR / "textures" / "venus_uvi.png")


def assemble_eros_albedo() -> None:
    # Golish et al. (2023), USGS/PDS Eros Global Albedo Maps, data/eros_nearmsi_filter1.tif.
    # This calibrated 550 nm GeoTIFF is planetocentric, centered at 180 E.
    source = ASSET_DIR / "science" / "eros_nearmsi_filter1.tif"
    with Image.open(source) as image:
        albedo = np.array(image, dtype=np.float32)
    valid = np.isfinite(albedo) & (albedo > 0.) & (albedo <= 1.)
    albedo[~valid] = np.median(albedo[valid])
    # The local-to-IAU transform puts 0 E at the U seam and north at V=1.
    registered = Image.fromarray(albedo).resize((8192, 4096), Image.Resampling.BILINEAR)
    encoded = np.rint(np.asarray(registered)**(1. / 2.2) * 255.).astype(np.uint8)
    Image.fromarray(encoded).save(ASSET_DIR / "textures" / "eros_nearmsi.png")


def assemble_phobos_mosaic() -> None:
    pixel_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = 14400 * 7200
    try:
        with Image.open(ASSET_DIR / "science" / "phobos_viking_40ppd.tif") as image:
            # Keep the source's positive-east coordinates and central meridian at 0 E.
            texture = image.convert("L").resize((8192, 4096), Image.Resampling.LANCZOS)
            texture.save(ASSET_DIR / "textures" / "phobos_viking_8k.jpg", quality=95)
    finally:
        Image.MAX_IMAGE_PIXELS = pixel_limit


def assemble_registered_moon_mosaics() -> None:
    pixel_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = 23040 * 11520
    try:
        for stem, starts_at_antimeridian in (
            ("europa_galileo_voyager", False), ("callisto_galileo_voyager", False),
            ("rhea_cassini_voyager", True), ("iapetus_cassini_voyager", True),
            ("dione_cassini_voyager", True),
            ("tethys_cassini", True),
        ):
            with Image.open(ASSET_DIR / "science" / f"{stem}.tif") as image:
                # ISIS converts west-positive longitudes to east inside the projection.
                texture = ImageChops.offset(image, image.width // 2) if starts_at_antimeridian else image
                texture.save(ASSET_DIR / "textures" / f"{stem}.png")
    finally:
        Image.MAX_IMAGE_PIXELS = pixel_limit
    with Image.open(ASSET_DIR / "science" / "mimas_pia14926.jpg") as image:
        # NASA's cylindrical map has its 0-degree meridian in the middle.
        ImageChops.offset(image, image.width // 2).save(
            ASSET_DIR / "textures" / "mimas_cassini_voyager.png"
        )


def assemble_uranian_moon_mosaics() -> None:
    for moon in URANIAN_MOONS:
        with Image.open(ASSET_DIR / "science" / f"{moon}_voyager.tif") as image:
            pixels = np.array(image.convert("L"))
        observed = pixels != 0
        pixels[~observed] = np.uint8(np.median(pixels[observed]))
        # The JPL maps run westward. The globe samples east-positive longitude.
        Image.fromarray(pixels[:, ::-1]).save(ASSET_DIR / "textures" / f"{moon}_voyager.png")


def assemble_phoebe_mosaic() -> None:
    raw = (ASSET_DIR / "science" / "phoebe_cassini.img").read_bytes()
    # SP_1M_0_0_SIMP.IMG has three PDS label records, one VICAR header
    # record and 1440 rows of unsigned 8-bit pixels, 2880 bytes each.
    width, height = 2880, 1440
    if len(raw) != width * (height + 4) or not raw.startswith(b"PDS_VERSION_ID"):
        raise ValueError("Unexpected Phoebe PDS product layout")
    pixels = np.frombuffer(raw, dtype=np.uint8, offset=4 * width).reshape(height, width).copy()
    observed = pixels != 0
    # Keep unobserved terrain visible with a uniform tone and no drawn detail.
    pixels[~observed] = np.uint8(np.median(pixels[observed]))
    # Source columns run eastward with the prime meridian at the center.
    Image.fromarray(np.roll(pixels, width // 2, axis=1)).save(
        ASSET_DIR / "textures" / "phoebe_cassini.png"
    )


def assemble_titan_surface() -> None:
    with Image.open(ASSET_DIR / "science" / "titan_pia22770.tif") as image:
        image.save(ASSET_DIR / "textures" / "titan_cassini_iss.png")


def assemble_titan_haze() -> None:
    with Image.open(ASSET_DIR / "textures" / "titan_cassini_visible.jpg") as image:
        # Sample the illuminated disk, away from the limb and terminator.
        patch = np.asarray(image.convert("RGB"))[350:420, 190:235]
    color = tuple(np.rint(np.median(patch, axis=(0, 1))).astype(int))
    Image.new("RGB", (8, 8), color).save(ASSET_DIR / "textures" / "titan_visible_haze.png")


def assemble_ryugu_albedo() -> None:
    with Image.open(ASSET_DIR / "science" / "ryugu_onc_normal_albedo.tif") as image:
        if image.size != (3600, 1800) or image.tag_v2.get(33922) != (0., 0., 0., 0., 90., 0.):
            raise ValueError("Unexpected Ryugu albedo grid orientation")
        albedo = np.array(image, dtype=np.float32)
    observed = np.isfinite(albedo) & (albedo > 0) & (albedo <= 1)
    albedo[~observed] = np.median(albedo[observed])
    # The planet shader decodes its albedo input with a power of 2.2.
    encoded = np.rint(albedo ** (1 / 2.2) * 65535).astype(np.uint16)
    Image.fromarray(encoded).save(ASSET_DIR / "textures" / "ryugu_onc_albedo.png")


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=6) as executor:
        for _ in executor.map(download, URLS.items()):
            pass
    for planet, (_, _, year, _, rotations) in OPAL_MAPS.items():
        assemble_opal_texture(planet, year, rotations)
    assemble_mercury_texture()
    assemble_sun_hmi()
    assemble_saturn_cassini()
    assemble_saturn_rings()
    assemble_pluto_texture()
    assemble_mars_texture()
    assemble_moon_texture()
    assemble_terrestrial_and_jovian_mosaics()
    assemble_venus_clouds()
    assemble_phobos_mosaic()
    assemble_registered_moon_mosaics()
    assemble_phoebe_mosaic()
    assemble_uranian_moon_mosaics()
    assemble_titan_surface()
    assemble_titan_haze()
    assemble_ryugu_albedo()
    with Image.open(ASSET_DIR / "science" / "hera_dimorphos_crater.webp") as image:
        image.convert("RGB").save(ASSET_DIR / "textures" / "hera_dimorphos_crater.png")
    if (ASSET_DIR / "science" / "eros_nearmsi_filter1.tif").is_file():
        assemble_eros_albedo()
