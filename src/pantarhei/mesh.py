"""Nesne şekli: kapalı üçgen ağ (mesh), parametrik üreteçler, yüzey bölme ve
ışın–üçgen kesişimi (K-032).

Temsil:
- `Mesh`: köşeler (V, 3) ve üçgenler (T, 3). Yerel çerçeve ENU, metre:
  x = doğu, y = kuzey, z = yukarı; orijin taban merkezi, z = 0 zemin.
  Üçgenler dışarıdan bakınca saat yönünün tersine (CCW) dizilir, böylece
  (b − a) × (c − a) dış normaldir. Her üçgen bir "yüz" (facet) adı taşır;
  bir yüz düz bir çokgendir (aynı normal), sonuçlar yüz adıyla raporlanır.
- Yalnızca kapalı katı nesneler (K-032 6A): her kenar tam iki üçgende,
  zıt yönde geçer (yönlendirilmiş, sızdırmaz manifold) ve hacim > 0
  (normaller dışa). `Mesh.validate` bunu denetler. Sıfır kalınlıklı plaka
  yok; böylece iki yüzlü ısı sorunu doğmaz.

Üreteçler (`box_mesh`, `step_mesh`, `sloped_top_mesh`, `prism_mesh`):
düz çokgen yüzlerden kurulur, çokgenler kulak kırpma (ear clipping) ile
üçgenlenir. Köşeler 1e-9 m'ye yuvarlanarak birleştirilir.

Bölme (K-032 2B, `subdivide_facets`): her üçgen, en uzun kenarı
`spacing_m`'yi geçmeyecek şekilde k² eş alt üçgene bölünür
(k = ⌈en uzun kenar / spacing⌉). Örnek noktası alt üçgenin ağırlık
merkezi, ağırlığı alanıdır (A/k²). Nokta yüzey üzerindedir; kenarlara
uzaklığı > 0 olduğundan komşu yüzlerin düzleminde değildir.

Işın–üçgen (`occluded`): Möller–Trumbore. Nesnenin kendine çarpmaması
için ışın başlangıcı yüz normali boyunca `SELF_OFFSET_M` dışarı kaydırılır
ve yalnız t > `T_MIN_M` kesişimleri sayılır. Kenar/köşe tam isabetleri
barisentrik eşitsizliklerde küçük bir pay (`BARY_TOL`) ile "çarptı"
sayılır: iki üçgenin ortak kenarından ışın sızmaz (tutucu taraf).
Sayısal notlar: ofset çok küçükse (≲ 1e-12 m) nokta kendi düzlemine
yuvarlama hatasıyla çarpar ("shadow acne"); çok büyükse (≳ 1 cm) iç
köşe gölgesinin ince şeridi kaçar. 1e-6 m, nesne ölçeği (~1 m) için iki
uçtan da uzaktır; testlerde 1e-9..1e-3 m aralığında sonuç değişmez.

Birimler: metre; açılar derece.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SELF_OFFSET_M = 1e-6  # ışın başlangıcının dışa ofseti
T_MIN_M = 1e-9  # bundan yakın kesişim sayılmaz
BARY_TOL = 1e-12  # kenar isabetinde tutucu pay
GROUND_FACET_TOL_M = 1e-9


@dataclass(frozen=True)
class Mesh:
    vertices: np.ndarray  # (V, 3) metre, yerel ENU
    triangles: np.ndarray  # (T, 3) int, CCW dışarıdan
    facet: np.ndarray  # (T,) int, facet_names indisi
    facet_names: tuple[str, ...]

    @property
    def corners(self) -> np.ndarray:
        """(T, 3, 3) üçgen köşeleri."""
        return self.vertices[self.triangles]

    @property
    def triangle_normals(self) -> np.ndarray:
        """(T, 3) birim dış normal."""
        c = self.corners
        n = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    @property
    def triangle_areas(self) -> np.ndarray:
        c = self.corners
        return 0.5 * np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1)

    @property
    def volume_m3(self) -> float:
        """İşaretli hacim (ıraksama teoremi); dış normallerde > 0."""
        c = self.corners
        return float(np.sum(np.einsum("ij,ij->i", c[:, 0], np.cross(c[:, 1], c[:, 2]))) / 6.0)

    def facet_area_m2(self, name: str) -> float:
        return float(self.triangle_areas[self.facet == self.facet_names.index(name)].sum())

    def facet_normal(self, name: str) -> np.ndarray:
        n = self.triangle_normals[self.facet == self.facet_names.index(name)]
        return n[0]

    def is_ground_facet(self, name: str) -> bool:
        """Zemine oturan alt yüz: normal aşağı ve bütün köşeler z = 0."""
        idx = self.facet == self.facet_names.index(name)
        z = self.corners[idx][..., 2]
        return bool(self.facet_normal(name)[2] < -1 + 1e-9 and np.all(np.abs(z) < GROUND_FACET_TOL_M))

    def validate(self) -> None:
        """Kapalı, yönlendirilmiş manifold; yüzler düz; hacim > 0. Değilse ValueError."""
        tri = self.triangles
        if np.any(self.triangle_areas <= 1e-12):
            raise ValueError("Dejenere (sıfır alanlı) üçgen")
        edges = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        directed = {tuple(e) for e in edges.tolist()}
        if len(directed) != len(edges):
            raise ValueError("Aynı yönlendirilmiş kenar iki kez: yönlendirme tutarsız")
        for a, b in directed:
            if (b, a) not in directed:
                raise ValueError(f"Açık kenar ({a}, {b}): ağ kapalı değil")
        if self.volume_m3 <= 0:
            raise ValueError("Hacim ≤ 0: normaller içe bakıyor")
        normals = self.triangle_normals
        for i, name in enumerate(self.facet_names):
            n = normals[self.facet == i]
            if n.size == 0:
                raise ValueError(f"Boş yüz: {name}")
            if np.max(np.abs(n - n[0])) > 1e-9:
                raise ValueError(f"Yüz düz değil: {name}")

    def placed(self, x: float, y: float, z: float, yaw_deg: float = 0.0) -> Mesh:
        """Dünya koordinatına taşınmış kopya (RD New / NAP metre); yaw pusula yönünde (M7)."""
        from pantarhei.placement import rotate_enu

        v = rotate_enu(self.vertices, yaw_deg)
        v = v + np.array([x, y, z])
        return Mesh(v, self.triangles, self.facet, self.facet_names)


# --- Kurulum -------------------------------------------------------------------

def _polygon_normal(poly: np.ndarray) -> np.ndarray:
    """Newell normali (CCW dışarıdan → dış normal)."""
    n = np.zeros(3)
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    return n / np.linalg.norm(n)


def _ear_clip(poly: np.ndarray) -> list[tuple[int, int, int]]:
    """Basit (kendini kesmeyen) düz çokgeni üçgenler; CCW yönü korunur."""
    n = _polygon_normal(poly)
    drop = int(np.argmax(np.abs(n)))
    keep = [i for i in range(3) if i != drop]
    p2 = poly[:, keep]
    sign = 1.0 if n[drop] > 0 else -1.0
    if drop == 1:  # (x, z) izdüşümünde el kuralı tersine döner
        sign = -sign

    def cross(o, a, b) -> float:
        return sign * ((a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]))

    idx = list(range(len(poly)))
    out = []
    guard = 0
    while len(idx) > 3:
        guard += 1
        if guard > 10 * len(poly) ** 2:
            raise ValueError("Çokgen üçgenlenemedi (kendini kesiyor olabilir)")
        for j in range(len(idx)):
            i0, i1, i2 = idx[j - 1], idx[j], idx[(j + 1) % len(idx)]
            if cross(p2[i0], p2[i1], p2[i2]) <= 1e-15:
                continue  # içbükey köşe
            ear = True
            for k in idx:
                if k in (i0, i1, i2):
                    continue
                q = p2[k]
                if cross(p2[i0], p2[i1], q) >= 0 and cross(p2[i1], p2[i2], q) >= 0 and cross(p2[i2], p2[i0], q) >= 0:
                    ear = False
                    break
            if ear:
                out.append((i0, i1, i2))
                idx.pop(j)
                break
    out.append((idx[0], idx[1], idx[2]))
    return out


def mesh_from_polygons(polygons: list[tuple[str, list]]) -> Mesh:
    """(ad, CCW köşe listesi) düz çokgenlerinden kapalı ağ; aynı ad tek yüz olur."""
    names: list[str] = []
    verts: dict[tuple, int] = {}
    tris, fac = [], []
    for name, pts in polygons:
        poly = np.asarray(pts, dtype=float)
        if name not in names:
            names.append(name)
        ids = []
        for p in poly:
            key = tuple(np.round(p, 9) + 0.0)
            ids.append(verts.setdefault(key, len(verts)))
        for a, b, c in _ear_clip(poly):
            tris.append((ids[a], ids[b], ids[c]))
            fac.append(names.index(name))
    v = np.array(list(verts.keys()), dtype=float)
    m = Mesh(v, np.array(tris, dtype=int), np.array(fac, dtype=int), tuple(names))
    m.validate()
    return m


def prism_mesh(section_yz: list[tuple[float, float]], length_x_m: float, side_names: list[str]) -> Mesh:
    """Doğu-batı (x) ekseni boyunca uzatılmış prizma.

    `section_yz`: kesit çokgeni (y = kuzey, z = yukarı), x = +L/2 (doğu)
    tarafından bakınca CCW. `side_names[i]`: i. kenardan (i → i+1) doğan
    dikdörtgen yüzün adı. Uç yüzler "dogu" ve "bati".
    """
    sec = [tuple(map(float, p)) for p in section_yz]
    if len(side_names) != len(sec):
        raise ValueError("Her kesit kenarı için bir ad gerekir")
    h = length_x_m / 2
    polys: list[tuple[str, list]] = [
        ("dogu", [(h, y, z) for y, z in sec]),
        ("bati", [(-h, y, z) for y, z in reversed(sec)]),
    ]
    for i, name in enumerate(side_names):
        (y0, z0), (y1, z1) = sec[i], sec[(i + 1) % len(sec)]
        polys.append((name, [(h, y1, z1), (h, y0, z0), (-h, y0, z0), (-h, y1, z1)]))
    return mesh_from_polygons(polys)


def box_mesh(length_ew_m: float = 2.0, width_ns_m: float = 1.0, height_m: float = 1.5) -> Mesh:
    """K-010 kutusu; yüz adları `irradiance.BOX_FACES` ile aynı."""
    w = width_ns_m / 2
    sec = [(-w, 0.0), (w, 0.0), (w, height_m), (-w, height_m)]
    return prism_mesh(sec, length_ew_m, ["alt", "kuzey", "ust", "guney"])


def step_mesh(
    length_ew_m: float = 2.0, width_ns_m: float = 1.0, height_m: float = 1.5, low_height_m: float = 0.75, split_ns_m: float = 0.0
) -> Mesh:
    """Basamak (L kesit, girintili): güney yarısı `height_m`, kuzey yarısı `low_height_m`.

    Kuzeydeki alçak üst yüz ("ust_alcak") güneyden gelen Güneş'te yüksek
    kısmın gölgesinde kalır; basamak alnı ("basamak") kuzeye bakar.
    `split_ns_m`: iki kısmın sınırının kuzey-güney konumu (merkezden).
    """
    w = width_ns_m / 2
    s = split_ns_m
    if not (-w < s < w and 0 < low_height_m < height_m):
        raise ValueError("Basamak boyutları geçersiz")
    sec = [(-w, 0.0), (w, 0.0), (w, low_height_m), (s, low_height_m), (s, height_m), (-w, height_m)]
    return prism_mesh(sec, length_ew_m, ["alt", "kuzey", "ust_alcak", "basamak", "ust", "guney"])


def sloped_top_mesh(
    length_ew_m: float = 2.0, width_ns_m: float = 1.0, north_height_m: float = 1.5, south_height_m: float = 1.0
) -> Mesh:
    """Eğik kapaklı kutu: üst yüz güneye eğik ("egik_ust"); dışbükey, kendini gölgelemez."""
    w = width_ns_m / 2
    sec = [(-w, 0.0), (w, 0.0), (w, north_height_m), (-w, south_height_m)]
    return prism_mesh(sec, length_ew_m, ["alt", "kuzey", "egik_ust", "guney"])


SHAPES = {
    "kutu": box_mesh,
    "basamak": step_mesh,
    "egik_kapak": sloped_top_mesh,
}


# --- Bölme ---------------------------------------------------------------------

@dataclass(frozen=True)
class FacetSamples:
    name: str
    normal_enu: tuple[float, float, float]
    area_m2: float
    points: np.ndarray  # (n, 3)
    weights_m2: np.ndarray  # (n,) alt üçgen alanları; toplamı = area_m2


def subdivide_triangle(a: np.ndarray, b: np.ndarray, c: np.ndarray, spacing_m: float | None) -> tuple[np.ndarray, np.ndarray]:
    """k² eş alt üçgenin ağırlık merkezleri ve alanları; spacing None → tek merkez."""
    area = 0.5 * float(np.linalg.norm(np.cross(b - a, c - a)))
    if spacing_m is None:
        return ((a + b + c) / 3.0)[None, :], np.array([area])
    longest = max(np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
    k = max(1, int(np.ceil(longest / spacing_m - 1e-9)))
    i, j = np.meshgrid(np.arange(k), np.arange(k), indexing="ij")
    up = (i + j) <= k - 1
    down = (i + j) <= k - 2
    u = b - a
    v = c - a
    # Yukarı alt üçgen: (i, j), (i+1, j), (i, j+1) → merkez (i + 1/3, j + 1/3)
    cu = a + ((i[up] + 1 / 3)[:, None] * u + (j[up] + 1 / 3)[:, None] * v) / k
    # Aşağı alt üçgen: (i+1, j), (i+1, j+1), (i, j+1) → merkez (i + 2/3, j + 2/3)
    cd = a + ((i[down] + 2 / 3)[:, None] * u + (j[down] + 2 / 3)[:, None] * v) / k
    pts = np.concatenate([cu, cd])
    return pts, np.full(len(pts), area / k**2)


def subdivide_facets(mesh: Mesh, spacing_m: float | None, include_ground: bool = False) -> dict[str, FacetSamples]:
    """Yüz başına örnek noktaları ve alan ağırlıkları (zemine oturan alt yüz hariç)."""
    out = {}
    c = mesh.corners
    for fi, name in enumerate(mesh.facet_names):
        if not include_ground and mesh.is_ground_facet(name):
            continue
        pts, wts = [], []
        for t in np.flatnonzero(mesh.facet == fi):
            p, w = subdivide_triangle(c[t, 0], c[t, 1], c[t, 2], spacing_m)
            pts.append(p)
            wts.append(w)
        n = mesh.facet_normal(name)
        out[name] = FacetSamples(name, (float(n[0]), float(n[1]), float(n[2])), mesh.facet_area_m2(name), np.concatenate(pts), np.concatenate(wts))
    return out


# --- Işın–üçgen -------------------------------------------------------------------

def front_triangles(mesh: Mesh, plane_point: np.ndarray, normal: np.ndarray, tol_m: float = 1e-9) -> np.ndarray:
    """Düzlemin önünde (en az bir köşesi n yönünde > tol) kalan üçgen indisleri.

    Düzlemin arkasındaki ya da üstündeki üçgenlere, düzlemden n·d > 0 yönünde
    atılan ışın çarpamaz; bunları elemek hem hız hem de dışbükey nesnede
    kesin "kendini gölgelemez" sonucunu verir.
    """
    d = (mesh.corners - plane_point) @ np.asarray(normal, dtype=float)
    return np.flatnonzero(np.any(d > tol_m, axis=1))


def occluded(origins: np.ndarray, directions: np.ndarray, corners: np.ndarray, chunk: int = 64) -> np.ndarray:
    """(N, M) bool: N başlangıçtan M yönde atılan ışın üçgenlerden birine çarpıyor mu.

    `corners`: (T, 3, 3). Möller–Trumbore, t > T_MIN_M; çift yüzlü (arka
    yüzler de çarpar). Başlangıçların ofsetini çağıran verir.
    """
    o = np.asarray(origins, dtype=float)
    d = np.asarray(directions, dtype=float)
    hit = np.zeros((len(o), len(d)), dtype=bool)
    if len(corners) == 0 or len(o) == 0 or len(d) == 0:
        return hit
    for s in range(0, len(o), chunk):
        oo = o[s : s + chunk]
        h = hit[s : s + chunk]
        for v0, v1, v2 in corners:
            e1, e2 = v1 - v0, v2 - v0
            pvec = np.cross(d, e2)  # (M, 3)
            det = pvec @ e1  # (M,)
            ok = np.abs(det) > 1e-15
            inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
            tvec = oo - v0  # (n, 3)
            u = (tvec @ pvec.T) * inv[None, :]  # (n, M)
            qvec = np.cross(tvec, e1)  # (n, 3)
            v = (qvec @ d.T) * inv[None, :]
            t = (qvec @ e2)[:, None] * inv[None, :]
            h |= ok[None, :] & (u >= -BARY_TOL) & (v >= -BARY_TOL) & (u + v <= 1 + BARY_TOL) & (t > T_MIN_M)
    return hit
