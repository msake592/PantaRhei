"""DDA değerlendirmesi: sabit adımlı nokta ışını ile tam piksel geçişinin
(Amanatides–Woo DDA, `shadow.point_sunlit_dda`) gerçek veride karşılaştırması.

DENEYSEL: üretim çekirdeği değişmez; bu betik yalnızca karar için kanıt üretir.

Kullanım:
    python -m pantarhei.reproduce_dda_eval [--raw data/raw]
        [--out decisions/evidence/dda_evaluation.json]

Hesaplananlar:
- M5 kutusu (K-018, 0,25 m yüz ızgarası): her konumda yüz ve kutu yıllık
  dozu; ışın adımı 0,5 / 0,25 / 0,125 / 0,05 m ve DDA; "gölgeli % daha az".
- M6 zemin pikselleri (K-020, 10 m yarıçap): yıllık yatay doğrudan, adım
  0,25 m ve DDA; SOLWEIG ortalaması `solweig_comparison.json`'dan okunur
  (aynı pikseller, aynı saatler; SOLWEIG yeniden koşturulmaz).
- Saat-nokta düzeyinde tek yönlülük: DDA'nın güneşli dediği ama adımın
  gölge dediği örnek sayısı (beklenen 0).
- Süreler (yalnızca ekrana).
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np

from pantarhei import dose, fetch
from pantarhei.config import SITES
from pantarhei.irradiance import BOX_FACES, TMY_OFFSET_MINUTES
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.shadow import point_sunlit, point_sunlit_dda
from pantarhei.solar import tmy_solar_position
from pantarhei.solweig_compare import ground_pixels

HALF_SIZE_M = 300.0
FACES = tuple(f for f in BOX_FACES if f.key != "alt")
STEPS_M = (0.5, 0.25, 0.125, 0.05)
RADIUS_M = 10.0
MAX_ABOVE_GROUND_M = 0.5


def _r(v: float, n: int = 2) -> float:
    return round(float(v), n)


def _box(args, kernel, step, timings, label):
    """`dose.box_dose`'u seçilen çekirdekle koşturur (dose modülü değiştirilmeden)."""
    original = dose.point_sunlit
    if kernel == "dda":
        dose.point_sunlit = lambda d, x, y, z, h, az, step_m=None: point_sunlit_dda(d, x, y, z, h, az)
    try:
        t0 = time.perf_counter()
        res = dose.box_dose(*args, spacing_m=0.25, step_m=step, faces=FACES)
        timings[label] = time.perf_counter() - t0
    finally:
        dose.point_sunlit = original
    faces = {f.key: res[f.key].shaded_kwh_m2 for f in FACES}
    faces["box"] = sum(res[f.key].shaded_kwh_m2 * res[f.key].area_m2 for f in FACES)
    return faces, res


