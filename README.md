# PantaRhei

**Where should a plastic object stand so that it ages the least under the sun?**

PantaRhei compares the long-term solar exposure of a 3D object placed at
different real-world spots. It ray-traces sunlight against a 0.5 m
elevation model of buildings and trees for every hour of a typical year
and sums it per face. Then it adds diffuse sky light, UV, surface
temperature and a relative degradation index.

The pilot is a 2.0 × 1.0 × 1.5 m green polyethylene box at two candidate
spots about 85 m apart in a park in Utrecht (Leidsche Rijn, NL): one open,
one partly shaded by trees.

![Two sites side by side on 21 June and 21 December](docs/figures/two_sites.gif)

*Two sites, two days (top: 21 June, bottom: 21 December), same local time
in every frame. Blue shows shadow cast by the AHN surface model. The dot is
the box's top face, gold when it is in the sun.*

## The answer

The answer is a **relative comparison**, not a lifetime prediction (see
[Limitations](#limitations)).

![Headline result](docs/figures/headline.png)

| Whole box, per year | Open site | Partly shaded site | Shaded site gets |
|---|---:|---:|---:|
| Direct (beam) irradiance | 2989 kWh | 2475 kWh | **17.2% less** |
| Total irradiance (direct + diffuse sky + ground) | 7164 kWh | 6381 kWh | **10.9% less** |
| UV-A dose | 338.4 kWh | 300.0 kWh | **11.3% less** |
| Relative degradation index (UV^p × Arrhenius, Ea = 55 kJ/mol, p = 1) | | | **13.5% less** |

The direct-only gap (17.2%) overstates the real difference: more than half
of the light here is diffuse (54.7% of annual horizontal irradiance), and
diffuse light reaches shaded surfaces too. That is why the gap shrinks to
about 11–14% once the sky, UV and temperature are included.

**How much depends on the exact spot?** An unidentified object about 0.7 m
high and 1 m long touches the south-west corner of the box at the shaded
site. It is kept as a real obstacle, but it alone accounts for 2.3 points of
the direct gap. Moving the box by up to 2 m matters even more (decision
K-033):

| Direct gap, shaded vs open site | Shaded site gets |
|---|---:|
| Main result | 17.2% less |
| Adjacent object removed | 14.9% less |
| Shaded box moved within 2 m (10 of 13 spots valid) | 14.5–20.9% less (median 16.9%) |

Without the object the other gaps shrink too: total irradiance 9.2%, UV-A
9.5%, degradation index 11.6%. At the open site the same moves change the
dose by only 1.7%.

### Per face

![Per-face comparison](docs/figures/faces.png)

The faces do not age evenly. The **west face** loses most at the shaded site
(−56% direct), because trees block the afternoon sun. The **east and north
faces get more** total light and UV at the shaded site. Their sky
view is larger there (east 0.36 vs 0.30, north 0.35 vs 0.26), so they
collect more diffuse light. A direct-only model would miss this.

### Where in the park?

The two candidate spots sit at the 39th (shaded) and 67th (open) percentile
of the map. A full
placement search over a 100 × 150 m area (2 m grid, then a local refinement
and box orientation) finds spots that get up to **92% less** direct
irradiance than the worst spot (259 vs 3220 kWh/yr). Most of them are right
next to dense trees, which brings other trade-offs.

![Placement map](docs/figures/placement_map.png)

The same area as annual *potential sunshine hours* on the ground (sun above
the horizon and not blocked; clouds ignored), from a shadow map for every
daylight hour of the year (4,461 maps, ~10 min). The open site's spot gets
3,527 h, the shaded one 2,755 h.

A cheaper run that samples only every 7th day works for the geometric hours
(95% of pixels within 47 h, about 2%). It does **not** work for the
weather-weighted direct dose: depending on which 7th days are picked, the
map mean swings between 344 and 416 kWh/m², because the sample catches a
different mix of clear and cloudy days. The right panels show both errors.
The demo still uses the 7-day run as a quick check.

![Sunshine hours map](docs/figures/sunshine_map.png)

### Try it: the placement page

`web/index.html` is a small tile map, like a strategy game: drag two boxes
on 1 m tiles, rotate them, or type coordinates, and read how much slower one
spot ages than the other. It opens without a server. The values are
precomputed with the M10 damage rate (`python -m pantarhei.build_tiles`,
~30 min on 4 cores), as a share of a box with nothing around it.

Each box face is sampled at its centre. Against the 0.25 m grid this is off
by 0.2% (median) and 3.8% at most in 40 checked spots. Snapping to the
nearest tile changes the result by 0.1% (median), but by more than 5% in 1%
of 299 random spots. The page
therefore shows how much a 1 m shift would change each spot.

### How long until it turns brittle? (M10)

A sourced damage model turns exposure into time. Kinetics come from one
NIST study of **unstabilized reference HDPE** (Fairbrother et al. 2019,
[PMC11494731](https://pmc.ncbi.nlm.nih.gov/articles/PMC11494731/)): failure
is elongation at break below 20%, damage rate ∝ UV^0.79 × Arrhenius
(Ea = 30.2 kJ/mol), calibrated on lab doses at 30/40/50 °C. Our UV-A
(315–400 nm) is converted to the study's 295–400 nm band hour by hour with
SPECTRL2. Damage is computed per surface element, then averaged per face.

| Box, top face (fastest) | Open site | Partly shaded site |
|---|---:|---:|
| Time to embrittlement (yearly average) | 125 days | 132 days |
| Band (Ea × p × criterion dose) | 100–164 days | 105–172 days |
| Temperature model band (energy balance / Faiman / Sandia) | 125–171 days | 132–181 days |
| Started on 1 June / 1 September | 54 / 247 days | 58 / 249 days |

These are **months, not years**, because the reference material has no UV
stabilizer. It is a yardstick, not a product lifetime. The start season
matters more than the site (4.6× between a June and a September start).
Across the whole box, the shaded site lasts 13% longer (west face 2.1×).

Our surface energy balance runs hot (see the Florida check below), so the
absolute days are also given with two independent empirical module
temperature models, Faiman (IEC 61853) and Sandia, with no fitting
(decision K-030). They give 27–37% longer times; the shaded/open ratio
stays at 1.12–1.13 with all three models.

**Validation (Florida 2016, fixed before running: predicted / observed
within 0.67–1.5).** The same chain was run with hourly ERA5 weather for
the study's outdoor exposure near Homestead (failed after 1512 h). The UV
chain matches the measured dose (58.5 vs 56.7 MJ/m², 295–385 nm). With our
Utrecht thermal assumptions (green PE, absorptance 0.80) the panel runs far
too hot (81 °C vs 54 °C measured) and the check **fails (0.50)**. With one
effective absorptance fitted to the measured panel temperature statistics
(0.41), the check **passes (0.77, band 0.65–1.04)**. Both rows are reported;
the fit was chosen after the first run failed (decision K-029).

### Other shapes: self-shadow and concave corners (K-032)

The box is now one of several shapes. Objects are closed triangle meshes;
each triangle is split into elements of at most 0.25 m, every element gets
its own shadows (exact ray–triangle test against the object itself plus the
DSM ray), sky view (the object's own parts are removed from the M8
closed-form sky view) and damage rate. Besides the face average, the
report now gives the **time until 5% of the surface is brittle**, which
follows hot spots without hanging on a single element.

| Open site (days) | Area average | 5% of surface | Fastest face |
|---|---:|---:|---|
| Box 2.0 × 1.0 × 1.5 m | 234 | 125 | top |
| Step (L section, north half 0.75 m) | 261 | 125 | top |
| Sloped lid (top tilted 26.6° south) | 213 | 100 | sloped top |

On the step, 72% of the direct light on the low top is lost to the
object's own shadow, so the average part lives 11% longer, while the 5%
time does not change (the high top still fails first). A south-tilted lid
fails 20% sooner. The shaded/open ratio stays 1.12–1.14 for all shapes.
Checks: on the box, the mesh path reproduces the M5/M8 sunlit and sky-view
arrays exactly; analytic shadow length and view factor tests; refining the
elements from 0.25 to 0.125 m changes the dose by ≤ 0.6% on every face above
100 kWh/m².
`python -m pantarhei.reproduce_shape` → `decisions/evidence/shape.json`.

## Run the demo

Requires Python ≥ 3.11 and internet access to PVGIS
(`re.jrc.ec.europa.eu`) and PDOK (`service.pdok.nl`). Run it from the
repository root.

```bash
pip install -e ".[dev,viz]"
python -m pantarhei.demo          # ~10 min, single core
```

For the exact reference environment (Python 3.13, the versions the
committed evidence is checked with), install with the lock file:
`pip install -c requirements-lock.txt -e ".[dev,viz]"`. CI runs the
offline tests on every pull request with this lock (Python 3.13) and
with the newest releases (Python 3.11).

The demo:

1. downloads the raw data (PVGIS typical meteorological year, AHN 0.5 m
   DSM/DTM windows) to `data/raw/`;
2. recomputes the per-face annual dose (M5), climate and degradation (M8)
   and a quick every-7th-day sunshine map (M9);
3. compares every number with the committed evidence in
   [`decisions/evidence/`](decisions/evidence/) and prints `PASS`/`FAIL`;
4. draws the figures into `outputs/demo/figures/`.

The run passes when every value matches to within 0.1% or one unit of its
last printed digit. Input files are checked by their SHA-256 hashes, so if
PVGIS or PDOK change their data, the demo says so instead of silently
producing different numbers. `python -m pantarhei.demo --full` adds the
placement map (another ~11 min on 4 cores). Every figure in this README is
rebuilt with `python -m pantarhei.figures`.

Last checked with Python 3.13, numpy 2.5, pandas 3.0, pvlib 0.16,
pyproj 3.8, rasterio 1.5 (`requirements-lock.txt`); the demo prints the
versions it ran with.

**macOS + iCloud:** If `python -m pantarhei.demo` says
`No module named 'pantarhei'` after `pip install -e`, the repo is
probably in an iCloud-synced folder (e.g. `~/Documents`). Python 3.13
skips hidden `.pth` files, and iCloud can hide them. Either create the
virtual environment outside iCloud (`python -m venv ~/.venvs/pantarhei`)
or run with `PYTHONPATH=src`.

## How it works

```
PVGIS TMY (hourly DNI, DHI, GHI, T, wind, RH)       AHN 0.5 m DSM / DTM
        │                                                   │
  sun position (NOAA, apparent elevation)          shadow kernels:
        │                                            • point ray, exact pixel
        │                                              traversal (Amanatides–Woo)
        │                                            • map shadow (Ratti–Richens)
        └───────────────┬───────────────────────────────────┘
                        ▼
   per-face sample grid (0.25 m) → sunlit fraction per hour
                        ▼
   beam = DNI·cosθ·sunlit   sky = Hay–Davies with face sky-view factor
   ground reflection        UV-A share (beam/diffuse split)
                        ▼
   surface energy balance → temperature, time of wetness
                        ▼
   annual dose per face (kWh/m²), relative degradation index
```

| Module | What it does |
|---|---|
| `solar.py` | Sun position (NOAA/Meeus), UTC, apparent elevation with refraction |
| `shadow.py` | Point-ray shadow (exact DDA traversal) and Ratti–Richens shadow map |
| `dose.py` | Per-face annual dose on a 0.25 m grid |
| `sites.py` | The two fixed sites: shared AHN-aligned window, footprint masking |
| `placement.py` | Rotated box anywhere on the map, footprint masking, validity check |
| `sky.py`, `diffuse.py`, `uv.py` | Sky-view factor, Hay–Davies diffuse, ground reflection, UV-A |
| `surface_temp.py`, `degradation.py` | Surface temperature, dew point, relative degradation index |
| `sunshine.py` | Annual sunshine-hours map |
| `demo.py`, `figures.py` | One-command reproduction and the figures above |

Each critical choice (algorithm, numerical scheme, data source, validation
approach) is recorded with its alternatives in
[`decisions/README.md`](decisions/README.md) (in Turkish). The milestones are
in [`ROADMAP.md`](ROADMAP.md).

## Validation

Every result is checked against an analytic case or an independent
reference:

| What | Reference | Result |
|---|---|---|
| Sun position | NREL SPA (pvlib) | max 0.008° elevation, 0.013° azimuth; shadow edge shift ≤ 0.33 m at h ≥ 5° |
| Point-ray vs map shadow kernels | each other, real DSM, two solstices | 0 mismatches |
| Shadow length and direction | analytic tower (H / tan h) | within 1 m |
| Fixed ray step → exact traversal | convergence study | monotone: box gap 15.1 → 16.0 → 16.7 → 17.1 → **17.2%** |
| Annual ground direct irradiance | SOLWEIG (UMEP) | within ±2% with matched sampling; the remaining gap is a DSM-model difference, reported |
| Diffuse model | Perez | Perez minus Hay–Davies, unshaded faces: −3% to +9% (sensitivity, not a pass/fail) |
| Sunshine map day sampling | every day of the year | every 7th day: hours p95 error 47 h (~2%), direct dose p95 16% → map uses every day |
| Damage model (M10) | Florida 2016 outdoor exposure, same material | predicted / observed 0.77 (band 0.65–1.04), acceptance 0.67–1.5 fixed in advance; 0.50 without the temperature fit; 0.68 / 0.72 with Faiman / Sandia temperature, no fit |
| Climate scenarios (M11) | KNMI'23 seasonal key figures | morphed seasonal means equal the table exactly (temperature, humidity; sunshine before the clear-sky cap); today's run reproduces M10 |
| UV chain (M10) | measured outdoor UV dose, 295–385 nm | 58.5 vs 56.7 MJ/m² (+3%) |
| Whole pipeline | committed evidence | `python -m pantarhei.demo` → PASS |

### And in a warmer climate? (M11)

The same chain was run with future weather. Today's hourly typical year
was "morphed" with the official Dutch KNMI'23 climate scenarios (seasonal
changes in temperature, sunshine and humidity; four scenarios, 2050 and
2100): the hour-by-hour pattern stays, the seasonal averages shift
(decision K-031).

| Top face, open site | Days to embrittlement | Change |
|---|---:|---:|
| Today | 125 | – |
| 2050, four scenarios | 112–117 | −7% to −10% |
| 2100, low emissions | 115–117 | −7% to −8% |
| 2100, high emissions | 101–107 | −15% to −19% |

The shaded site changes by the same percentage, so the shaded/open ratio
stays at 1.13 in every scenario: **the site ranking is robust to climate
change.** In 2050 a third or more of the effect comes from more sunshine, not
heat; in a high-emission 2100, heat dominates. Hours above 50 °C on the top
face double (141 → up to 278), which pushes more damage outside the lab's
temperature range.

Results and test logs per milestone:
[`decisions/test_sonuclari.md`](decisions/test_sonuclari.md).

## Limitations

- **Reference material, not product lifetime.** Times to embrittlement
  (M10) are for unstabilized reference HDPE (lab kinetics from one NIST
  study). Real products contain UV stabilizers and last much longer. The
  Utrecht box is green PE (absorptance 0.80) for heating, but its kinetics
  are those of natural HDPE.
- **Arrhenius is extrapolated.** The lab covered 30–50 °C. In Utrecht
  30–96% of the damage builds up below 30 °C and up to 20% above 50 °C. A
  piecewise model through the three lab points gives 15–30% shorter times;
  this is not inside the reported band.
- **Florida validation needed a fitted temperature.** The sample tilt is
  not in the paper (5° south assumed, 0–45° reported), and the panel
  temperature only matches after fitting one effective absorptance to the
  measured statistics. The model fails earlier than observed (0.77).
- **Band conversion is energy only.** SPECTRL2 converts the UV band with a
  clear-sky spectrum in every hour; clouds are assumed not to change the
  spectral shape and no action spectrum is applied. No moisture or rain in
  the damage model; linear damage accumulation is assumed.
- **Direct-only numbers overstate the gap.** The M5 headline (17.2%) uses
  direct light only. Including diffuse light, the gap is 11–14%.
- **A typical year smooths extremes.** PVGIS TMY is one synthetic typical
  year. Long-term dose is N × that year; year-to-year variation is not
  included.
- **Climate scenarios shift averages, not extremes.** Morphing (M11) keeps
  today's days and only shifts seasonal means; more frequent heat waves are
  not modelled. Changes are national averages, and the TMY months
  (2008–2023) are not re-based to the KNMI 1991–2020 reference. Hours that
  would exceed clear-sky radiation are capped, which hides roughly a third
  of the sunshine effect (reported as a variant).
- **The shaded result is local.** A small unidentified object next to the box
  and a shift of 1–2 m change the direct gap between 14.5% and 20.9%. The
  headline is for one exact spot, not for "the shaded part of the park".
- **Leaf-off elevation data.** AHN was flown in winter with bare trees,
  so tree shadows in summer are probably underestimated and the shaded site
  is likely sunnier in the model than in reality.
- **"Pixel = full column" model.** Each 0.5 m DSM pixel is treated as a
  solid column. This is coarse for receivers close to the ground, where a
  10–25 cm bump in the neighbouring pixel can cast a shadow. SOLWEIG samples
  pixel centres instead; the difference (+1.8% to +4.5% on ground pixels) is
  reported, not hidden.
- **No light bounced between an object's own faces.** In concave corners
  the object's own surfaces are treated like M8 obstacles (no reflected
  shortwave, longwave at air temperature), so inner corners get slightly
  too little light.
- **One region, simple shapes.** One park, three simple shapes, one material (green PE,
  absorptance ≈ 0.80 from a single patent sample). It is not a general tool.
- **The placement map is not restricted to the park.** Some "best" spots are
  next to dense trees or outside the playground area.
- **Sunshine hours are geometric.** Clouds are ignored. The map shows when
  the sun *could* reach the ground; the direct dose (kWh/m²) uses the TMY's
  real cloudiness.

## Repository layout

```
src/pantarhei/      engine, reproduce_* scripts (one per milestone), demo, figures
configs/            placement input, material data (M10), KNMI'23 climate figures (M11)
decisions/          decision log, evidence JSON, test log
web/                static placement page + precomputed tile maps (python -m pantarhei.build_tiles)
docs/figures/       README figures (python -m pantarhei.figures)
tests/              offline pytest suite
```

## License

GPL-3.0. See [LICENSE](LICENSE).
