"""Shared constants."""

__all__ = [
    "_THUMB_UI_BATCH", "_COLORS_GRID", "PAINT_FINISHES", "_PAINT_FINISH_BY_ID",
    "_LIVERY_PART_SUFFIXES", "_SOUND_BANK_ALIASES", "FILTER_TYPES", "IMAGE_CATEGORY_LABELS",
    "HEAVY_IMAGE_CATEGORIES", "PCT_CATEGORY_ORDER", "PCT_PROP_CATEGORY_ORDER",
    "IMAGE_GRID_MAX_DISPLAY",
    "IMAGE_GRID_PAGE_SIZE", "IMAGE_GRID_PAGE_MIN", "IMAGE_THUMB_DECODE_MAX",
    "IMAGE_THUMB_DECODE_BY_CAT", "IMAGE_THUMB_MAX_DIM",
]

_THUMB_UI_BATCH = 20
# Colors page thumbnail box (width, height) per kind; read by app/thumb_worker.py.
COLOR_THUMB_SIZES = {"logo": (108, 86), "livery": (188, 84)}

# Images tab — large PCT / raw image categories use paging + fast thumb decode.
_HEAVY_PCT_BASE = frozenset({
    "pct_livery", "pct_logos", "pct_ui", "pct_models", "pct_scenes",
    "pct_normals", "pct_specular", "pct_emissive", "pct_height", "pct_color_cc",
    "pct_surfaces", "pct_vehicles", "images_raw",
})
PCT_PROP_CATEGORY_ORDER = (  # noqa: used below for HEAVY_IMAGE_CATEGORIES
    "pct_prop_nature", "pct_prop_terrain", "pct_prop_parts", "pct_prop_decals",
    "pct_prop_structures", "pct_prop_roads", "pct_prop_cargo",
    "pct_prop_zikz", "pct_prop_vostok", "pct_prop_voron", "pct_prop_tayga",
    "pct_prop_aramatsu", "pct_prop_scout", "pct_prop_epec", "pct_prop_greenway",
    "pct_prop_mtk", "pct_prop_wayfarer", "pct_prop_tuz", "pct_prop_heavy",
    "pct_prop_car", "pct_prop_derry", "pct_prop_rb", "pct_prop_hollander",
    "pct_prop_light", "pct_prop_wheeled", "pct_prop_ge",
    "pct_prop_trucks_other", "pct_prop_misc",
)
HEAVY_IMAGE_CATEGORIES = _HEAVY_PCT_BASE | frozenset(PCT_PROP_CATEGORY_ORDER)
PCT_CATEGORY_ORDER = (
    "pct_livery", "pct_logos", "pct_ui", "pct_models", "pct_scenes",
    "pct_surfaces", "pct_vehicles", "pct_normals", "pct_specular",
    "pct_emissive", "pct_height", "pct_color_cc",
) + PCT_PROP_CATEGORY_ORDER + ("pct_engine",)
IMAGE_GRID_PAGE_MIN = 250
IMAGE_GRID_PAGE_SIZE = 200
IMAGE_GRID_MAX_DISPLAY = 300
IMAGE_THUMB_DECODE_MAX = 100
IMAGE_THUMB_DECODE_BY_CAT = {
    "pct_prop_misc": 200,
    "pct_prop_nature": 200,
    "pct_prop_trucks_other": 200,
    "pct_normals": 200,
    "pct_specular": 200,
    "pct_ui": 200,
    "pct_livery": 150,
    "pct_scenes": 150,
    "images_raw": 150,
}
IMAGE_THUMB_MAX_DIM = 192

# Sidebar labels for non-package texture index categories.
IMAGE_CATEGORY_LABELS = {
    "pct_livery": "Livery UV Maps",
    "pct_logos": "Company Logos (PCT)",
    "pct_ui": "UI / HUD Textures",
    "pct_models": "Plants & Model Refs",
    "pct_scenes": "Map / Scene Textures",
    "pct_surfaces": "Surface Materials",
    "pct_vehicles": "Vehicle / AI Textures",
    "pct_normals": "Normal Maps",
    "pct_specular": "Specular Maps",
    "pct_emissive": "Emissive Maps",
    "pct_height": "Height / Detail Maps",
    "pct_color_cc": "Color Correction",
    "pct_prop_nature": "Props — Plants & Nature",
    "pct_prop_terrain": "Props — Terrain & Cliffs",
    "pct_prop_parts": "Props — Parts & Add-ons",
    "pct_prop_decals": "Props — Decals & Signs",
    "pct_prop_structures": "Props — Structures",
    "pct_prop_roads": "Props — Roads & Markings",
    "pct_prop_cargo": "Props — Cargo",
    "pct_prop_zikz": "Props — ZikZ",
    "pct_prop_vostok": "Props — Vostok",
    "pct_prop_voron": "Props — Voron",
    "pct_prop_tayga": "Props — Tayga",
    "pct_prop_aramatsu": "Props — Aramatsu",
    "pct_prop_scout": "Props — Scout / Don",
    "pct_prop_epec": "Props — EPEC",
    "pct_prop_greenway": "Props — Greenway",
    "pct_prop_mtk": "Props — MTK",
    "pct_prop_wayfarer": "Props — Wayfarer",
    "pct_prop_tuz": "Props — TUZ",
    "pct_prop_heavy": "Props — Heavy Equipment",
    "pct_prop_car": "Props — Cars",
    "pct_prop_derry": "Props — Derry Longhorn",
    "pct_prop_rb": "Props — RB / Maps",
    "pct_prop_hollander": "Props — Hollander",
    "pct_prop_light": "Props — Light Equipment",
    "pct_prop_wheeled": "Props — Wheeled Machines",
    "pct_prop_ge": "Props — GE",
    "pct_prop_trucks_other": "Props — Other Trucks",
    "pct_prop_misc": "Props — Misc",
    "pct_engine": "Engine Built-ins",
    "images_raw": "Raw Images (PNG/DDS)",
    "font_main": "Font Atlas",
    "fonts": "Font Files",
    "bsvg": "BSVG Icons",
    "misc": "Misc Packages",
}

