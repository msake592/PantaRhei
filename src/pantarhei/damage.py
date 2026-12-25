"""Kaynaklı hasar modeli: ölçüte (gevrekleşme) ulaşma süresi (M10, K-026..K-028).

Hasar hızı (yüzey elemanı başına, saatlik):

    r(t) = I(t)^p · exp(−Ea/R · (1/T(t) − 1/T_ref))        [(W/m²)^p]

- I: yüzeye düşen UV, kaynağın bandında (295–400 nm; `spectral.py` ile
  315–400 nm'den çevrilir), W/m². T: yüzey sıcaklığı (K).
- Ölçüt etkin dozu Q: laboratuvar noktası i (sabit I_i, T_i, süre t_i) için
  Q_i = I_i^p · t_i · exp(−Ea/R · (1/T_i − 1/T_ref)). Ea'yla üç nokta tam
  Arrhenius olsaydı Q_i eşit olurdu; değiller (Ea = 30,2 makalede tüm eğri
  biçiminden uydurulmuş, üç uç noktadan değil). Ana Q = geometrik ortalama
  (ln Q'da en küçük kareler); bant min–maks.
- Hasar kesri D(t) = Σ r Δt / Q (Δt = 1 h); D = 1'de ölçüte ulaşılır
  (doğrusal birikim: toplanabilirlik ve karşılıklılık varsayımı, Gu ve ark.
  2008 "toplam etkin doz" yaklaşımı). Gece (I = 0) hasar 0: makaledeki
  50 °C karanlık kontrol 5040 h'te kırılmadı.
- Parçalı duyarlılık modeli: sıcaklık çarpanı g(T) üç laboratuvar
  noktasından ln g – 1/T'de parçalı doğrusal (g_i = 1 / (I_i^p · t_i)),
  30 °C altı ve 50 °C üstü uç parçaların eğimiyle dış değerlenir
  (30–40: ~9 kJ/mol, 40–50: ~63 kJ/mol). Q = 1.

Sayısal ve fiziksel notlar:
- p < 1 olduğundan birim önemlidir: I hep W/m², süre hep saat.
- Arrhenius 30–50 °C dışında dış değerlemedir; hasarın bu aralık dışında
  biriken payı raporlanır (`outside_range_share`).
- Fonksiyonlar son eksende saat taşıyan dizilerle çalışır; nokta (yüzey
  elemanı) boyutu öndedir. Yüz ya da kutuya bağlı değildir.
- NaN girdi NaN hasar verir (eksik veri görünür kalır).
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pantarhei.degradation import KELVIN, R_J_MOLK

T_REF_K = 303.15  # 30 °C; Q ile birlikte sadeleşir, yalnız sayıların ölçeği için
DEFAULT_MATERIAL = Path("configs/materials/hdpe_ref_fairbrother2019.toml")


@dataclass(frozen=True)
class LabPoint:
    temp_c: float
    time_to_failure_h: float
    dose_mj_m2: float

    @property
    def irradiance_w_m2(self) -> float:
        return self.dose_mj_m2 * 1e6 / (self.time_to_failure_h * 3600.0)


@dataclass(frozen=True)
class DamageMaterial:
    key: str
    name: str
    label: str
    criterion: str
    source: str
    ea_kj_mol: float
    ea_sd_kj_mol: float
    p: float
    p_sd: float
    band_nm: tuple[float, float]
    lab: tuple[LabPoint, ...]
    outdoor: dict

    @property
    def lab_temp_range_c(self) -> tuple[float, float]:
        t = [pt.temp_c for pt in self.lab]
        return min(t), max(t)


def load_material(path: Path = DEFAULT_MATERIAL) -> DamageMaterial:
    d = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    k, lab = d["kinetics"], d["lab"]
    return DamageMaterial(
        key=d["key"],
        name=d["name"],
        label=d["label"],
        criterion=d["criterion"],
        source=d["source"],
        ea_kj_mol=float(k["ea_kj_mol"]),
        ea_sd_kj_mol=float(k["ea_sd_kj_mol"]),
        p=float(k["p"]),
        p_sd=float(k["p_sd"]),
        band_nm=(float(lab["band_nm"][0]), float(lab["band_nm"][1])),
        lab=tuple(LabPoint(float(pt["temp_c"]), float(pt["time_to_failure_h"]), float(pt["dose_mj_m2"])) for pt in lab["point"]),
        outdoor=dict(d.get("outdoor", {})),
    )


def arrhenius(temp_c, ea_kj_mol: float, t_ref_k: float = T_REF_K) -> np.ndarray:
    t = np.asarray(temp_c, dtype=float) + KELVIN
    return np.exp(-ea_kj_mol * 1e3 / R_J_MOLK * (1.0 / t - 1.0 / t_ref_k))


def criterion_doses(mat: DamageMaterial, ea_kj_mol: float | None = None, p: float | None = None) -> np.ndarray:
    """Laboratuvar noktalarının ölçüt etkin dozu Q_i, (W/m²)^p·h."""
    ea = mat.ea_kj_mol if ea_kj_mol is None else ea_kj_mol
    pp = mat.p if p is None else p
    return np.array([pt.irradiance_w_m2**pp * pt.time_to_failure_h * float(arrhenius(pt.temp_c, ea)) for pt in mat.lab])


def criterion_dose(mat: DamageMaterial, ea_kj_mol: float | None = None, p: float | None = None, which: str = "gmean") -> float:
    q = criterion_doses(mat, ea_kj_mol, p)
    if which == "gmean":
        return float(np.exp(np.mean(np.log(q))))
    if which == "min":
        return float(q.min())
    if which == "max":
        return float(q.max())
    raise ValueError("which: gmean | min | max")


def damage_rate(uv_w_m2, temp_c, ea_kj_mol: float, p: float) -> np.ndarray:
    """Saatlik etkin doz hızı r = I^p · Arrhenius (her eleman/saat). I < 0 → 0."""
    if p <= 0:
        raise ValueError("p pozitif olmalı")
    uv = np.asarray(uv_w_m2, dtype=float)
    uv = np.where(np.isnan(uv), np.nan, np.maximum(uv, 0.0))
    return uv**p * arrhenius(temp_c, ea_kj_mol)


def piecewise_temperature_factor(temp_c, mat: DamageMaterial, p: float | None = None) -> np.ndarray:
    """Parçalı model g(T): ln g, 1/T'de laboratuvar noktalarından parçalı doğrusal, uçlarda dış değerli."""
    pp = mat.p if p is None else p
    pts = sorted(mat.lab, key=lambda q: q.temp_c)
    x = np.array([1.0 / (q.temp_c + KELVIN) for q in pts])[::-1]  # artan 1/T
    y = np.array([-np.log(q.irradiance_w_m2**pp * q.time_to_failure_h) for q in pts])[::-1]
    t = np.asarray(temp_c, dtype=float)
    xi = 1.0 / (t + KELVIN)
    j = np.clip(np.searchsorted(x, xi) - 1, 0, len(x) - 2)
    slope = (y[j + 1] - y[j]) / (x[j + 1] - x[j])
    return np.exp(y[j] + slope * (xi - x[j]))


