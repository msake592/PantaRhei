"""M9 demo: veriyi indir, sonuçları yeniden hesapla, commit'li kanıtla karşılaştır.

Kullanım:
    python -m pantarhei.demo [--full] [--refetch] [--out outputs/demo] [--no-figures]

Adımlar:
1. Ham veri yoksa (ya da `--refetch`) `pantarhei.fetch` ile indirilir
   (PVGIS TMY + AHN; ağ gerekir).
2. Yeniden hesap (varsayılan, ~8–10 dk, tek çekirdek):
   - M5 yüz dozları (`reproduce_annual_dose`),
   - M8 iklim ve bozunma, SOLWEIG'siz (`reproduce_climate --no-solweig`),
   - M9 güneşlenme haritası, yalnız başlık ofseti (`reproduce_sunshine --quick`),
   - M10 hasar modeli ve Florida doğrulaması (`reproduce_damage`, ~1 dk).
   `--full` ayrıca M7 yerleştirme haritasını hesaplar (~11 dk, 4 çekirdek).
3. Her yeni kanıt dosyası `decisions/evidence/` içindeki commit'li sürümle
   yaprak yaprak karşılaştırılır. Sayılar için tolerans
   max(%0,1 · |ref|, ref'in son basamağının 1 birimi): kanıt yuvarlanmış
   yazıldığından farklı numpy/BLAS sürümleri son basamağı oynatabilir.
   Metinler (veri SHA-256 özetleri dahil) birebir eşleşmelidir. Yeni koşuda
   bulunmayan dallar (SOLWEIG SVF, gün örneklemesi hatası) "atlandı" sayılır.
4. Figürler `<out>/figures/` altına üretilir (isteğe bağlı [viz]).

Çıkış kodu: hepsi PASS ise 0, değilse 1. Yeni kanıtlar `<out>/evidence/`
altına yazılır; commit'li kanıt dosyalarına dokunulmaz.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from pantarhei import fetch
from pantarhei.config import MAP_WINDOW_KEY, SITES
from pantarhei.paths import ensure_repo_root

EVIDENCE = Path("decisions/evidence")
RAW = Path("data/raw")


@dataclass
class Comparison:
    name: str
    checked: int = 0
    skipped: list[str] = field(default_factory=list)
    mismatches: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.checked > 0 and not self.mismatches


def _decimals(x: float) -> int:
    s = repr(float(x))
    if "e" in s or "E" in s:
        return 6
    return len(s.split(".")[1].rstrip("0")) if "." in s else 0


def number_tolerance(ref: float) -> float:
    """max(%0,1 · |ref|, son basamağın 1 birimi); bkz. modül docstring'i.

    Tam değerli bir float (ör. 2.0) en az 1 ondalığa yuvarlanmış sayılır
    (son basamak 0,1); tam sayı (int) için son basamak 1'dir.
    """
    d = _decimals(ref)
    if d == 0 and isinstance(ref, float):
        d = 1
    return max(1e-3 * abs(ref), 10.0 ** -d) + 1e-12


def compare(new, ref, path: str = "", out: Comparison | None = None) -> Comparison:
    """`ref`'teki her yaprağı `new` ile karşılaştırır."""
    out = out if out is not None else Comparison(path or "root")
    if isinstance(ref, dict):
        if not isinstance(new, dict):
            out.mismatches.append(f"{path}: tür farklı")
            return out
        for k, v in ref.items():
            if k not in new or (new[k] is None and isinstance(v, dict)):
                # Yeni koşuda hesaplanmayan dal (ör. --no-solweig -> None).
                out.skipped.append(f"{path}/{k}")
                continue
            compare(new[k], v, f"{path}/{k}", out)
    elif isinstance(ref, list):
        if not isinstance(new, list) or len(new) != len(ref):
            out.mismatches.append(f"{path}: liste uzunluğu farklı")
            return out
        for i, (a, b) in enumerate(zip(new, ref)):
            compare(a, b, f"{path}[{i}]", out)
    elif isinstance(ref, bool) or ref is None or isinstance(ref, str):
        out.checked += 1
        if new != ref:
            out.mismatches.append(f"{path}: {new!r} != {ref!r}")
    elif isinstance(ref, (int, float)):
        out.checked += 1
        if not isinstance(new, (int, float)) or isinstance(new, bool):
            out.mismatches.append(f"{path}: {new!r} sayı değil")
        elif math.isnan(ref) or math.isnan(new):
            if not (math.isnan(ref) and math.isnan(new)):
                out.mismatches.append(f"{path}: {new!r} != {ref!r}")
        elif abs(new - ref) > number_tolerance(ref):
            out.mismatches.append(f"{path}: {new!r} != {ref!r} (tol {number_tolerance(ref):.3g})")
    else:
        raise TypeError(f"{path}: beklenmeyen tür {type(ref)}")
    return out


