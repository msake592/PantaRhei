"""M9 portfolyo figürleri: kanıt JSON'larından ve harita çıktılarından README görselleri.

İsteğe bağlı modül (`pip install -e ".[viz]"`). Sayı üretmez; yalnızca
`decisions/evidence/*.json` ve `outputs/` altındaki harita dosyalarını
çizer. README'deki figürler `docs/figures/` altında commit'lidir ve şu
komutla yeniden üretilir:

    python -m pantarhei.figures [--evidence decisions/evidence] [--npz-dir outputs]
        [--out docs/figures] [--skip-gif]

Figürler (etiketler İngilizce, README dili):
- `headline.png`: kutu toplamında "kısmen gölgeli, açığa göre % daha az",
  metrik başına (doğrudan, doğrudan + gök difüzü, toplam, UV-A, bozunma indeksi).
- `faces.png`: yüz bazında açık/gölgeli, dört küçük panel (her metrik kendi
  ekseninde; çift eksen yok).
- `sun_path_horizon.png`: güneş yolu + DSM ufuk profili (`viz.polar`).
- `placement_map.png`: M7 doz haritası (`viz.placement`; `m7/placement_map.npz` gerekir).
- `sunshine_map.png`: yıllık olası güneşlenme saati (her gün) + her 7. gün
  örneklemesinin hatası, saat ve DNI ağırlıklı doz için (`m9/sunshine.npz`;
  hata panelleri yalnız tam koşuda, `--quick` çıktısında yalnız harita).
- `two_sites.gif`: iki konum yan yana, 21 Haziran ve 21 Aralık, 15 dk adım.

Renk: konum kimliği iki kategorik renkle (açık = turuncu, gölgeli = mavi;
dataviz referans paleti 1–2. sıralar), büyüklük tek tonlu sıralı skala.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import animation  # noqa: E402

from pantarhei import fetch, viz  # noqa: E402
from pantarhei.config import MAP_WINDOW_KEY, SITES  # noqa: E402
from pantarhei.loaders.ahn import load_raster  # noqa: E402
from pantarhei.paths import ensure_repo_root  # noqa: E402
from pantarhei.shadow import point_sunlit, shadow_map  # noqa: E402
from pantarhei.solar import solar_position  # noqa: E402

OPEN_C, SHADED_C = "#f47230", "#257de0"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
SITE_LABEL = {"acik": "Open site", "golgeli": "Partly shaded site"}
SITE_COLOR = {"acik": OPEN_C, "golgeli": SHADED_C}
FACES = ("ust", "guney", "dogu", "bati", "kuzey")
FACE_LABEL = {"ust": "top", "guney": "south", "dogu": "east", "bati": "west", "kuzey": "north"}
INDEX_KEY = "Ea=55,p=1"  # M8 başlık indeksi (K-024)

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": TEXT, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "text.color": TEXT,
})


def _load(evidence: Path, name: str) -> dict:
    return json.loads((evidence / name).read_text(encoding="utf-8"))


def _signed_pct(value: float, ref: float) -> str:
    """(value − ref) / ref, işaretli tam yüzde; eksi için Unicode eksi."""
    d = round(100.0 * (value - ref) / ref)
    return "0%" if d == 0 else f"{'+' if d > 0 else '−'}{abs(d)}%"


def headline(evidence: Path, out: Path) -> Path:
    """Kutu toplamı: gölgeli konum açığa göre % daha az, metrik başına."""
    rel = _load(evidence, "climate.json")["relative"]["golgeli_vs_acik"]
    rows = [
        ("Direct (beam) irradiance", rel["beam_kwh"]),
        ("Direct + diffuse sky (no ground refl.)", rel["sky_kwh"]),
        ("Total irradiance", rel["total_kwh"]),
        ("UV-A dose", rel["uva_kwh"]),
        ("Relative degradation index*", rel[f"index[{INDEX_KEY}]"]),
    ]
    fig, ax = plt.subplots(figsize=(7, 2.9))
    y = np.arange(len(rows))[::-1]
    ax.barh(y, [v for _, v in rows], height=0.55, color=SHADED_C)
    for yi, (_, v) in zip(y, rows):
        ax.text(v + 0.3, yi, f"{v:.1f}%", va="center", color=TEXT)
    ax.set_yticks(y, [r for r, _ in rows])
    ax.set_xlim(0, max(v for _, v in rows) * 1.18)
    ax.xaxis.grid(True, color=GRID)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("% less at the partly shaded site than at the open site (whole box, per year)")
    ax.set_title("Same plastic box, two spots 85 m apart in a Utrecht park", loc="left", fontsize=10)
    fig.text(0.01, -0.1, "*UV^p × Arrhenius index, Ea = 55 kJ/mol, p = 1; a relative exposure index, "
             "not a lifetime prediction.", color=MUTED, fontsize=7.5)
    return _save(fig, out)


def faces(evidence: Path, out: Path) -> Path:
    """Yüz bazında açık ve gölgeli konum; dört metrik, dört panel."""
    dose = _load(evidence, "annual_dose.json")["sites"]
    res = _load(evidence, "climate.json")["results"]
    top_open_index = res["acik"]["faces"]["ust"]["index"][INDEX_KEY]
    metrics = [
        ("Direct irradiance, kWh/m² (M5)", lambda k, f: dose[k]["faces"][f]["shaded_kwh_m2"]),
        ("Total irradiance, kWh/m² (M8)", lambda k, f: res[k]["faces"][f]["total_kwh_m2"]),
        ("UV-A, kWh/m² (M8)", lambda k, f: res[k]["faces"][f]["uva_kwh_m2"]),
        ("Degradation index, open top = 100", lambda k, f: 100 * res[k]["faces"][f]["index"][INDEX_KEY] / top_open_index),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.4))
    x = np.arange(len(FACES))
    w = 0.38
    for ax, (title, get) in zip(axes, metrics):
        vo = np.array([get("acik", f) for f in FACES])
        vs = np.array([get("golgeli", f) for f in FACES])
        ax.bar(x - w / 2 - 0.01, vo, w, color=OPEN_C, label=SITE_LABEL["acik"])
        ax.bar(x + w / 2 + 0.01, vs, w, color=SHADED_C, label=SITE_LABEL["golgeli"])
        for xi, a, b in zip(x, vo, vs):
            ax.text(xi + w / 2, max(a, b) + vo.max() * 0.02, _signed_pct(b, a), ha="center", fontsize=7.5, color=TEXT)
        ax.set_xticks(x, [FACE_LABEL[f] for f in FACES])
        ax.set_title(title, loc="left", fontsize=9)
        ax.set_ylim(0, vo.max() * 1.15)
        ax.yaxis.grid(True, color=GRID)
        ax.set_axisbelow(True)
    axes[0].legend(frameon=False, loc="upper right", fontsize=8)
    fig.suptitle("Per face: open vs partly shaded site (labels: shaded site relative to open)", x=0.01, ha="left", fontsize=10)
    fig.tight_layout()
    return _save(fig, out)


def sunshine(npz: Path, evidence: Path, out: Path) -> Path:
    """Yıllık olası güneşlenme saati haritası (her gün; yoksa her 7. gün) ve gün örneklemesi hatası."""
    d = np.load(npz)
    ev = _load(evidence, "sunshine.json")
    every = "sunlit_hours" in d.files and "every_day" in ev
    hours = d["sunlit_hours"] if every else d["week_sunlit_hours"]
    block = ev["every_day"] if every else ev["every_7th_day"]
    px = float(d["pixel_m"])
    x0, y0 = float(d["x0_center"]) - px / 2, float(d["y0_center"]) + px / 2
    ext = [x0, x0 + hours.shape[1] * px, y0 - hours.shape[0] * px, y0]
    has_err = every and "day_sampling_error" in ev
    fig = plt.figure(figsize=(12 if has_err else 6, 6.4))
    gs = fig.add_gridspec(2, 2 if has_err else 1, width_ratios=[1.25, 1] if has_err else [1])
    ax = fig.add_subplot(gs[:, 0])
    ax.set_facecolor("#d9d9d9")
    im = ax.imshow(np.ma.masked_invalid(hours), cmap="YlOrBr_r", extent=ext, interpolation="nearest")
    fig.colorbar(im, ax=ax, shrink=0.75, label="sunlit hours per year (sun above horizon, not shaded)")
    for key, s in SITES.items():
        x, y = s.rd()
        v = block["sites_box_centre_pixel"][key]["sunlit_hours"]
        ax.plot(x, y, "o", mfc="none", mec=SITE_COLOR[key], ms=12, mew=2.5)
        ax.annotate(f"{SITE_LABEL[key]}\n{v:.0f} h", (x, y), xytext=(10, -4), textcoords="offset points",
                    fontsize=8, color=TEXT, bbox=dict(fc="white", ec="none", alpha=0.8, pad=1.5))
    days = "every day" if every else f"every {block['day_stride']}th day"
    ax.set_title(f"Annual potential sunshine on the ground (grey: trees, buildings)\n"
                 f"Ratti–Richens shadows, {days}, hourly; sun up {block['sun_up_hours']:.0f} h/yr",
                 loc="left", fontsize=9)
    ax.set_xlabel("RD x (m)")
    ax.set_ylabel("RD y (m)")
    ax.ticklabel_format(useOffset=False, style="plain")
    if has_err:
        e = ev["day_sampling_error"]
        g = np.isfinite(hours)
        err_h = (d["week_sunlit_hours"] - hours)[g]
        with np.errstate(invalid="ignore", divide="ignore"):
            err_b = 100 * (d["week_beam_kwh_m2"] - d["beam_kwh_m2"]) / d["beam_kwh_m2"]
        err_b = err_b[g & np.isfinite(err_b)]
        q, qb = e["offset0_minus_every_day_hours"], e["offset0_beam_rel_error_pct"]
        panels = [
            (err_h, "sunlit hours: every 7th day − every day (h/yr)",
             f"Geometric hours: |error| p50 {q['abs_p50']:.0f} h, p95 {q['abs_p95']:.0f} h "
             f"(mean sunshine {block['sunlit_hours']['mean']:.0f} h)"),
            (np.clip(err_b, -40, 40), "beam dose: every 7th day vs every day (%, clipped ±40)",
             f"Weather-weighted dose: |error| p50 {qb['abs_p50']:.0f}%, p95 {qb['abs_p95']:.0f}%; "
             f"map mean over the 7 offsets {min(e['offsets_map_mean_beam_kwh_m2']):.0f}–"
             f"{max(e['offsets_map_mean_beam_kwh_m2']):.0f} kWh/m²"),
        ]
        for row, (vals, xlabel, title) in enumerate(panels):
            a2 = fig.add_subplot(gs[row, 1])
            a2.hist(vals, bins=80, color=MUTED)
            a2.axvline(0, color=TEXT, lw=1)
            a2.set_title(title, loc="left", fontsize=8.5)
            a2.set_xlabel(xlabel)
            a2.set_ylabel("ground pixels")
            a2.yaxis.grid(True, color=GRID)
            a2.set_axisbelow(True)
        fig.text(0.56, 0.005, "Sparse day sampling is fine for geometry, not for weather: it samples "
                 "cloudy vs clear days.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    return _save(fig, out)


def two_sites_gif(out: Path, raw: Path = Path("data/raw"), dates=("2025-06-21", "2025-12-21"),
                  minutes: int = 15, view_half_m: float = 35.0, fps: int = 6) -> Path:
    """İki konum yan yana (sütunlar), iki gün (satırlar); aynı yerel saat her karede.

    Gölge: M7 harita penceresi (iki konumu da kapsar, 360 m), Ratti–Richens,
    yalnız görünen bölge (`region`). Nokta: kutu üst yüzü merkezi, DDA ışını
    (K-022); sarı = güneşte. h < 2° ise panel "sun down" gösterir.
    """
    dsm = load_raster(fetch.ahn_path(raw, MAP_WINDOW_KEY, "dsm_05m", 360.0))
    dtm = load_raster(fetch.ahn_path(raw, MAP_WINDOW_KEY, "dtm_05m", 360.0))
    keys = ("acik", "golgeli")
    crops = {k: viz._crop(dsm, *SITES[k].rd(), view_half_m) for k in keys}
    shade = {k: viz._hillshade(dsm.values, min(dsm.pixel_size_m))[r, c] for k, (r, c, _) in crops.items()}
    lat = sum(s.lat for s in SITES.values()) / len(SITES)
    lon = sum(s.lon for s in SITES.values()) / len(SITES)
    local = pd.date_range("04:00", "22:00", freq=f"{minutes}min")
    suns = {}
    for d in dates:
        t = pd.DatetimeIndex([pd.Timestamp(f"{d} {x:%H:%M}", tz="Europe/Amsterdam") for x in local]).tz_convert("UTC")
        suns[d] = solar_position(t, lat, lon)
    tops = {}
    for k in keys:
        x, y = SITES[k].rd()
        tops[k] = (x, y, float(dtm.values[dtm.rowcol(x, y)]) + 1.5)

    # Üst yüz güneşte mi (her kare) ve günün başından beri güneşli süre, önceden hesaplanır
    # (FuncAnimation bir kareyi birden çok kez çizebilir; sayaç çizimde artmaz).
    lit, lit_h = {}, {}
    for d in dates:
        h_all = suns[d].apparent_elevation_deg
        up = h_all >= 2.0
        for k in keys:
            a = np.zeros(len(local), dtype=bool)
            a[up] = point_sunlit(dsm, *tops[k], h_all[up], suns[d].azimuth_deg[up]).sunlit
            lit[(d, k)] = a
            lit_h[(d, k)] = np.cumsum(a) * minutes / 60

    fig, axes = plt.subplots(len(dates), 2, figsize=(8, 8.4))

    def draw(i):
        for row, d in enumerate(dates):
            h = float(suns[d].apparent_elevation_deg[i])
            az = float(suns[d].azimuth_deg[i])
            for col, k in enumerate(keys):
                ax = axes[row, col]
                ax.clear()
                rows, cols, ext = crops[k]
                ax.imshow(shade[k], cmap="Greys_r", extent=ext, vmin=-0.2, vmax=1.0)
                if h >= 2.0:
                    m = shadow_map(dsm, h, az, region=(rows, cols))
                    ax.imshow(m.shadow, cmap=viz.SHADOW_CMAP, extent=ext, interpolation="nearest")
                else:
                    ax.imshow(np.ones_like(shade[k]), cmap=viz.SHADOW_CMAP, extent=ext, vmin=0, vmax=1)
                x, y, _ = tops[k]
                viz._box_outline(ax, x, y, 0.0, 2.0, 1.0, color="white", lw=1)
                ax.plot(x, y, "o", ms=10, mfc="gold" if lit[(d, k)][i] else "navy", mec=SITE_COLOR[k], mew=2.5)
                ax.set_xticks([])
                ax.set_yticks([])
                ax.set_title(f"{SITE_LABEL[k]}, {pd.Timestamp(d):%d %b}\n"
                             + (f"sun {h:.0f}° high, az {az:.0f}°" if h >= 2.0 else "sun down")
                             + f"  |  top face sunlit so far: {lit_h[(d, k)][i]:.1f} h", fontsize=8)
                if h >= 2.0:
                    _sun_arrow(ax, az)
        fig.suptitle(f"{local[i]:%H:%M} local time — blue: shadow (AHN DSM), dot: box top face "
                     "(gold = in sun)", fontsize=9)
        fig.tight_layout(rect=(0, 0, 1, 0.97))

    anim = animation.FuncAnimation(fig, draw, frames=len(local))
    out.parent.mkdir(parents=True, exist_ok=True)
    anim.save(out, writer=animation.PillowWriter(fps=fps), dpi=70)
    plt.close(fig)
    return out


def _sun_arrow(ax, az_deg: float) -> None:
    """Sağ üst köşede Güneş'e doğru ok (kuzey yukarı)."""
    a = np.radians(az_deg)
    ax.annotate("", xy=(0.88 + 0.08 * np.sin(a), 0.88 + 0.08 * np.cos(a)), xytext=(0.88, 0.88),
                xycoords="axes fraction", arrowprops=dict(arrowstyle="->", color="orange", lw=2))
    ax.text(0.88, 0.74, "to sun", color="orange", ha="center", transform=ax.transAxes, fontsize=7)


