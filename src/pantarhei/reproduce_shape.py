"""Nesne şekli (K-032): üç şeklin iki konumda yıllık ışınımı ve gevrekleşme
süresi; kendi gölgesi, kendi parçalarının gök görüşüne etkisi, doğrulama.

Kullanım:
    python -m pantarhei.reproduce_shape [--raw data/raw]
        [--out decisions/evidence/shape.json] [--workers 4]

Şekiller (`mesh.SHAPES`, taban 2,0 × 1,0 m, uzun kenar doğu-batı, yaw 0):
- kutu: K-010 (2,0 × 1,0 × 1,5 m), referans.
- basamak: L kesit, güney yarısı 1,5 m, kuzey yarısı 0,75 m (girintili;
  alçak üst yüz güneyden gelen Güneş'te yüksek kısmın gölgesinde).
- egik_kapak: kuzey 1,5 m, güney 1,0 m; üst yüz güneye 26,6° eğik.

Zincir: yüz üçgenleri en uzun kenar ≤ 0,25 m alt üçgene bölünür (ağırlık
merkezi, alan ağırlığı) → güneşli = DSM DDA VE nesneye çarpmıyor → F_gök =
F_DSM − ΔF_nesne → M8 fiziği (Hay–Davies, UV-A, enerji dengesi) → M10
hasarı (SPECTRL2 bant oranı, r = I^p·Arrhenius, Q).

Hasar ölçütü (K-032 5C): eleman başına süre q / yıllık hız; nesne için
(a) alan ortalaması q / (Σ a·r / Σ a) (M10 "area_mean" ile aynı tanım),
(b) yüzeyin %5'inin gevrekleştiği süre (duyarlılık %1 / %10). Sıcaklık
modeli bandı (K-030): enerji dengesi (ana), Faiman, SAPM.

Doğrulama:
- Kutu, mesh yolundan K-018 ızgara noktalarıyla: güneşli ve F_gök dizileri
  M5/M8 yolundaki (`dose`, `exposure.point_geometry`) ile birebir.
- Kutu, mesh bölmesiyle: yüz dozlarının ızgara örneklemeden farkı (%).
- Yakınsama (gölgeli konum, basamak): bölme 0,5 / 0,25 / 0,125 m; nesne
  gök payı yön kümesi (alt azimut, ε adımı) (2, 2°) / (4, 1°) / (8, 0,5°).
Analitik testler (gölge boyu, görüş faktörü) `tests/test_shape.py`'dedir.

pvlib gerekir (SPECTRL2). Çıktı deterministiktir (paralel iş sırası
sonucu değiştirmez).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from pantarhei import fetch
from pantarhei.config import SITES
from pantarhei.damage import DEFAULT_MATERIAL, area_quantile_years, criterion_dose, damage_rate, load_material
from pantarhei.dose import BOX, face_sample_points
from pantarhei.exposure import PointGeometry, Weather, point_geometry, weather_from_tmy
from pantarhei.irradiance import TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.mesh import SHAPES, FacetSamples, subdivide_facets
from pantarhei.placement import DOSE_FACES, Placement, check_site
from pantarhei.reproduce_damage import TEMP_MODELS, source_band_fields_all
from pantarhei.shape import AZ_SUB, EL_STEP_DEG, N_AZIMUTH, facet_geometry, object_view
from pantarhei.sky import azimuth_centers, horizon_dda
from pantarhei.solar import tmy_solar_position
from pantarhei.spectral import AOD500, OZONE_ATM_CM, spectrl2_band_ratios

HALF_SIZE_M = 300.0
SPACING_M = 0.25
SITE_KEYS = ("acik", "golgeli")
AREA_FRACTIONS = (0.01, 0.05, 0.10)  # ilk = %1, ana = %5
MAIN_FRACTION = 0.05
CONV_SITE, CONV_SHAPE = "golgeli", "basamak"
CONV_SPACINGS = (0.5, 0.25, 0.125)
CONV_DIRECTIONS = ((2, 2.0), (4, 1.0), (8, 0.5))
TMY_NAME = "pvgis_tmy_usehorizon0.json"


def _r(v: float, nd: int = 1) -> float:
    return float(round(float(v), nd))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- İşçi tarafı (süreç başına önbellek) ------------------------------------------

_CACHE: dict = {}


def _site(raw: Path, key: str):
    if key not in _CACHE:
        site = SITES[key]
        dsm = load_raster(fetch.ahn_path(raw, key, "dsm_05m", HALF_SIZE_M))
        dtm = load_raster(fetch.ahn_path(raw, key, "dtm_05m", HALF_SIZE_M))
        x, y = site.rd()
        gz = float(dtm.values[dtm.rowcol(x, y)])
        data = pvgis.load_tmy(raw / TMY_NAME).data
        w = weather_from_tmy(data, tmy_solar_position(data.index, site.lat, site.lon, TMY_OFFSET_MINUTES))
        _CACHE[key] = (dsm, dtm, x, y, gz, w)
    return _CACHE[key]


def _samples(raw: Path, site: str, shape: str, spacing: float | None):
    _, _, x, y, gz, _ = _site(raw, site)
    mesh = SHAPES[shape]().placed(x, y, gz)
    return mesh, subdivide_facets(mesh, spacing)


def _pack(g: PointGeometry, lit_dsm: np.ndarray) -> dict:
    """Süreçler arası aktarım: güneşli dizileri bool, yalnız-DSM doğrudan doz (kWh/m², nokta)."""
    beam_dsm = np.nansum(g.beam_unshaded_w_m2[None, :] * lit_dsm, axis=1) / 1000.0
    return {"g": g.__class__(**{**g.__dict__, "sunlit": g.sunlit.astype(bool)}), "beam_dsm_kwh_m2": beam_dsm}


def job_facet(raw: Path, site: str, shape: str, facet: str, spacing: float | None) -> dict:
    dsm, _, _, _, _, w = _site(raw, site)
    mesh, samples = _samples(raw, site, shape, spacing)
    g, lit_dsm = facet_geometry(dsm, mesh, samples[facet], w)
    return _pack(g, lit_dsm)


def job_box_grid(raw: Path, site: str, face_key: str) -> dict:
    """Kutu yüzü, K-018 ızgara noktaları: M8 yolu ve mesh yolu (aynı noktalar)."""
    dsm, _, x, y, gz, w = _site(raw, site)
    face = next(f for f in DOSE_FACES if f.key == face_key)
    pts = face_sample_points(face, x, y, gz, BOX, SPACING_M)
    ref = point_geometry(dsm, face.key, face.normal_enu, BOX.face_area_m2(face), pts, w, N_AZIMUTH)
    mesh = SHAPES["kutu"]().placed(x, y, gz)
    fs = FacetSamples(face.key, face.normal_enu, BOX.face_area_m2(face), pts, np.full(len(pts), BOX.face_area_m2(face) / len(pts)))
    g, _ = facet_geometry(dsm, mesh, fs, w)
    beam = lambda gg: float(np.mean(np.nansum(gg.beam_unshaded_w_m2[None, :] * gg.sunlit, axis=1)) / 1000.0)  # noqa: E731
    return {
        "sunlit_max_abs_diff": float(np.max(np.abs(g.sunlit - ref.sunlit))),
        "sky_view_max_abs_diff": float(np.max(np.abs(g.sky_view - ref.sky_view))),
        "ground_view_max_abs_diff": float(np.max(np.abs(g.ground_view - (1 - face.normal_enu[2]) / 2))),
        "beam_grid_kwh_m2": beam(ref),
        "sky_view_grid": float(np.mean(ref.sky_view)),
    }


def job_directions(raw: Path, site: str, shape: str, facet: str, az_sub: int, el_step: float) -> dict:
    dsm, _, _, _, _, _ = _site(raw, site)
    mesh, samples = _samples(raw, site, shape, SPACING_M)
    fs = samples[facet]
    az = azimuth_centers(N_AZIMUTH)
    hz = np.array([horizon_dda(dsm, px, py, pz, az).horizon_deg for px, py, pz in fs.points])
    ov = object_view(mesh, fs.points, fs.normal_enu, hz, N_AZIMUTH, az_sub, el_step)
    wt = fs.weights_m2 / fs.weights_m2.sum()
    return {"sky_blocked_mean": float(wt @ ov.sky_blocked), "ground_blocked_mean": float(wt @ ov.ground_blocked), "n_directions": ov.n_directions}


# --- Ana süreç: fizik ve hasar ----------------------------------------------------

def damage_summary(mat, geo: dict[str, PointGeometry], w: Weather, uv, ratios) -> dict:
    """Yüz ve nesne sonuçları; ana sıcaklık modeli enerji dengesi, bant K-030."""
    q = criterion_dose(mat)
    rates = {m: [] for m in TEMP_MODELS}
    areas, faces = [], {}
    for k, g in geo.items():
        i_src, temps, uva = source_band_fields_all(g, w, uv, ratios)
        wt = g.area_weights
        for m in TEMP_MODELS:
            rates[m].append(np.sum(damage_rate(i_src, temps[m], mat.ea_kj_mol, mat.p), axis=1))
        r = rates[TEMP_MODELS[0]][-1]
        areas.append(g.weights_m2 if g.weights_m2 is not None else np.full(len(r), g.area_m2 / len(r)))
        beam = np.nansum(g.beam_unshaded_w_m2[None, :] * g.sunlit, axis=1) / 1000.0
        faces[k] = {
            "area_m2": _r(g.area_m2, 4),
            "n_elements": int(len(r)),
            "normal_enu": [_r(v, 4) for v in g.normal_enu],
            "sky_view_mean": _r(wt @ g.sky_view, 4),
            "ground_view_mean": _r(wt @ g.ground_view, 4) if g.ground_view is not None else None,
            "beam_kwh_m2": _r(wt @ beam, 1),
            "uva_kwh_m2": _r(wt @ (np.sum(uva, axis=1) / 1000.0), 2),
            "years_area_mean": _r(q / (wt @ r), 3),
            "years_fastest_element": _r(q / r.max(), 3),
            "years_5pct_area": _r(area_quantile_years(q / r, g.weights_m2 if g.weights_m2 is not None else np.ones(len(r)), MAIN_FRACTION), 3),
        }
    a = np.concatenate(areas)
    obj = {}
    for m in TEMP_MODELS:
        r = np.concatenate(rates[m])
        yrs = q / r
        obj[m] = {
            "years_area_mean": _r(q / (a @ r / a.sum()), 3),
            **{f"years_{int(round(100 * fr))}pct_area": _r(area_quantile_years(yrs, a, fr), 3) for fr in AREA_FRACTIONS},
            "years_fastest_element": _r(yrs.min(), 3),
        }
    main = obj[TEMP_MODELS[0]]
    band = lambda key: [min(v[key] for v in obj.values()), max(v[key] for v in obj.values())]  # noqa: E731
    first = min(faces, key=lambda k: faces[k]["years_area_mean"])
    return {
        "faces": faces,
        "object": {
            "area_m2": _r(a.sum(), 4),
            "first_face": first,
            "years_area_mean": main["years_area_mean"],
            "days_area_mean": _r(365.0 * main["years_area_mean"], 0),
            "years_5pct_area": main["years_5pct_area"],
            "days_5pct_area": _r(365.0 * main["years_5pct_area"], 0),
            "years_area_mean_temp_band": band("years_area_mean"),
            "years_5pct_area_temp_band": band("years_5pct_area"),
            "by_temp_model": obj,
            "beam_kwh": _r(sum(f["area_m2"] * f["beam_kwh_m2"] for f in faces.values()), 1),
        },
    }


def self_shadow_block(packs: dict[str, dict]) -> dict:
    """Kendi gölgesinin doğrudan dozdan aldığı pay (yüz başına, %)."""
    out = {}
    for k, p in packs.items():
        g = p["g"]
        wt = g.area_weights
        with_obj = wt @ (np.nansum(g.beam_unshaded_w_m2[None, :] * g.sunlit, axis=1) / 1000.0)
        dsm_only = wt @ p["beam_dsm_kwh_m2"]
        out[k] = _r(100.0 * (dsm_only - with_obj) / dsm_only, 2) if dsm_only > 0 else 0.0
    return out


def unpack(packs: dict[str, dict]) -> dict[str, PointGeometry]:
    return {k: p["g"].__class__(**{**p["g"].__dict__, "sunlit": p["g"].sunlit.astype(float)}) for k, p in packs.items()}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/shape.json"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    t_start = time.perf_counter()
    raw = args.raw
    mat = load_material(DEFAULT_MATERIAL)
    data = pvgis.load_tmy(raw / TMY_NAME).data

    def ratios_for(w: Weather):
        sun_times = data.index + pd.Timedelta(minutes=TMY_OFFSET_MINUTES)
        band = tuple(mat.band_nm)
        return spectrl2_band_ratios(sun_times, w.elevation_deg, data["pressure_pa"].to_numpy(float), w.temp_air_c, w.rel_humidity_pct, (band,), OZONE_ATM_CM, AOD500)[band]

    shape_names = {s: SHAPES[s]().facet_names for s in SHAPES}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        fut_main = {}
        for site in SITE_KEYS:
            for shape in SHAPES:
                for facet in shape_names[shape]:
                    if facet == "alt":
                        continue
                    fut_main[(site, shape, facet)] = ex.submit(job_facet, raw, site, shape, facet, SPACING_M)
        fut_box = {(site, f.key): ex.submit(job_box_grid, raw, site, f.key) for site in SITE_KEYS for f in DOSE_FACES}
        fut_conv = {
            (sp, facet): ex.submit(job_facet, raw, CONV_SITE, CONV_SHAPE, facet, sp)
            for sp in CONV_SPACINGS if sp != SPACING_M for facet in shape_names[CONV_SHAPE] if facet != "alt"
        }
        fut_dir = {
            (a, e, facet): ex.submit(job_directions, raw, CONV_SITE, CONV_SHAPE, facet, a, e)
            for a, e in CONV_DIRECTIONS for facet in ("ust_alcak", "basamak")
        }

        results: dict = {}
        site_info: dict = {}
        conv_geo: dict = {}
        for site in SITE_KEYS:
            dsm, dtm, x, y, gz, w = _site(raw, site)
            uv = w.uv()
            ratios = ratios_for(w)
            chk = check_site(dsm, dtm, Placement(x, y, 0.0))
            site_info[site] = {
                "x": _r(x, 2), "y": _r(y, 2), "ground_z_m": _r(gz, 3),
                "footprint_valid": chk.valid, "footprint_reason": chk.reason,
                "footprint_max_object_height_m": _r(chk.max_object_height_m, 2),
            }
            results[site] = {}
            for shape in SHAPES:
                packs = {f: fut_main[(site, shape, f)].result() for f in shape_names[shape] if f != "alt"}
                geo = unpack(packs)
                blk = damage_summary(mat, geo, w, uv, ratios)
                blk["self_shadow_beam_loss_pct"] = self_shadow_block(packs)
                blk["missing_dsm"] = {"sun": int(sum(g.missing_dsm_sun for g in geo.values())), "sky": int(sum(g.missing_dsm_sky for g in geo.values()))}
                results[site][shape] = blk
                if site == CONV_SITE and shape == CONV_SHAPE:
                    conv_geo[SPACING_M] = geo
                print(site, shape, blk["object"]["first_face"], blk["object"]["days_area_mean"], blk["object"]["days_5pct_area"], f"{time.perf_counter() - t_start:.0f} s")

        # Kutu eşdeğerliği (M5/M8 yolu, aynı ızgara noktaları) ve örnekleme farkı.
        box_check = {}
        for site in SITE_KEYS:
            faces = {}
            for f in DOSE_FACES:
                b = fut_box[(site, f.key)].result()
                mesh_face = results[site]["kutu"]["faces"][f.key]
                b["beam_mesh_kwh_m2"] = mesh_face["beam_kwh_m2"]
                b["beam_mesh_vs_grid_pct"] = _r(100.0 * (mesh_face["beam_kwh_m2"] - b["beam_grid_kwh_m2"]) / b["beam_grid_kwh_m2"], 2)
                b["sky_view_mesh_minus_grid"] = _r(mesh_face["sky_view_mean"] - b["sky_view_grid"], 4)
                b["beam_grid_kwh_m2"] = _r(b["beam_grid_kwh_m2"], 1)
                b["sky_view_grid"] = _r(b["sky_view_grid"], 4)
                faces[f.key] = b
            box_check[site] = faces

        # Yakınsama: bölme aralığı (basamak, gölgeli konum).
        w = _site(raw, CONV_SITE)[5]
        uv, ratios = w.uv(), ratios_for(w)
        for sp in CONV_SPACINGS:
            if sp != SPACING_M:
                conv_geo[sp] = unpack({f: fut_conv[(sp, f)].result() for f in shape_names[CONV_SHAPE] if f != "alt"})
        conv = {}
        for sp in CONV_SPACINGS:
            blk = damage_summary(mat, conv_geo[sp], w, uv, ratios)
            conv[f"{sp:g}"] = {
                "n_elements": int(sum(f["n_elements"] for f in blk["faces"].values())),
                "beam_kwh_m2": {k: f["beam_kwh_m2"] for k, f in blk["faces"].items()},
                "sky_view_mean": {k: f["sky_view_mean"] for k, f in blk["faces"].items()},
                "years_area_mean": blk["object"]["years_area_mean"],
                "years_5pct_area": blk["object"]["years_5pct_area"],
            }
        directions = {
            f"az_sub={a},el_step={e:g}": {facet: {k: (_r(v, 5) if isinstance(v, float) else v) for k, v in fut_dir[(a, e, facet)].result().items()} for facet in ("ust_alcak", "basamak")}
            for a, e in CONV_DIRECTIONS
        }

    def ratio(a: float, b: float) -> float:
        return _r(a / b, 3)

    relative = {}
    for site in SITE_KEYS:
        box = results[site]["kutu"]["object"]
        relative[site] = {
            shape: {
                "area_mean_time_vs_box": ratio(results[site][shape]["object"]["years_area_mean"], box["years_area_mean"]),
                "5pct_area_time_vs_box": ratio(results[site][shape]["object"]["years_5pct_area"], box["years_5pct_area"]),
            }
            for shape in SHAPES if shape != "kutu"
        }
    relative["golgeli_vs_acik"] = {
        shape: {
            "area_mean_time_ratio": ratio(results["golgeli"][shape]["object"]["years_area_mean"], results["acik"][shape]["object"]["years_area_mean"]),
            "5pct_area_time_ratio": ratio(results["golgeli"][shape]["object"]["years_5pct_area"], results["acik"][shape]["object"]["years_5pct_area"]),
        }
        for shape in SHAPES
    }

    evidence = {
        "milestone": "nesne şekli",
        "decisions": ["K-032", "K-018", "K-022", "K-024", "K-026", "K-030"],
        "method": {
            "spacing_m": SPACING_M,
            "subdivision": "üçgen başına k² eş alt üçgen, k = ceil(en uzun kenar / spacing); ağırlık merkezi, alan ağırlığı",
            "self_shadow": "Möller–Trumbore, dışa ofset 1e-6 m, yalnız yüz düzleminin önündeki üçgenler",
            "object_view": {"n_azimuth": N_AZIMUTH, "az_sub": AZ_SUB, "el_step_deg": EL_STEP_DEG},
            "blocked_by_object": "M8 engelleriyle aynı: kısa dalga katkı yok, uzun dalga hava sıcaklığında",
            "damage_area_fractions": list(AREA_FRACTIONS),
            "temp_models": list(TEMP_MODELS),
        },
        "inputs": {"tmy": TMY_NAME, "tmy_sha256": _sha(raw / TMY_NAME),
                   "ahn": {f"{s}_{k}": _sha(fetch.ahn_path(raw, s, k, HALF_SIZE_M)) for s in SITE_KEYS for k in ("dsm_05m", "dtm_05m")}},
        "sites": site_info,
        "results": results,
        "relative": relative,
        "validation": {
            "box_grid_equivalence": box_check,
            "convergence_spacing": {"site": CONV_SITE, "shape": CONV_SHAPE, "runs": conv},
            "convergence_directions": {"site": CONV_SITE, "shape": CONV_SHAPE, "runs": directions},
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"-> {args.out}  ({time.perf_counter() - t_start:.0f} s)")


if __name__ == "__main__":
    main()