def compare_files(new_path: Path, ref_path: Path) -> Comparison:
    new = json.loads(new_path.read_text(encoding="utf-8"))
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    c = Comparison(ref_path.name)
    return compare(new, ref, "", c)


def _needed_raw(full: bool) -> list[Path]:
    paths = [fetch.tmy_path(RAW, False), fetch.tmy_path(RAW, True)]
    for key in SITES:
        paths += [fetch.ahn_path(RAW, key, k, 300.0) for k in ("dsm_05m", "dtm_05m")]
    paths += [fetch.ahn_path(RAW, MAP_WINDOW_KEY, k, 360.0) for k in ("dsm_05m", "dtm_05m")]
    paths += [fetch.florida_tmy_path(RAW)] + [fetch.florida_series_path(RAW, m) for m in ("horizontal", "two_axis")]
    return paths


def headline(ev: Path) -> list[str]:
    """Kısa özet satırları (yeni kanıttan)."""
    lines = []
    dose = json.loads((ev / "annual_dose.json").read_text(encoding="utf-8"))
    clim = json.loads((ev / "climate.json").read_text(encoding="utf-8"))
    rel = clim["relative"]["golgeli_vs_acik"]
    box = dose["comparison"]["box"]
    lines.append("Kısmen gölgeli konum, açık konuma göre yüzde kaç daha az alıyor (kutu toplamı):")
    lines.append(f"  yıllık doğrudan ışınım      %{box['golgeli_less_than_acik_pct']:.1f}  (M5)")
    lo, _, hi = box["golgeli_less_than_acik_pct_neighbourhood_min_median_max"]
    lines.append(f"    bitişik cisim silinirse   %{box['golgeli_less_than_acik_pct_without_adjacent_object']:.1f};"
                 f" kutu 2 m içinde kaydırılırsa %{lo:.1f}–{hi:.1f}  (K-033)")
    lines.append(f"  toplam (doğrudan+difüz+yer) %{rel['total_kwh']:.1f}  (M8)")
    lines.append(f"  UV-A                        %{rel['uva_kwh']:.1f}  (M8)")
    lines.append(f"  göreceli bozunma indeksi    %{rel['index[Ea=55,p=1]']:.1f}  (M8, Ea=55 kJ/mol, p=1)")
    lines.append("Yüz bazında yıllık doğrudan ışınım, kWh/m² (açık → gölgeli, % daha az):")
    for f, c in dose["comparison"].items():
        if f == "box":
            continue
        a = dose["sites"]["acik"]["faces"][f]["shaded_kwh_m2"]
        g = dose["sites"]["golgeli"]["faces"][f]["shaded_kwh_m2"]
        lines.append(f"  {f:6s} {a:6.1f} → {g:6.1f}   %{c['golgeli_less_than_acik_pct']:.1f}")
    sun = ev / "sunshine.json"
    if sun.exists():
        s = json.loads(sun.read_text(encoding="utf-8"))["every_7th_day"]["sites_box_centre_pixel"]
        lines.append("Yıllık olası güneşlenme saati (zemin pikseli, her 7. gün):")
        for k, v in s.items():
            lines.append(f"  {SITES[k].name:15s} {v['sunlit_hours']:.0f} sa")
    dmg = ev / "damage.json"
    if dmg.exists():
        d = json.loads(dmg.read_text(encoding="utf-8"))
        lines.append(f"M10, {d['material']['label']} (gevrekleşme; ürün ömrü değil):")
        for k in ("acik", "golgeli"):
            b = d["results"][k]["box"]
            lo, hi = b["first_face_years_band"]
            lines.append(f"  {SITES[k].name:15s} ilk yüz ({b['first_face']}) {365 * b['first_face_years']:.0f} gün"
                         f"  (bant {365 * lo:.0f}–{365 * hi:.0f})")
        m = d["florida"]["main"]
        lines.append(f"  Florida 2016 tahmin/gözlem {m['ratio']:.2f}  (kabul 0,67–1,5: {'GEÇTİ' if m['pass'] else 'KALDI'})")
    return lines


