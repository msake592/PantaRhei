# Measured solar reflectance / absorptance of pigmented polyethylene (PE)

Scope note: about 20 tool calls. Several key full texts could not be retrieved (Wiley paywall, a 403 on the RUG repository PDF, a 403 on the Hindawi/Wiley page). Every item is labelled **MEASURED-PE** (a measured broadband solar value on a PE sample), **MEASURED-other** (measured, but not a PE solar value), **VENDOR** (manufacturer or trade-press claim with no traceable test), or **UNVERIFIED** (seen only in a search snippet; the full text was not read). Only MEASURED-PE values are candidates for α in the tool.

## Q1. Which colours of pigmented PE have published measured solar reflectance or absorptance?

### Takeaway
I found only **one** traceable, measured, broadband solar reflectance value for an opaque-ish, thick, pigmented PE sample: a **green LDPE injection-moulded plate with TSR = 20.3 % (ASTM E903)**. It comes from a DuPont patent, not a peer-reviewed paper. I found **no measured solar reflectance values for red, yellow, blue, orange, white, black or grey PE** (HDPE/LLDPE/MDPE) plaques, rotomoulded parts or playground slides. Blue and black values do exist, but for **polypropylene** (same patent).

### Cited Findings
- **MEASURED-PE (green LDPE, thick plate).** DuPont patent US 2011/0151163 A1 (= WO2010037071A1, EP2337813B1, CN102164997A; inventors J. S. Bloom and J. D. Connolly Jr.; priority 2008-09-29), Example 6.
  - Sample: LDPE Petrothene NA-206000 with 0.6 wt % "Green 260 obtained from Sheppard [sic] Colors", injection-moulded plate. The plates were made by the Example 3 method, whose dimensions read "4 cm × 7.5 cm × 3.2 cm thick" in the text, probably a typo for 3.2 mm.
  - Measured TSR, "according to ASTM E424 and E903":
    - Sample 34, no TiO₂: **E903 TSR = 20.3 %** (E424 = 20.3 %).
    - Sample 35, + 1 wt % TiO₂ DLS 210: E903 36.4 % (E424 38 %).
    - Sample 36, + 1 wt % DLS 220: E903 37.7 % (E424 39.4 %).
    - Sample 37, + 1 wt % nano-TiO₂ P190: E903 25.4 % (E424 25.9 %).
  - The patent does not state the instrument, wavelength range or solar weighting spectrum for TSR, and it gives no transmittance. So opacity is not confirmed, and α = 1 − ρ is only valid if the plate is opaque.
  - The pigment identity is given only as a trade name. Chemistry is not stated, and I did not verify it.
  - Source: [Google Patents US20110151163A1](https://patents.google.com/patent/US20110151163A1/en); [CN102164997A](https://patents.google.com/patent/CN102164997A/en). The tables were reconstructed from scrambled page text, so check them against the original PDF.
- **MEASURED-other (polypropylene, not PE; same patent, Examples 3–4, injection-moulded plates, ASTM E903).** These show the order of magnitude for coloured polyolefin plates:
  - Blue PP, 0.57 wt % "Blue 385": E903 TSR **19.0 %**. With 1 wt % DLS 220 TiO₂: 49.7 %.
  - Black PP, 0.84 wt % "Black 10P922": E903 TSR **19.7 %**. With DLS 220: 26.9 %.
  - Example 3, red and blue PP series: base values 18.0 % and 26.1 % (E903). The column mapping in the extracted text is ambiguous.
  - Source: [US20110151163A1](https://patents.google.com/patent/US20110151163A1/en)
- **MEASURED-other (LDPE films, thin).** Monaci, Pucci, Picchioni, Versteeg & Ruggeri (2023), *Polym. Adv. Technol.* 34(4):1106–1117, [doi:10.1002/pat.5955](https://doi.org/10.1002/pat.5955).
  - They measured TSR of LDPE films with carbon black, Sicopal Black (inorganic, NIR-reflective), Paliogen Black (organic, NIR-reflective), TiO₂ and glass bubbles.
  - Abstract-level results:
    - TiO₂ and glass bubbles gave the highest TSR.
    - Paliogen Black had a higher TSR than carbon black.
    - Adding TiO₂ or glass bubbles to the blacks raised TSR by 12.7 % and 13.6 %. It is not stated whether these are absolute or relative changes.
    - The films ran about 10 °C cooler than the carbon black film under sunlight.
  - Per-sample TSR numbers, film thickness and method were **not obtained**: the full text was blocked.
  - Source: [RUG portal record](https://research.rug.nl/en/publications/enhancing-the-cooling-properties-of-low-density-polyethylene-film)
- **MEASURED-other (coloured LDPE mulch films, translucent).** Al-Kayssi & Al-Karaghouli (Solar Energy Research Center, Baghdad; field experiment June–Sept 1987) used 100 µm LDPE sheets with 1 % pigment (red, yellow, green, blue, black) and pyranometers (0.3–3 µm).
  - The retrieved chapter gives only a ranking of solar transmittance: blue < yellow < green < red < transparent. It also says red absorbs more than the transparent film. There are no numeric ρ or α values.
  - These films are translucent, so α ≠ 1 − ρ.
  - Source: [FAO document T0455E, Ch. 24](https://www.fao.org/4/t0455e/T0455E0o.htm)
- **UNVERIFIED (PE greenhouse films with NIR-reflective additives).** Gulrez et al. (2013), *Adv. Mater. Sci. Eng.*, [doi:10.1155/2013/575081](https://onlinelibrary.wiley.com/doi/10.1155/2013/575081).
  - A search snippet reports NIR reflectance of 37–54 % across blends. This is NIR only, not solar-weighted, and the films are translucent.
  - I could not open the full text (403).

### Inferences
- The patent values suggest that a mass-coloured, mid-tone polyolefin plate without white pigment sits around **TSR ≈ 18–28 %**: green LDPE 20.3 %, blue PP 19.0 %, black PP 19.7 % (E903). That would give α ≈ 0.72–0.80 if the plates are opaque.
  - Opacity is not documented, and the "black" was apparently an NIR-reflective black.
  - This is a range inferred from three non-PE-specific or patent samples. It is **not** a sourced per-colour α for playground PE.
- Adding 1 wt % pigmentary TiO₂ roughly doubled TSR in these plates. So α for a real product depends strongly on the undisclosed TiO₂ content of the masterbatch, not only on hue. A colour name alone ("red slide") does not determine α.

### Gaps
- No measured solar reflectance or absorptance found for **red, yellow, orange, blue, white, black or grey PE (HDPE, LLDPE, MDPE)** plaques or rotomoulded parts. For the tool these should read "hesaplanamadı" (could not be calculated) unless a measurement is obtained.
- The Monaci et al. 2023 per-sample TSR table (LDPE black and white films) was not read. Getting the PDF through university access would give the only peer-reviewed PE TSR values found.
- The DuPont patent does not report transmittance or the spectral weighting. Its "Green 260" and "Black 10P922" pigment chemistries were not verified.

## Q2. Measurement methods and sample descriptions

### Takeaway
The only traceable PE value (DuPont Example 6) cites ASTM E903/E424 but gives no instrument, spectrum or wavelength range. Field and lab playground studies use ASTM E903 (lab spectrophotometer with integrating sphere), ASTM E1918 or C1549 (field), and ASTM E1980 (SRI).

### Cited Findings
- ASTM E903 measures solar reflectance over **250–2500 nm** with integrating spheres; ASTM C1549 is the portable-reflectometer alternative — [ASTM C1549 summary (buildsite)](https://www.buildsite.com/astm/C1549)
- The 2025 playground report used:
  - an albedometer: two pyranometers, 280–2800 nm, per ASTM E1918;
  - a two-mask variant with masks measured in the lab per ASTM E903;
  - SRI per ASTM E1980, with an assumed emissivity of 0.95.
  - Source: Paolini, Pfautsch, Wujeska-Klause et al., "Too Hot to Play" final report, UNSW/Western Sydney University, v1, 08/09/2025 — [PDF](https://www.westernsydney.edu.au/content/dam/digital/pdf/eds/general/urban-transformations/too-hot-to-play-finalreport-RG231282.pdf)
- LBNL-linked cool-colour roofing work measured coupons per ASTM E903-96 using a Perkin-Elmer Lambda 900 UV-VIS-NIR spectrophotometer with an integrating sphere. It notes that its own weighting predicts solar heat gain of spectrally selective surfaces more accurately than the E903 weighting. Roofing materials, not PE — [OSTI 986314](https://www.osti.gov/servlets/purl/986314)

### Inferences
- For cool (NIR-reflective) colours, the choice of solar weighting spectrum (ASTM G173 AM1.5 global vs. E891 or E903 tables) changes TSR by a few percentage points. Any α used in the tool should state its weighting spectrum.

### Gaps
- No PE source found that states its full measurement chain: instrument, sphere, 300–2500 nm range, G173 weighting, thickness, backing and transmittance.

## Q3. Cool / NIR-reflective pigments in PE: conventional vs. cool versions

### Takeaway
Conventional vs. cool comparisons in PE exist qualitatively: Monaci 2023 (LDPE films) and Shepherd Color (spectral curves in HDPE). Pairs of numeric TSR values for opaque coloured PE were not obtained. Most numeric claims are vendor figures not tied to a PE test.

### Cited Findings
- **MEASURED-other (spectra only, no TSR number).** Shepherd Color (2019) shows reflectance curves (200–2400 nm) of carbon black vs. "IR Black" pigments tested **in HDPE**.
  - Carbon black is flat and low across UV-VIS-NIR. The IR black absorbs in the visible and reflects beyond about 700 nm.
  - No TSR value, loading or thickness is given.
  - Source: [Shepherd Color, Arctic IR pigments and black plastic recycling (PDF)](https://www.shepherdcolor.com/wp-content/uploads/2019/09/ShepColor_IR-Black-Recycling_FINAL.pdf)
- **MEASURED-other.** Monaci et al. 2023 (above): NIR-reflective organic black (Paliogen) > carbon black in TSR in LDPE films; adding TiO₂ or glass bubbles raises TSR; about 10 °C cooler — [doi:10.1002/pat.5955](https://doi.org/10.1002/pat.5955)
- **VENDOR.** Trade article (Plastemart, 26 Feb 2010, unattributed, citing BASF and Shepherd literature):
  - carbon black TSR < 5 %;
  - Paliogen/Lumogen Black reflect "up to 45 %";
  - Sicopal Black K 0095 "up to 30 %" of solar energy.
  - No polymer, thickness or method is given — [Plastemart](https://www.plastemart.com/plastic-technical-articles/ldpe-low-density/1366)
- **UNVERIFIED (patent).** CN102367316A, a polyolefin colour masterbatch with a blue NIR-reflective pigment, reportedly gives TSR = 60 % (search snippet; full text not read) — [Google Patents](https://patents.google.com/patent/CN102367316A/en)
- **UNVERIFIED.** A PET/NIR pigment composite study used an HDPE-premixed masterbatch and reported 67 % NIR solar reflectance for a blue pigment (search snippet; the matrix is PET, not PE) — [ResearchGate](https://www.researchgate.net/publication/261958301_Preparation_and_Properties_of_Polyethylene_Terephthalate_PETNear_Infrared_Reflective_Pigment_NIR_Composites)
- **MEASURED (TiO₂-filled HDPE, white, not coloured).** A melt-blended HDPE/TiO₂ study is reported, via a search snippet, to have raised HDPE solar reflectance, with good dispersion at 2.5 wt % and agglomeration at 3 wt %. Numbers were not read — [Taylor & Francis ref (informahealthcare mirror)](https://informahealthcare.com/doi/full/10.1080/1023666X.2014.885340)

### Inferences
- Within the same hue, the difference between conventional and cool PE can be large: carbon black < 5 % vs. IR blacks of tens of %, per vendor claims and the Monaci trend. So α for a "black" or "dark" slide could plausibly range from about 0.95 down to about 0.6–0.7 depending on pigment. That is a reason not to assign α by colour name alone.

### Gaps
- No peer-reviewed paired conventional-vs-cool TSR table for opaque coloured HDPE, LLDPE or MDPE was retrieved.
- LBNL "Cool Colors" pigment characterisations (Levinson, Berdahl, Akbari) use pigments in acrylic or roofing coatings, not PE. I did not search them in depth because they do not answer the PE question directly.

## Q4. Playground-specific studies (slides, panels)

### Takeaway
Playground studies report **surface temperatures** of plastic slides by colour, and solar reflectance of **ground surfaces** (rubber soft-fall, concrete). None I found measured the solar reflectance of a plastic slide or panel.

### Cited Findings
- "Too Hot to Play" final report (UNSW/WSU, 2025):
  - It thermally imaged an unshaded plastic slide at North Rocks (Figure E1, 7 Feb 2025) but **did not report its solar reflectance**.
  - Table 2 lists measured solar reflectance of surfaces only. These are rubber/EPDM soft-fall, **not PE**:
    - "White" rubber: 0.18
    - dark rubber: 0.06–0.07
    - blue patch: 0.16
    - teal rubber: 0.25–0.26
    - green rubber: 0.06
    - artificial turf: 0.21
    - white concrete: 0.39
    - grass: 0.23–0.24
  - Dark soft-fall (SR 0.06) exceeded 85 °C.
  - It recommends SRI ≥ 29.
  - Source: [report PDF](https://www.westernsydney.edu.au/content/dam/digital/pdf/eds/general/urban-transformations/too-hot-to-play-finalreport-RG231282.pdf)
- Texas Tech / Arizona State: a **green** moulded plastic slide with an HDPE coating measured 71.7 °C in sun vs. 43.9 °C in tree shade. A **beige** slide of the same material measured 63.9 °C in sun. These are surface temperatures; no optical properties were given — [ScienceDaily, 11 Nov 2015](https://www.sciencedaily.com/releases/2015/11/151111172514.htm)
- News investigation: blue slides near 200 °F (about 93 °C) in sun vs. a yellow slide at 136–145 °F at the same park. This is journalism with an IR thermometer, not an optical measurement — [KSL](https://www.ksl.com/article/35334811/blue-slides-surfaces-may-reach-200-degrees-investigators-say)
- **VENDOR.** A tank vendor says white TiO₂-pigmented rotomoulded tanks reflect 75–85 % of solar IR. Marketing; not traceable — reported via search snippet from [One Source Plastics blog](https://onesourceplastics.com/blog/polyethylene-tank-uv-degradation-outdoor-service-life-prediction-using-astm-d4329-fluorescent-uv-and-astm-d2565-xenon-arc-test-methods/)

### Inferences
- The slide temperature data are consistent with darker or more saturated PE colours absorbing more. But they are confounded by orientation, wind, time and coating, and cannot be inverted into α without a heat-balance model and its assumptions. They should not be used as α values.

### Gaps
- No measurement of solar reflectance (ASTM E903, C1549 or E1918) on an actual rotomoulded LLDPE or HDPE playground slide or panel was found.
- The playground report's statement that rubber soft-fall is "comparable to a black paint" concerns rubber, not PE.

## Q5. Thin agricultural or greenhouse PE films

### Takeaway
Film data exist (coloured mulch transmittance ranking; NIR-additive greenhouse films). They are translucent, so they cannot provide α = 1 − ρ for thick, opaque playground parts.

### Cited Findings
- Coloured 100 µm LDPE mulch, 1 % pigment: only the transmittance order blue < yellow < green < red < transparent is retrievable — [FAO T0455E Ch.24](https://www.fao.org/4/t0455e/T0455E0o.htm)
- Gulrez et al. 2013: NIR reflectance 37–54 % (UNVERIFIED snippet) — [doi:10.1155/2013/575081](https://onlinelibrary.wiley.com/doi/10.1155/2013/575081)
- Monaci et al. 2023: LDPE films; thickness and opacity unknown to me — [doi:10.1002/pat.5955](https://doi.org/10.1002/pat.5955)

### Inferences
- For films, α = 1 − ρ − τ, and τ is significant. Film values would overestimate α if τ is ignored, and are not transferable to millimetre-thick parts.

### Gaps
- No film study found that reports all three of ρ, τ and α, solar-weighted, per colour.