def site_block(raw: Path, key: str, tmy, sw: dict, timings: dict) -> tuple[dict, dict]:
    site = SITES[key]
    dsm = load_raster(fetch.ahn_path(raw, key, "dsm_05m", HALF_SIZE_M))
    dtm = load_raster(fetch.ahn_path(raw, key, "dtm_05m", HALF_SIZE_M))
    x, y = site.rd()
    ground = float(dtm.values[dtm.rowcol(x, y)])
    sun = tmy_solar_position(tmy.index, site.lat, site.lon, TMY_OFFSET_MINUTES)
    h, az = sun.apparent_elevation_deg, sun.azimuth_deg
    dni = tmy["dni_w_m2"].to_numpy(dtype=float)
    args = (dsm, x, y, ground, dni, h, az)

    box = {}
    runs = {}
    for st in STEPS_M:
        box[f"step_{st}"], runs[f"step_{st}"] = _box(args, "step", st, timings, f"{key}_box_step_{st}")
    box["dda"], runs["dda"] = _box(args, "dda", None, timings, f"{key}_box_dda")

    # Tek yönlülük: DDA güneşli & adım gölge (beklenen 0), DDA gölge & adım güneşli.
    one_sided = {}
    for k, r in runs.items():
        if k == "dda":
            continue
        dda_lit = np.concatenate([runs["dda"][f.key].point_sunlit_hours for f in FACES])
        st_lit = np.concatenate([r[f.key].point_sunlit_hours for f in FACES])
        one_sided[k] = {
            "points_where_step_has_fewer_sunlit_hours_than_dda": int(np.sum(st_lit < dda_lit)),
            "extra_sunlit_point_hours_in_step": int(np.sum(st_lit - dda_lit)),
        }

    # M6 zemin pikselleri.
    pts = ground_pixels(dsm, dtm, x, y, RADIUS_M, MAX_ABOVE_GROUND_M)
    hours = np.flatnonzero(np.isfinite(dni) & (dni > 0) & (h > 0))
    w = dni[hours] * np.sin(np.radians(h[hours]))
    lit = {}
    for name, fn in (
        ("step_0.25", lambda px, py, pz: point_sunlit(dsm, px, py, pz, h[hours], az[hours]).sunlit),
        ("dda", lambda px, py, pz: point_sunlit_dda(dsm, px, py, pz, h[hours], az[hours]).sunlit),
    ):
        t0 = time.perf_counter()
        lit[name] = np.stack([fn(pts.x_m[j], pts.y_m[j], pts.z_m[j]) for j in range(pts.x_m.size)], axis=1)
        timings[f"{key}_ground_{name}"] = time.perf_counter() - t0
    H = {k: float((w[:, None] * v).sum(axis=0).mean() / 1000.0) for k, v in lit.items()}
    sw_mean = sw["sites"][key]["horizontal_direct_kwh_m2"]["mean_solweig_with_our_sun"]
    ground_block = {
        "n_pixels": int(pts.x_m.size),
        "mean_kwh_m2": {k: _r(v) for k, v in H.items()} | {"solweig_our_sun": sw_mean},
        "diff_solweig_vs_ours_pct": {k: _r(100 * (sw_mean - v) / v) for k, v in H.items()},
        "pixel_hours_dda_shade_step_sunlit": int(np.sum(lit["step_0.25"] & ~lit["dda"])),
        "pixel_hours_dda_sunlit_step_shade": int(np.sum(~lit["step_0.25"] & lit["dda"])),
    }
    return {
        "box_shaded_kwh_m2": {k: {f: _r(v) for f, v in d.items()} for k, d in box.items()},
        "one_sided_check": one_sided,
        "ground_pixels": ground_block,
    }, {"box": box, "ground": H}


def compute(raw: Path, sw_path: Path) -> tuple[dict, dict]:
    tmy = pvgis.load_tmy(fetch.tmy_path(raw, False)).data
    sw = json.loads(sw_path.read_text(encoding="utf-8"))
    timings: dict = {}
    sites, raw_vals = {}, {}
    for key in SITES:
        sites[key], raw_vals[key] = site_block(raw, key, tmy, sw, timings)
    a, b = raw_vals["acik"], raw_vals["golgeli"]
    rel_box = {k: _r(100 * (1 - b["box"][k]["box"] / a["box"][k]["box"])) for k in a["box"]}
    rel_ground = {k: _r(100 * (1 - b["ground"][k] / a["ground"][k])) for k in a["ground"]}
    rel_ground["solweig_our_sun"] = sw["relative"]["golgeli_less_than_acik_pct"]["solweig_with_our_sun"]
    result = {
        "description": "DDA (exact pixel traversal) vs fixed-step point ray; experimental, production unchanged",
        "sites": sites,
        "golgeli_less_than_acik_pct": {"box_total": rel_box, "ground_pixels_horizontal": rel_ground},
    }
    return result, timings


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw", type=Path, default=Path("data/raw"))
    p.add_argument("--solweig", type=Path, default=Path("decisions/evidence/solweig_comparison.json"))
    p.add_argument("--out", type=Path, default=Path("decisions/evidence/dda_evaluation.json"))
    a = p.parse_args(argv)
    result, timings = compute(a.raw, a.solweig)
    a.out.write_text(json.dumps(result, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    for k, v in timings.items():
        print(f"{k}: {v:.1f} s")
    print(f"-> {a.out}")


if __name__ == "__main__":
    main()