def versions() -> str:
    """Sonucu etkileyebilecek paket sürümleri (tekrarlanabilirlik notu için)."""
    import platform
    from importlib.metadata import PackageNotFoundError, version

    parts = [f"python {platform.python_version()}"]
    for pkg in ("numpy", "pandas", "pyproj", "rasterio"):
        try:
            parts.append(f"{pkg} {version(pkg)}")
        except PackageNotFoundError:
            parts.append(f"{pkg} ?")
    return ", ".join(parts)


def main(argv: list[str] | None = None) -> int:
    ensure_repo_root()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--full", action="store_true", help="M7 yerleştirme haritasını da hesapla (~11 dk)")
    parser.add_argument("--refetch", action="store_true", help="ham veriyi yeniden indir")
    parser.add_argument("--out", type=Path, default=Path("outputs/demo"))
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)

    t_start = time.perf_counter()
    if args.refetch or any(not p.exists() for p in _needed_raw(args.full)):
        print("== Veri indiriliyor (PVGIS + AHN)")
        fetch.main([])

    ev = args.out / "evidence"
    ev.mkdir(parents=True, exist_ok=True)
    from pantarhei import reproduce_annual_dose, reproduce_climate, reproduce_damage, reproduce_sunshine

    steps = [
        ("annual_dose.json", lambda: reproduce_annual_dose.main(["--out", str(ev / "annual_dose.json")])),
        ("climate.json", lambda: reproduce_climate.main(["--no-solweig", "--out", str(ev / "climate.json")])),
        ("sunshine.json", lambda: reproduce_sunshine.main(
            ["--quick", "--out", str(ev / "sunshine.json"), "--map-out", str(args.out / "m9")])),
        ("damage.json", lambda: reproduce_damage.main(["--out", str(ev / "damage.json")])),
    ]
    if args.full:
        from pantarhei import reproduce_placement

        steps.insert(0, ("placement.json", lambda: reproduce_placement.main(
            ["--out", str(ev / "placement.json"), "--map-out", str(args.out / "m7")])))
    results = []
    for name, run in steps:
        print(f"\n== {name}")
        t0 = time.perf_counter()
        run()
        print(f"   ({time.perf_counter() - t0:.0f} s)")
        results.append(compare_files(ev / name, EVIDENCE / name))

    if not args.no_figures:
        try:
            from pantarhei import figures
        except ImportError as e:  # matplotlib yok
            print(f"\nFigürler atlandı ({e}); pip install -e '.[viz]'")
        else:
            print("\n== Figürler")
            figures.main(["--evidence", str(ev), "--npz-dir", str(args.out), "--out", str(args.out / "figures"),
                          "--skip-gif"])

    print("\n== Sonuç\n" + "\n".join(headline(ev)))
    print("\n== Commit'li kanıtla karşılaştırma")
    for c in results:
        status = "PASS" if c.ok else "FAIL"
        print(f"  {status}  {c.name}: {c.checked} değer, {len(c.mismatches)} fark, {len(c.skipped)} dal atlandı")
        for m in c.mismatches[:10]:
            print(f"        {m}")
    print(f"\nSürümler: {versions()}")
    print(f"Toplam süre {time.perf_counter() - t_start:.0f} s; yeni kanıt: {ev}")
    return 0 if all(c.ok for c in results) else 1


if __name__ == "__main__":
    sys.exit(main())