def piecewise_damage_rate(uv_w_m2, temp_c, mat: DamageMaterial, p: float | None = None) -> np.ndarray:
    """Parçalı modelde hasar kesri hızı (Q = 1), 1/h."""
    pp = mat.p if p is None else p
    uv = np.asarray(uv_w_m2, dtype=float)
    uv = np.where(np.isnan(uv), np.nan, np.maximum(uv, 0.0))
    return uv**pp * piecewise_temperature_factor(temp_c, mat, pp)


def segment_activation_kj_mol(mat: DamageMaterial, p: float | None = None) -> list[float]:
    """Parçalı modelin ardışık laboratuvar noktaları arasındaki görünür Ea'ları (düşükten yükseğe)."""
    pp = mat.p if p is None else p
    pts = sorted(mat.lab, key=lambda q: q.temp_c)
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        ga = 1.0 / (a.irradiance_w_m2**pp * a.time_to_failure_h)
        gb = 1.0 / (b.irradiance_w_m2**pp * b.time_to_failure_h)
        out.append(float(R_J_MOLK * np.log(gb / ga) / (1 / (a.temp_c + KELVIN) - 1 / (b.temp_c + KELVIN)) / 1e3))
    return out


def failure_time_h(rate_per_h, threshold: float) -> float:
    """Saatlik hız dizisinin (1B) birikimli toplamı eşiğe ilk ulaştığı an, saat (saat içinde doğrusal).

    Ulaşmazsa NaN. Saat k'nin hızı [k, k+1) aralığında sabit kabul edilir.
    """
    r = np.asarray(rate_per_h, dtype=float)
    if np.isnan(r).any():
        return float("nan")
    if threshold <= 0:  # eşik baştan aşılmış: süre 0 (0/0 bölmesini önler)
        return 0.0
    cum = np.cumsum(r)
    k = int(np.searchsorted(cum, threshold))
    if k >= len(r):
        return float("nan")
    before = cum[k - 1] if k > 0 else 0.0
    return float(k + (threshold - before) / r[k])


