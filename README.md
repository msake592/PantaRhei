# PantaRhei

How will an object age under the sun, depending on where you place it?

PantaRhei is a proof-of-concept tool that compares the long-term solar
exposure of 3D objects placed at real-world locations. Under the hood it
computes surface-level sunlight over time with a physics-based engine,
accounting for shading by surrounding buildings and trees.

> **Status:** early development. Data loaders (PVGIS TMY, AHN) are done;
> the core exposure engine is in progress. See [ROADMAP.md](ROADMAP.md).

## Example question

*Where in this neighbourhood should a plastic playground go so that its
plastic parts last longer? What changes if I move it from spot A to
spot B, and which faces wear out first?*

The answer is a **relative comparison**, e.g. "the slide receives X%
less annual direct irradiance at B than at A", not an absolute lifetime
prediction. Absolute damage estimates are only produced when sourced
material coefficients exist.

## Approach

Two scales:

1. **Site scale:** candidate locations in the pilot area are picked by
   a horizon-angle scan of a digital surface model (buildings and
   trees). A sun/shade map from
   [SOLWEIG](https://github.com/UMEP-dev/solweig) is used to cross-check
   our results.
2. **Object scale:** per-face exposure of a simple 3D object: sun
   position → surface normal → direct normal irradiance × cos θ →
   shadow test (ray casting) → hourly → annual accumulation (kWh/m²).
   The two candidate locations share the same sun position, so the
   difference between them comes from shading; the difference between
   faces comes from the angle of incidence.

Climate input: an hourly Typical Meteorological Year from PVGIS.

## Roadmap

| Stage | Scope |
|---|---|
| MVP | One object, two candidate locations (open + shaded), direct irradiance, annual accumulation, absorbed energy for one sourced material |
| 2 | Diffuse irradiance, UV dose, surface temperature, thermal cycle count |
| 3 | Damage/ageing model for one material, sourced coefficients only |
| 4 | Future climate scenarios (CMIP6/SSP), results reported as ranges |

## Known limitations

- The MVP models **direct irradiance only**. Shaded surfaces still
  receive diffuse light (and a large share of UV is diffuse), so MVP
  open-vs-shaded comparisons overstate the difference. Results are not
  labelled "total irradiance" until diffuse and reflected components are
  added.
- One pilot area with good elevation data; not a general-purpose tool.
- No lifetime or damage predictions without sourced material data.

Design decisions and their alternatives are recorded in
[decisions/](decisions/README.md).

## License

GPL-3.0. See [LICENSE](LICENSE).