def _save(fig, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> None:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--evidence", type=Path, default=Path("decisions/evidence"))
    parser.add_argument("--npz-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--out", type=Path, default=Path("docs/figures"))
    parser.add_argument("--skip-gif", action="store_true")
    args = parser.parse_args(argv)
    made = [headline(args.evidence, args.out / "headline.png"), faces(args.evidence, args.out / "faces.png")]
    viz.RAW = Path("data/raw")
    made.append(viz.polar(args.out / "sun_path_horizon.png"))
    m7 = args.npz_dir / "m7" / "placement_map.npz"
    if m7.exists() and (args.evidence / "placement.json").exists():
        made.append(viz.placement(args.out / "placement_map.png", m7, args.evidence / "placement.json"))
    elif m7.exists():
        made.append(viz.placement(args.out / "placement_map.png", m7))
    else:
        print(f"  M7 haritası yok ({m7}); placement_map atlandı (python -m pantarhei.reproduce_placement)")
    sun = args.npz_dir / "m9" / "sunshine.npz"
    if sun.exists():
        made.append(sunshine(sun, args.evidence, args.out / "sunshine_map.png"))
    else:
        print(f"  {sun} yok; sunshine_map atlandı")
    if not args.skip_gif:
        made.append(two_sites_gif(args.out / "two_sites.gif"))
    for p in made:
        print(f"-> {p} ({p.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