def cyclic_failure_time_h(rate_per_h, threshold: float, start: int) -> float:
    """Yıllık (TMY) döngünün `start` saatinden başlayarak eşiğe ulaşma süresi, saat.

    Yıl tekrarlanır (K-019: uzun dönem = N × TMY). Tam yıllar önce düşülür.
    """
    r = np.asarray(rate_per_h, dtype=float)
    annual = float(np.sum(r))
    if not annual > 0:
        return float("nan")
    n_full = int(np.floor(threshold / annual))
    rest = threshold - n_full * annual
    if rest <= 0:  # tam yıl sınırı
        return float(n_full * len(r))
    rolled = np.roll(r, -start)
    return float(n_full * len(r) + failure_time_h(np.concatenate([rolled, rolled]), rest))


def outside_range_share(rate, temp_c, lo_c: float, hi_c: float) -> dict[str, float]:
    """Hasarın sıcaklığın [lo, hi] altında ve üstünde biriken payı (hız ağırlıklı)."""
    r = np.asarray(rate, dtype=float)
    t = np.broadcast_to(np.asarray(temp_c, dtype=float), r.shape)
    tot = float(np.nansum(r))
    if not tot > 0:
        return {"below": float("nan"), "above": float("nan")}
    return {"below": float(np.nansum(r[t < lo_c]) / tot), "above": float(np.nansum(r[t > hi_c]) / tot)}


def area_quantile_years(years, weights, fraction: float) -> float:
    """Yüzeyin `fraction` kadarının gevrekleştiği süre (K-032 5C).

    Eleman süreleri küçükten büyüğe dizilir; birikimli alan payı ilk kez
    ≥ fraction olduğunda o elemanın süresi döner (adım tanımı, enterpolasyon
    yok; ayrıklaştırma inceldikçe sürekli alan dağılımının niceliğine yakınsar).
    Süreler hız sabit kabulüyle q / yıllık hızdır.
    """
    y = np.asarray(years, dtype=float)
    a = np.asarray(weights, dtype=float)
    if not 0.0 < fraction <= 1.0:
        raise ValueError("fraction (0, 1] aralığında olmalı")
    if y.shape != a.shape or np.any(a < 0) or a.sum() <= 0:
        raise ValueError("Süre ve ağırlık dizileri uyumsuz")
    if np.isnan(y).any():
        return float("nan")
    order = np.argsort(y, kind="stable")
    cum = np.cumsum(a[order]) / a.sum()
    k = int(np.searchsorted(cum, fraction - 1e-12))
    return float(y[order][min(k, y.size - 1)])
