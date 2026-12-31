"""Bölgenin 1 m karo haritasını hesaplar ve web sayfasının okuduğu dosyayı yazar (K-035).

Kullanım (önce `python -m pantarhei.fetch [--region ...]`; BGT yoksa indirilir):
    python -m pantarhei.build_tiles [--region configs/regions/<bölge>.toml]
        [--raw data/raw] [--web web] [--evidence decisions/evidence]

Çıktı:
- `web/data/<bölge>.js`: karo değerleri, zemin ve yükseklik altlığı. JSON'dur,
  başında bir atama vardır; böylece sayfa sunucusuz (file://) da açılır.
- `web/data/index.js`: hazır bölgelerin listesi (klasördeki dosyalardan).
- `decisions/evidence/tiles_<bölge>.json`: girdilerin SHA-256'ları, özet ve iki
  hata ölçümü (deterministik, sabit tohum):
  1. Yüz merkezi: rastgele karolar 0,25 m yüz ızgarasıyla yeniden hesaplanır.
  2. Yuvarlama: rastgele konumların kendi değeri, düştükleri karonunkiyle
     karşılaştırılır.

Değerler, aynı bölgede engelsiz duran kutunun (yaw 0) binde biri olarak yazılır;
oranın mutlak karşılığı `reference` alanındadır, bölgeler onunla karşılaştırılır.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
from shapely.geometry import box as rectangle
from shapely.geometry import mapping

from pantarhei import fetch, ground
from pantarhei.config import MAP_WINDOW_KEY
from pantarhei.damage import DEFAULT_MATERIAL, load_material
from pantarhei.loaders import pvgis
from pantarhei.loaders.ahn import load_raster
from pantarhei.paths import ensure_repo_root
from pantarhei.placement import Placement, load_config
from pantarhei.region import DEFAULT_REGION, load_region
from pantarhei.tiles import (
    BANNED,
    NOT_FLAT,
    OK,
    TEMP_MODELS,
    TILE_M,
    UNKNOWN,
    damage_inputs,
    evaluate,
    placement_value,
    tile_grid,
    tile_status,
    wgs84_affine,
)

YAWS_DEG = (0.0, 90.0)
FULL_SPACING_M = 0.25
SEED = 0


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _error_summary(err_pct: np.ndarray) -> dict:
    a = np.abs(err_pct)
    return {
        "n": int(a.size),
        "abs_median_pct": round(float(np.median(a)), 2),
        "abs_p95_pct": round(float(np.percentile(a, 95)), 2),
        "abs_max_pct": round(float(a.max()), 2),
        "share_over_5_pct": round(100 * float(np.mean(a > 5)), 1),
        "mean_pct": round(float(err_pct.mean()), 2),
    }


def _polygons(window, bounds) -> list[dict]:
    """Altlık: harita alanına kırpılmış BGT çokgenleri, sol üst köşeye göre metre (0,1 m)."""
    clip = rectangle(*bounds)
    out = []
    for f in window.features:
        if f.level is not None and f.level < 0:
            continue
        g = f.geometry.intersection(clip)
        parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0.05]
        for p in parts:
            rings = [[[round(x - bounds[0], 1), round(bounds[3] - y, 1)] for x, y in r] for r in mapping(p)["coordinates"]]
            out.append({"c": f.collection, "f": f.functie, "r": rings})
    return out


def _heights_dm(dsm, dtm, grid) -> str:
    """0,5 m DSM − DTM, desimetre (0–254; 255 = veri yok), base64. Yalnız altlık çizimi için."""
    row, col = dsm.fractional_rowcol(grid.x_min, grid.y_max)
    r, c = int(round(float(row))), int(round(float(col)))
    k = int(round(TILE_M / dsm.pixel_size_m[0]))
    sl = slice(r, r + k * grid.n_rows), slice(c, c + k * grid.n_cols)
    h = 10 * (dsm.values[sl] - dtm.values[sl])
    # DTM bina ve su altında yoktur; oralarda altlık BGT çokgenleridir.
    return base64.b64encode(np.where(np.isfinite(h), np.clip(np.round(h), 0, 254), 255).astype("uint8").tobytes()).decode()


def write_index(data_dir: Path) -> None:
    """Klasördeki bölge dosyalarından listeyi yeniden yazar."""
    regions = []
    for path in sorted(data_dir.glob("*.js")):
        if path.name != "index.js":
            d = json.loads(path.read_text(encoding="utf-8").split("] = ", 1)[1].rstrip().rstrip(";"))
            regions.append({"key": d["key"], "name": d["name"]})
    text = json.dumps(regions, ensure_ascii=False)
    (data_dir / "index.js").write_text(f"window.PANTARHEI_REGIONS = {text};\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--region", type=Path, default=DEFAULT_REGION)
    parser.add_argument("--config", type=Path, default=Path("configs/m7_placement.toml"), help="kutu boyutu buradan okunur")
    parser.add_argument("--raw", type=Path, default=Path("data/raw"))
    parser.add_argument("--web", type=Path, default=Path("web"))
    parser.add_argument("--evidence", type=Path, default=Path("decisions/evidence"))
    parser.add_argument("--ground-rules", type=Path, default=ground.DEFAULT_RULES)
    parser.add_argument("--n-full", type=int, default=40, help="0,25 m ızgarayla denetlenen karo sayısı")
    parser.add_argument("--n-offset", type=int, default=300, help="yuvarlama hatası için rastgele konum sayısı")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    t0 = time.perf_counter()

    region = load_region(args.region)
    cfg = load_config(args.config, region)
    if cfg.pedestal_m:
        raise SystemExit("Karo haritası kaidesiz kutu içindir")
    raw = region.raw_dir(args.raw)
    tmy_path = fetch.tmy_path(raw, False)
    ahn = {c: fetch.ahn_path(raw, MAP_WINDOW_KEY, c, region.window_half_size_m) for c in ("dsm_05m", "dtm_05m")}
    missing = [str(p) for p in (tmy_path, *ahn.values()) if not p.exists()]
    if missing:
        raise SystemExit(f"Eksik veri: {missing}. Önce: python -m pantarhei.fetch --region {args.region}")
    tmy = pvgis.load_tmy(tmy_path)
    if abs(tmy.latitude - region.lat) > 0.01 or abs(tmy.longitude - region.lon) > 0.01:
        raise SystemExit(f"TMY başka bir konumun: {tmy.latitude}, {tmy.longitude}")
    dsm, dtm = load_raster(ahn["dsm_05m"]), load_raster(ahn["dtm_05m"])
    inputs = damage_inputs(tmy.data, region.lat, region.lon, load_material(DEFAULT_MATERIAL))

    grid, box = tile_grid(region), cfg.box
    pad = float(np.hypot(box.length_ew_m, box.width_ns_m)) / 2 + 1.0
    b = region.extent_rd
    window = ground.load_or_download((b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad), args.raw / "bgt")
    rules = ground.load_rules(args.ground_rules)

    # 1. Karo durumu, sonra yalnız uygun karoların hesabı.
    n = grid.n_rows * grid.n_cols
    centers = [grid.center(i // grid.n_cols, i % grid.n_cols) for i in range(n)]
    placements = {yaw: [Placement(x, y, yaw, box) for x, y in centers] for yaw in YAWS_DEG}
    status, reasons = {}, {}
    for yaw, ps in placements.items():
        res = [tile_status(dsm, dtm, p, window, rules) for p in ps]
        status[yaw] = np.array([r[0] for r in res])
        reasons[yaw] = ["; ".join(r[1]) for r in res]
    ok = {yaw: np.flatnonzero(status[yaw] == OK) for yaw in YAWS_DEG}
    jobs: list[tuple[Placement, float | None]] = [(placements[yaw][i], None) for yaw in YAWS_DEG for i in ok[yaw]]
    print(f"{region.name}: {grid.n_cols}×{grid.n_rows} karo, {len(jobs)} yerleşim hesaplanacak")
    if not jobs:
        raise SystemExit("Uygun karo yok")
    ref = placement_value(dsm, dtm, jobs[0][0], inputs, unshaded=True)  # ilk iş yaw 0; engelsizde yer önemsiz
    values = evaluate(dsm, dtm, inputs, jobs, args.workers)
    print(f"karolar: {time.perf_counter() - t0:.0f} s")

    scale = np.array([*ref.rates, ref.beam_kwh])
    layers, k = {}, 0
    for yaw in YAWS_DEG:
        v = np.full((n, 4), np.nan)
        for i in ok[yaw]:
            v[i] = np.array([*values[k].rates, values[k].beam_kwh]) / scale
            k += 1
        layers[yaw] = v

    # 2. Hata ölçümleri (ana sıcaklık modeli).
    rng = np.random.default_rng(SEED)
    pick = rng.choice(len(jobs), min(args.n_full, len(jobs)), replace=False)
    full = evaluate(dsm, dtm, inputs, [(jobs[i][0], FULL_SPACING_M) for i in pick], args.workers)
    centre_err = np.array([100 * (values[i].rates[0] / f.rates[0] - 1) for i, f in zip(pick, full)])
    offs, tile_rate, off_invalid = [], [], 0
    for i in rng.choice(ok[0.0], min(args.n_offset, ok[0.0].size), replace=False):
        dx, dy = rng.uniform(-TILE_M / 2, TILE_M / 2, 2)
        p = Placement(centers[i][0] + dx, centers[i][1] + dy, 0.0, box)
        if tile_status(dsm, dtm, p, window, rules)[0] != OK:
            off_invalid += 1
            continue
        offs.append((p, None))
        tile_rate.append(layers[0.0][i, 0] * scale[0])
    off_val = np.array([v.rates[0] for v in evaluate(dsm, dtm, inputs, offs, args.workers)])
    round_err = 100 * (np.array(tile_rate) / off_val - 1)

    # 3. Sayfa dosyası.
    legend = sorted({r for yaw in YAWS_DEG for r, s in zip(reasons[yaw], status[yaw]) if s != OK})

    def permille(a: np.ndarray) -> list[int | None]:
        return [None if not np.isfinite(x) else int(round(1000 * x)) for x in a]

    page = {
        "schema": 1,
        "key": region.key,
        "name": region.name,
        "grid": {"x_min": grid.x_min, "y_max": grid.y_max, "cols": grid.n_cols, "rows": grid.n_rows, "tile_m": TILE_M},
        "center_wgs84": [region.lat, region.lon],
        "wgs84_to_rd": wgs84_affine(region),
        "box_m": [box.length_ew_m, box.width_ns_m, box.height_m],
        "material": inputs.material.name,
        "weather": f"PVGIS TMY, {tmy.radiation_db}",
        "reference": {"rates": [round(r, 1) for r in ref.rates], "beam_kwh": round(ref.beam_kwh, 1)},
        "reasons": legend,
        "yaws": [
            {
                "yaw_deg": yaw,
                "status": "".join(str(s) for s in status[yaw]),
                "reason": [legend.index(r) if s != OK else None for r, s in zip(reasons[yaw], status[yaw])],
                **{m: permille(layers[yaw][:, j]) for j, m in enumerate((*TEMP_MODELS, "beam"))},
            }
            for yaw in YAWS_DEG
        ],
        "ground": _polygons(window, (grid.x_min, grid.y_max - grid.n_rows, grid.x_min + grid.n_cols, grid.y_max)),
        "heights_dm": _heights_dm(dsm, dtm, grid),
    }
    data_dir = args.web / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    js = json.dumps(page, ensure_ascii=False, separators=(",", ":"))
    out = data_dir / f"{region.key}.js"
    out.write_text(f"(window.PANTARHEI = window.PANTARHEI || {{}})[{json.dumps(region.key)}] = {js};\n", encoding="utf-8")
    write_index(data_dir)

    names = {OK: "uygun", NOT_FLAT: "zemin düz ya da boş değil", BANNED: "yasak zemin", UNKNOWN: "zemin bilinmiyor"}
    evidence = {
        "decisions": ["K-035", "K-034", "K-030", "K-028", "K-023"],
        "inputs": {
            "region": str(args.region),
            "tmy_sha256": _sha(tmy_path),
            "dsm_sha256": _sha(ahn["dsm_05m"]),
            "dtm_sha256": _sha(ahn["dtm_05m"]),
            "ground_rules_sha256": _sha(args.ground_rules),
            "box_m": page["box_m"],
            "material": inputs.material.key,
        },
        "reference_unshaded": page["reference"],
        "yaw": {
            f"{yaw:g}": {
                "tiles": {names[s]: int((status[yaw] == s).sum()) for s in names},
                "rate_pct_of_unshaded": {
                    f"p{q}": round(100 * float(np.nanpercentile(layers[yaw][:, 0], q)), 1) for q in (0, 5, 50, 95, 100)
                },
            }
            for yaw in YAWS_DEG
        },
        "face_centre_vs_0.25m": _error_summary(centre_err),
        "tile_rounding": {**_error_summary(round_err), "moved_to_unusable_ground": off_invalid},
        "page_data_sha256": _sha(out),
        "seed": SEED,
    }
    args.evidence.mkdir(parents=True, exist_ok=True)
    ev = args.evidence / f"tiles_{region.key}.json"
    ev.write_text(json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: evidence[k] for k in ("yaw", "face_centre_vs_0.25m", "tile_rounding")}, ensure_ascii=False, indent=1))
    print(f"{out} ({out.stat().st_size / 1e6:.1f} MB), {ev} ({time.perf_counter() - t0:.0f} s)")


if __name__ == "__main__":
    main()