# Responsive grid: fixed card dimensions and max columns per section kind on the Paint Studio page.
_COLORS_GRID = {
    "color": {"w": 116, "min_w": 128, "max_cols": 14, "h": 130},
    "logo": {"w": 134, "min_w": 146, "max_cols": 12, "h": 178},
    "livery": {"w": 208, "min_w": 220, "max_cols": 8, "h": 248},
}

# materialName in auto_materials_library.sso → game shader preset (not RGB)
# Vanilla: all 28 solid colors + all logo tints use default_cc only.
# default_02/03/04_cc are used on livery designs (stripes) — where finish is most visible.
PAINT_FINISHES: list[tuple[str, str, str]] = [
    (
        "default_cc",
        "Standard gloss",
        "Factory default — every vanilla solid color uses this. Semi-gloss look.",
    ),
    (
        "default_02_cc",
        "Metallic flake",
        "Livery set 2 shader. Sparkle on stripes; often hard to notice on flat solid paint.",
    ),
    (
        "default_03_cc",
        "Rough matte",
        "Livery set 3 shader. Less shine; subtle unless you compare in bright outdoor light.",
    ),
    (
        "default_04_cc",
        "High-gloss metallic",
        "Livery set 4 (PRO) shader. Strongest reflections — still tied to livery patterns.",
    ),
]
_PAINT_FINISH_BY_ID = {fid: (label, desc) for fid, label, desc in PAINT_FINISHES}

# Longest-first suffixes used to group livery PCT paths by truck vehicle id.
_LIVERY_PART_SUFFIXES = (
    "forwarder_trailer_new", "forwarder_crane_new", "forwarder_new",
    "harvester_new", "chassis_new", "cabin_new", "arrow_new", "mixer_new",
    "mulcher_chassis", "mulcher_base", "paver_base_02_new", "paver_base_01_new",
    "paver_cabin_01_new", "body_res", "arrow_res", "crane_res", "cabine", "bucket",
    "crane", "trailer", "chassis", "cabin", "base", "body", "arrow", "harvester",
    "forwarder", "mulcher", "mixer", "paver", "cargo", "scout", "civilian",
    "cabine", "cabin", "cap", "engine", "frame", "wheels", "wheel", "glass",
    "manipulator", "pannels", "panels", "tipper", "bridgelayer", "lift", "wing",
    "sideboard", "fuel", "tent", "semitruck", "refregirator", "coil", "bucket",
    "dozer", "blade", "log_grabber", "log_forwarder", "kung", "mob", "sand_quarry",
    "top", "base_01", "base_02", "chassis_01", "chassis_02", "crane_01",
    "trailer_01", "trailer_02", "cab_01", "personnel", "bridge_01", "bridge_02",
    "bridge_03", "transporter", "roller", "roadworks", "dumptruck", "harvester",
)

_SOUND_BANK_ALIASES: dict[str, str] = {
    "invictus_typea_scout": "invictus_type_a",
    "step_39331pike_jollier": "step_pike",
    "vostok_etv89_crane": "vostok_etv_89",
    "mtk_2006_harvester": "mtk_proseka200",
    "greenway_ht500_dozer": "greenway_740cross",
    "arling_120special_paver": "ds_55katok",
    "arling_750r_roller": "ds_55katok",
    "base_arling_750r_roller": "ds_55katok",
    "arling_roadworks": "ds_55katok",
    "base_greenway_ht500_dozer": "greenway_740cross",
    "aramatsu_forester_neo_forwarder": "aramatsu_crayfish",
    "aramatsu_forester_neo_crane": "aramatsu_crayfish",
    "dragline_5111b_building_demolisher": "5111b_dragline_building_demolisher",
}


# ── Filter categories ────────────────────────────────────────────────────────
FILTER_TYPES = {
    'All': None,
    'Text': ('.txt','.xml','.json','.html','.css','.yaml','.yml','.cfg','.conf','.ini','.log','.md','.csv','.str'),
    'Scripts': ('.ps','.ssc','.sso','.prop','.cls','.lua','.py','.bat','.sh','.s3dprs'),
    'Shaders': ('.hlsl','.vsh','.psh','.csh','.hsh','.dsh','.fx','.sdrproj'),
    'Texture Assets': ('.texture.asset',),
    'Images': ('.png','.jpg','.jpeg','.dds','.tga','.bmp','.psd'),
    'Icons (BSVG)': ('.bsvg',),
    'Models': (
        '.smesh', '.smdl', '.smd', '.skeleton', '.sanim', '.anim', '.mesh',
        '.tpl_data', '.tpl', '.geom_dbg', '.lods_base', '.cdt', '.tpl.resource',
    ),
    'Materials': ('.mtl','.smtl','.mat','.s3dprs'),
    'Audio': ('.bnk','.wem','.zip','.header','.wav','.ogg','.mp3'),
    'Fonts': ('.ttf','.otf'),
    'PCT': ('.pct','.pct_mip','.pct.resource'),
    'Other': (),
}