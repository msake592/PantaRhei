"""M5: iki konumda kutunun her yüzü için yıllık doğrudan ışınım dozu.

Kullanım:
    python -m pantarhei.reproduce_annual_dose [--raw data/raw]
        [--out decisions/evidence/annual_dose.json]

Hesaplananlar (PVGIS TMY, saat ortası K-015; görünür Güneş K-017; nokta
ışını, DDA K-016/K-022; AHN'ye hizalı ortak 360 m pencere ve taban
maskeleme, `sites.py`, K-033):
- Her yüz: gölgesiz ve gölgeli yıllık doğrudan doz (kWh/m² ve MJ/m²),
  soğurulan doz (α, K-011; yaklaşık), güneşli kesir, eksik saatler.
- Kutu toplamı: Σ alan · doz (kWh/yıl) ve alan ağırlıklı ortalama.
- Konumlar arası: gölgeli / açık oranı ve "% daha az" (K-001, K-002).
- Ayrıklaştırma: yüz örnekleme aralığı (merkez, 0,5, 0,25, 0,125 m).
- Zemine yakınlık: dikey yüzlerde en alt sıra noktalarının güneşli saatleri
  (DSM gürültüsüne duyarlılık göstergesi).
- Işın çekirdeği (K-022): sonuç tam piksel geçişiyle (DDA) hesaplanır,
  adım parametresi yoktur. Yakınsama kanıtı olarak sabit adımlı
  karşılaştırma çekirdeği 0,5 / 0,25 / 0,125 / 0,05 m adımla da koşturulur;
  adım küçüldükçe sonuç DDA'ya tek yönde yaklaşır (sabit adım gölgeyi
  yalnızca kaçırır). K-021'in adım bandının yerini aldı.
- Konum duyarlılığı (K-033): kutunun güneybatı köşesine bitişik cisim
  silinmiş ("cisimsiz") değer ve kutu ±2 m içinde 1 m adımla kaydırılınca
  (13 yerleşim) kutu toplamının ve göreceli farkın bandı. Geçersiz
  yerleşimler (taban zemin değil) banda girmez, sayısı raporlanır.
- Uzun vade: N yıllık doz = N × tipik yıl (K-019), örnek olarak 10 yıl.
- Doğrulama: gölgesiz değerler M3 kanıtıyla (`unshaded_irradiance.json`);
  gölgesiz yatay doz TMY'deki GHI − DHI toplamıyla (PVGIS'in kendi
  doğrudan yatay bileşeni; bağımsız Güneş konumu ve zamanlaması).

Çıktı deterministiktir (yuvarlanmış sayılar, sıralı anahtarlar); süreler
yalnızca ekrana basılır.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np

from pantarhei import fetch
from pantarhei.config import MATERIAL, SITES
from pantarhei.dose import BOX, MJ_PER_KWH, absorbed_kwh_m2, box_dose, cumulative_kwh_m2
from pantarhei.irradiance import BOX_FACES, TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.paths import ensure_repo_root, input_evidence
from pantarhei.placement import Placement, evaluate_many
from pantarhei.sites import (
    CLEAR_MARGIN_M,
    SITE_WINDOW_HALF_SIZE_M,
    load_site_scene,
    site_window_inputs,
    site_window_paths,
)
from pantarhei.solar import tmy_solar_position

NEIGHBOUR_RADIUS_M = 2.0  # konum bandı: kutu merkezi bu yarıçap içinde kaydırılır
NEIGHBOUR_STEP_M = 1.0
EXAMPLE_YEARS = 10  # N yıllık doz örneği (K-019: TMY × N)
SPACING_M = 0.25  # sonuç örnekleme aralığı
CONVERGENCE_SPACINGS = (None, 0.5, 0.25, 0.125)  # None = yüz merkezi
CONVERGENCE_RAY_STEPS_M = (0.5, 0.25, 0.125, 0.05)  # sabit adım -> DDA yakınsaması (K-022)
FACES = tuple(f for f in BOX_FACES if f.key != "alt")  # alt yüz zeminde, doz 0 (testte)


def _r(value: float, ndigits: int = 1) -> float:
    return round(float(value), ndigits)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _label(spacing: float | None) -> str:
    return "center" if spacing is None else f"{spacing}"


def neighbour_offsets(radius_m: float = NEIGHBOUR_RADIUS_M, step_m: float = NEIGHBOUR_STEP_M) -> list[tuple[float, float]]:
    """Yarıçap içindeki (dx, dy) kaydırmaları, metre; (0, 0) dahil."""
    n = int(np.floor(radius_m / step_m + 1e-9))
    k = np.arange(-n, n + 1) * step_m
    return [(float(dx), float(dy)) for dy in k for dx in k if np.hypot(dx, dy) <= radius_m + 1e-9]


def site_block(raw: Path, key: str, tmy, timings: dict, workers: int) -> dict:
    site = SITES[key]
    scene = load_site_scene(raw, key)
    x, y, ground = scene.x, scene.y, scene.ground_z

    sun = tmy_solar_position(tmy.index, site.lat, site.lon, TMY_OFFSET_MINUTES)
    dni = tmy["dni_w_m2"].to_numpy()
    args = (scene.dsm, x, y, ground, dni, sun.apparent_elevation_deg, sun.azimuth_deg)

    runs = {}
    for spacing in CONVERGENCE_SPACINGS:
        t0 = time.perf_counter()
        runs[_label(spacing)] = box_dose(*args, spacing_m=spacing, faces=FACES)
        timings[f"{key}_spacing_{_label(spacing)}"] = time.perf_counter() - t0
    main = runs[_label(SPACING_M)]

    step_runs = {}
    for step in CONVERGENCE_RAY_STEPS_M:
        t0 = time.perf_counter()
        step_runs[f"{step}"] = box_dose(*args, spacing_m=SPACING_M, step_m=step, faces=FACES)
        timings[f"{key}_ray_step_{step}"] = time.perf_counter() - t0
    step_runs["dda"] = main
    step_totals = {k: sum(r[f.key].shaded_kwh_m2 * r[f.key].area_m2 for f in FACES) for k, r in step_runs.items()}

    faces = {}
    for f in FACES:
        d = main[f.key]
        absorbed = absorbed_kwh_m2(d.shaded_kwh_m2, MATERIAL.solar_absorptance)
        block = {
            "area_m2": d.area_m2,
            "n_points": d.n_points,
            "unshaded_kwh_m2": _r(d.unshaded_kwh_m2),
            "shaded_kwh_m2": _r(d.shaded_kwh_m2),
            "shaded_mj_m2": _r(d.shaded_kwh_m2 * MJ_PER_KWH, 0),
            "absorbed_kwh_m2_approx": None if absorbed is None else _r(absorbed),
            "shading_loss_pct": _r(100 * (1 - d.shaded_kwh_m2 / d.unshaded_kwh_m2), 1) if d.unshaded_kwh_m2 else None,
            "beam_hours": d.beam_hours,
            "mean_sunlit_fraction_beam_hours": _r(np.nanmean(d.sunlit_fraction), 3) if d.beam_hours else None,
            "missing_dni_hours": d.missing_dni_hours,
            "missing_dsm_samples": d.missing_dsm_samples,
            "spacing_convergence_kwh_m2": {k: _r(r[f.key].shaded_kwh_m2, 2) for k, r in runs.items()},
            "ray_step_convergence_kwh_m2": {k: _r(r[f.key].shaded_kwh_m2, 2) for k, r in step_runs.items()},
        }
        if f.normal_enu[2] == 0.0 and d.beam_hours:
            # Satırlar: meshgrid "ij" -> nokta = (u, v), v en hızlı; v = 0 en alt sıra.
            n_rows = int(round(BOX.height_m / SPACING_M))
            per_point = d.point_sunlit_hours.reshape(-1, n_rows)
            block["sunlit_hours_lowest_row_mean"] = _r(per_point[:, 0].mean(), 1)
            block["sunlit_hours_other_rows_mean"] = _r(per_point[:, 1:].mean(), 1)
        faces[f.key] = block

    # K-033: bitişik cisim silinmiş varyant ve kutunun yakın çevresi.
    t0 = time.perf_counter()
    clear = load_site_scene(raw, key, CLEAR_MARGIN_M)
    clear_run = box_dose(clear.dsm, *args[1:], spacing_m=SPACING_M, faces=FACES)
    clear_total = sum(clear_run[f.key].shaded_kwh_m2 * clear_run[f.key].area_m2 for f in FACES)
    offsets = neighbour_offsets()
    moved = evaluate_many(
        scene.dsm_unmasked, scene.dtm, [Placement(x + dx, y + dy) for dx, dy in offsets],
        dni, sun.apparent_elevation_deg, sun.azimuth_deg, SPACING_M, workers=workers,
    )
    moved_totals = np.array([m.total_kwh for m in moved])
    timings[f"{key}_sensitivity"] = time.perf_counter() - t0

    total = sum(main[f.key].shaded_kwh_m2 * main[f.key].area_m2 for f in FACES)
    total_unshaded = sum(main[f.key].unshaded_kwh_m2 * main[f.key].area_m2 for f in FACES)
    area = sum(main[f.key].area_m2 for f in FACES)
    return {
        "input": {
            **site_window_inputs(raw),
            "ground_z_nap_m": _r(ground, 3),
            "footprint_max_object_height_m": _r(scene.check.max_object_height_m, 3),
        },
        "faces": faces,
        "box": {
            "exposed_area_m2": area,
            "shaded_kwh_per_year": _r(total),
            "unshaded_kwh_per_year": _r(total_unshaded),
            "area_weighted_shaded_kwh_m2": _r(total / area),
            "ray_step_convergence_shaded_kwh_per_year": {k: _r(v) for k, v in step_totals.items()},
            f"shaded_kwh_{EXAMPLE_YEARS}_years_typical": _r(cumulative_kwh_m2(total, EXAMPLE_YEARS), 0),
            "absorbed_kwh_per_year_approx": _r(absorbed_kwh_m2(total, MATERIAL.solar_absorptance))
            if MATERIAL.solar_absorptance is not None
            else None,
        },
        "sensitivity": {
            "without_adjacent_object": {
                "clear_margin_m": CLEAR_MARGIN_M,
                "box_shaded_kwh_per_year": _r(clear_total),
                "faces_shaded_kwh_m2": {f.key: _r(clear_run[f.key].shaded_kwh_m2) for f in FACES},
            },
            "neighbourhood": {
                "radius_m": NEIGHBOUR_RADIUS_M,
                "step_m": NEIGHBOUR_STEP_M,
                "n_placements": len(offsets),
                "n_invalid": int(np.isnan(moved_totals).sum()),
                "box_shaded_kwh_per_year_min_median_max": [
                    _r(np.nanmin(moved_totals)), _r(np.nanmedian(moved_totals)), _r(np.nanmax(moved_totals))
                ],
                "box_shaded_kwh_per_year_by_offset": {
                    f"dx={dx:+g},dy={dy:+g}": None if np.isnan(v) else _r(v) for (dx, dy), v in zip(offsets, moved_totals)
                },
            },
        },
        "_raw_clear": clear_total,
        "_raw_moved": moved_totals,
        "_raw": {f.key: main[f.key].shaded_kwh_m2 for f in FACES} | {"box": total},
        "_raw_steps": {
            k: {f.key: r[f.key].shaded_kwh_m2 for f in FACES} | {"box": step_totals[k]} for k, r in step_runs.items()
        },
    }


def compute(raw: Path, m3_evidence: Path, workers: int = 1) -> tuple[dict, dict]:
    tmy_path = fetch.tmy_path(raw, False)
    tmy = pvgis.load_tmy(tmy_path).data
    timings: dict = {}
    sites = {key: site_block(raw, key, tmy, timings, workers) for key in SITES}

    raw_a, raw_b = sites["acik"].pop("_raw"), sites["golgeli"].pop("_raw")
    steps_a, steps_b = sites["acik"].pop("_raw_steps"), sites["golgeli"].pop("_raw_steps")
    comparison = {}
    for k in raw_a:
        if raw_a[k] <= 0:
            continue
        comparison[k] = {
            "golgeli_over_acik": _r(raw_b[k] / raw_a[k], 3),
            "golgeli_less_than_acik_pct": _r(100 * (1 - raw_b[k] / raw_a[k]), 1),
            "golgeli_less_than_acik_pct_ray_step_convergence": {
                st: _r(100 * (1 - steps_b[st][k] / steps_a[st][k]), 2) for st in steps_a
            },
        }

    # K-033: açık konum yerinde sabit; gölgeli konum cisimsiz / kaydırılmış.
    clear_a, clear_b = sites["acik"].pop("_raw_clear"), sites["golgeli"].pop("_raw_clear")
    moved_a, moved_b = sites["acik"].pop("_raw_moved"), sites["golgeli"].pop("_raw_moved")
    pct = 100 * (1 - moved_b / raw_a["box"])
    comparison["box"]["golgeli_less_than_acik_pct_without_adjacent_object"] = _r(100 * (1 - clear_b / clear_a), 1)
    comparison["box"]["golgeli_less_than_acik_pct_neighbourhood_min_median_max"] = [
        _r(np.nanmin(pct)), _r(np.nanmedian(pct)), _r(np.nanmax(pct))
    ]
    comparison["box"]["acik_neighbourhood_spread_pct"] = _r(100 * (np.nanmax(moved_a) / np.nanmin(moved_a) - 1), 2)

    # Doğrulama 1: gölgesiz yüzler M3 kanıtıyla aynı mı? (M3 konum ortalaması kullanır.)
    m3 = json.loads(m3_evidence.read_text(encoding="utf-8"))["annual_unshaded_beam_by_face"]
    m3_check = {
        key: {f.key: _r(sites[key]["faces"][f.key]["unshaded_kwh_m2"] - m3[f.key]["midpoint_kwh_m2"], 1) for f in FACES}
        for key in SITES
    }

    # Doğrulama 2: PVGIS'in doğrudan yatay bileşeni (GHI − DHI) ile bizim DNI · sin h.
    pvgis_beam_h = float((tmy["ghi_w_m2"] - tmy["dhi_w_m2"]).sum() / 1000.0)
    ours = {key: sites[key]["faces"]["ust"]["unshaded_kwh_m2"] for key in SITES}
    pvgis_check = {
        "pvgis_ghi_minus_dhi_kwh_m2": _r(pvgis_beam_h),
        "ours_top_unshaded_kwh_m2": ours,
        "diff_pct": {k: _r(100 * (v / pvgis_beam_h - 1), 2) for k, v in ours.items()},
    }

    result = {
        "settings": {
            "half_size_m": SITE_WINDOW_HALF_SIZE_M,
            "window": "AHN-aligned map window shared by both sites; box footprint masked DSM->DTM (K-033)",
            "box_m": {"length_ew": BOX.length_ew_m, "width_ns": BOX.width_ns_m, "height": BOX.height_m},
            "spacing_m": SPACING_M,
            "ray_kernel": "exact pixel traversal (Amanatides-Woo DDA), pixel = full column (K-022)",
            "convergence_ray_steps_m": list(CONVERGENCE_RAY_STEPS_M),
            "timing": "hour midpoint (K-015)",
            "elevation": "apparent (K-017)",
            "component": "direct beam only (K-004)",
            "multi_year": "N years = N x typical year (TMY); interannual variability not reported (K-019)",
            "absorptance": MATERIAL.solar_absorptance,
            "absorptance_source": MATERIAL.source,
            "tmy_file": tmy_path.name,
            "tmy_sha256": _sha(tmy_path),
            "tmy_missing_dni_hours": int(tmy["dni_w_m2"].isna().sum()),
            "input_evidence_sha256": input_evidence(m3_evidence),
        },
        "sites": sites,
        "comparison": comparison,
        "validation": {"unshaded_minus_m3_kwh_m2": m3_check, "pvgis_horizontal_beam": pvgis_check},
    }
    return result, timings


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--m3", type=Path, default=Path("decisions/evidence/unshaded_irradiance.json"))
    parser.add_argument("--out", type=Path, default=Path("decisions/evidence/annual_dose.json"))
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    needed = [fetch.tmy_path(args.raw, False), *site_window_paths(args.raw).values()]
    if not all(p.exists() for p in needed):
        fetch.main(["--out", str(args.raw)])
    result, timings = compute(args.raw, args.m3, args.workers)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, value in timings.items():
        print(f"{name}: {value:.1f} s")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
