# Proxy values for the solar absorptance of colored PE (other polymers and pigment systems) and how aging changes it

Scope note: This file covers fallback options for when measured solar reflectance or absorptance values for colored polyethylene are scarce. Every number below links to its source. Where I found no number, the gap is stated. Throughout, "solar" means a broadband 300–2500 nm value weighted by a solar spectrum (ASTM E903 / C1549 / E1918 type). Visible-only or color (L*a*b*) data are flagged as such and are NOT solar absorptance.

Research budget note: Several key full texts were paywalled or returned 403 (MDPI Polymers 2025 GF-PP paper, informahealthcare TiO2-HDPE 2014 paper, ResearchGate black-PP paper). Their numbers below come from search-engine abstracts or snippets and are marked "(abstract-level)". They should be verified against the full text before use in code.

## Q1. Measured solar reflectance/absorptance per color for PP, PVC, ABS, PC, PMMA, WPC

### Takeaway
I found very few peer-reviewed, per-color, E903-type solar reflectance values for colored non-PE bulk plastics. The best measured anchors are black and white endpoints: carbon-black PP has an integral solar absorptance of about 0.95–0.96, and glass-fiber/white PP reaches up to about 0.94 solar reflectance. Mid-tone colored plastics (red, blue, green, yellow) have, as far as I found, no traceable per-color solar data in PP, PVC, ABS, PC, PMMA or WPC. Industry data is mostly patents and marketing, or ASTM D4803/D7990 heat-buildup indices rather than solar absorptance.

### Cited Findings
- **Black (carbon-black) PP:** Carbon-black and CNT-pigmented PP-RCT compounds for solar thermal absorbers reached an "integral solar absorbance" of 95–96 %. A follow-up found pigment concentration had only a small effect on solar-optical properties. JKU Linz group (Wallner, Povacz et al.), integrating-sphere UV-Vis-NIR measurement (abstract-level) — [JKU FoDok: Black pigmented PP materials for solar absorbers](https://fodok.jku.at/fodok/vortrag.xsql?V_ID=11503); [JKU FoDok: Effect of pigment concentration on optical and mechanical properties of PP absorber materials](https://fodok.jku.at/fodok/vortrag.xsql?V_ID=13789); [ResearchGate record](https://www.researchgate.net/publication/257712527_Black_pigmented_polypropylene_materials_for_solar_absorbers); aging of the same materials: [Povacz et al., Energy Procedia SHC 2015, IEA-SHC copy](https://52.iea-shc.org/Data/Sites/1/publications/160301,%20Energy%20Procedia_SHC%202015_Povacz.pdf) (DOI 10.1016/j.egypro.2016.06.280).
- **White / glass-fiber PP:** "Glass Fiber-Reinforced Polypropylene Composites with High Solar Reflectance for Thermal Insulation Applications". Total reflectance was measured with a PerkinElmer Lambda 1050 and a 150 mm Labsphere integrating sphere, and solar reflectance reached up to 94 % (abstract-level; full text returned 403) — [Polymers 2025, 17(3), 274, doi:10.3390/polym17030274](https://doi.org/10.3390/polym17030274).
- **Colored PVC (vinyl siding):** IR-reflective Cr–Fe hematite black pigments have been used in vinyl siding since about 1984 to cut heat buildup (patent; reflectance curves for PVC dispersed on a two-roll mill, no E903 solar values found) — [US 4,424,292 "Infrared reflecting vinyl polymer compositions"](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/4424292). The industry metric for siding is the ASTM D7990 temperature-rise index, which comes from UV-VIS-NIR reflectance spectra and the D4803 heat-lamp spectrum. It is not a solar-weighted absorptance — [ASTM D7990-21 description](https://standards.iteh.ai/catalog/standards/astm/7123fe5d-0bf5-4f84-b333-4ccf638d4187/astm-d7990-21); [ASTM news release on D7990](https://www.astm.org/news/press-releases/new-astm-test-method-helps-determine-temperature-rise-plastic-siding-based-color).
- A California Energy Commission report tracked solar reflectance of 77 wall materials, including a white vinyl siding sample. I did not extract the numbers — [CEC-500-2019-040-APJ](https://www.energy.ca.gov/sites/default/files/2021-06/CEC-500-2019-040-APJ.pdf).
- **Trade example values (not peer-reviewed; sample and method unspecified):** an industry article gives Total Solar Reflectance of 6 % for black and 83 % for white in its example — [PCI Magazine, "IR-Reflective Pigments: A Black Rainbow of Options"](https://pcimag.com/articles/102920-ir-reflective-pigments-a-black-rainbow-of-options). Do NOT use these as model inputs.
- **Unpainted automotive plastics:** A Ford patent reports about 300 % higher 750–2500 nm reflectance for IR-reflective-pigmented parts versus conventional ones, measured by heat buildup under ASTM D4803 (relative, not an absolute solar value) — [US20080138609A1](https://patents.google.com/patent/US20080138609A1/en).
- **WPC decking:** Only patent and marketing claims were found (e.g., "up to 35 % less heat" for CoolDeck boards, and Trex "heat-mitigating" boards based on in-house lab tests). No E903 solar reflectance values — [Deck Specialist 2017](https://issuu.com/building-products/docs/deck_specialist_summer_2017/58); [Trex](https://www.trex.com/why-trex/trex-heat-resistant-decking); [US 11,077,597 patent](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11077597).

### Inferences
- For the black/white endpoints, PP is a usable proxy for PE. Both are semicrystalline polyolefins with n ≈ 1.5 and are transparent across most of the solar NIR (except the C–H overtone bands near 1.2, 1.4 and 1.7 µm). With carbon black the pigment dominates, so 0.95–0.96 is a defensible black-PE stand-in, provided the source says "PP proxy".
- For mid-tone colors I found no traceable plastic-matrix proxy. The honest answer for those colors is "hesaplanamadı", or a bounded range [white endpoint, black endpoint], unless the specific product is measured.

### Gaps
- No peer-reviewed per-color (red, yellow, green, blue) E903/C1549 solar reflectance data was found for PP, PVC, ABS, PC, PMMA or WPC.
- I could not get the full texts of the GF-PP (MDPI) and black-PP papers to confirm the exact numbers, sample thickness, or which solar spectrum was used for weighting.
- CRRC lists roofing and wall products, not playground plastics. I did not check CRRC listings for vinyl wall products directly.

## Q2. Pigment-level studies: does the pigment or the polymer matrix determine solar absorptance? Is cross-matrix proxying defensible?

### Takeaway
LBNL's pigment work (Levinson, Berdahl and Akbari 2005, Parts I and II) shows that solar absorptance of a pigmented layer is set mainly by the pigment's spectral absorption (K) and backscattering (S) coefficients. But the result depends strongly on what lies behind the layer when the layer is not NIR-opaque. Many colored pigments are visibly opaque yet NIR-transmitting. So the same pigment can yield very different solar reflectance over a white versus a black background, and at different thicknesses or loadings. Cross-matrix proxying is defensible only for (a) non-selective blacks such as carbon black, which absorb strongly across the whole solar spectrum, and (b) opaque TiO2 whites. For other colors it is not defensible without matching thickness, loading, TiO2 content and background.

### Cited Findings
- Part I gives the method: the pigment is dispersed in a transparent film of refractive index 1.5, spectral transmittance and reflectance are measured over black and white backings, and Kubelka–Munk-type S and K are derived. The model uses a forward-to-total scattering parameter σ, typically 0.8 — Levinson, Berdahl, Akbari, Sol. Energy Mater. Sol. Cells 89(4):319–349, 2005, doi:10.1016/j.solmat.2004.11.012 — [OSTI 929073](https://www.osti.gov/biblio/929073); [LBNL record](https://heatisland.lbl.gov/publications/solar-spectral-optical-properties).
- Part II surveys common colorants. The authors conclude that NIR-reflecting colors stay cooler than comparable NIR-absorbing colors and that NIR-absorptive pigments should be avoided. High NIR reflectance can come from a reflective metal substrate, an NIR-reflective underlayer, or a pigment that scatters strongly in the NIR — Sol. Energy Mater. Sol. Cells 89(4):351–389, 2005, doi:10.1016/j.solmat.2004.11.013 — [OSTI 929074](https://www.osti.gov/biblio/929074); [LBNL record](https://eta-publications.lbl.gov/publications/solar-spectral-optical-properties-0).
- LBNL pigment-database commentary for Part II (a 2005 draft hosted on coolcolors.lbl.gov and marked as a draft, so cite the published Part II for formal use):
  - Carbon black, bone black, copper chromite black and magnetite are weakly scattering, with strong absorption across the entire solar spectrum. Carbon black is the most strongly absorbing, and all four are "hot" pigments.
  - Cr–Fe oxide "cool" blacks are visibly hiding but NIR-transmitting, so a white background raises their NIR reflectance without changing their appearance.
  - Perylene black reaches NIR reflectance of about 0.85 when applied over white.
  - Iron oxide browns absorb weakly in the NIR and are "cool" only over a white background.
  - Source: [LBNL commentary, black+brown](https://coolcolors.lbl.gov/LBNL-Pigment-Database/assets/LBNL-commentary/black+brown.pdf).
- Cobalt blues show little NIR reflectance over a black background and only modest NIR reflectance over a white one — [LBNL commentary, blue+purple](https://coolcolors.lbl.gov/LBNL-Pigment-Database/assets/LBNL-commentary/blue+purple.pdf).
- **TiO2 white in PE:** Extruded PE foils with 0.23 µm TiO2 were measured over 0.3–50 µm, and the results agreed reasonably with Lorenz–Mie plus four-flux modelling. This is the same pigment-in-matrix physics, applied directly to PE (SPIE 1989, "Radiative Cooling With Pigmented Polyethylene Foils"; no solar number extracted) — [Scilit record](https://scilit.com/publications/80818e70b4bb07513bc267dad543fc20).
- **TiO2 in HDPE (melt-blended):** solar reflectance was reported per band (UV, VIS, IR) and as a solar-weighted value. Dispersion was good at 2.5 wt % with agglomeration at 3 wt % (abstract-level; full text 403) — [Int. J. Polym. Anal. Charact. 2014, doi:10.1080/1023666X.2014.885340](https://informahealthcare.com/doi/full/10.1080/1023666X.2014.885340).
- **Thickness dependence:** In a coatings study, white TiO2 coating reflectance increased with film thickness. Films thicker than about 134 µm were treated as opaque (R + A = 1), with a white reference of R ≈ 0.93 at 17 % PVC (abstract-level via search snippet) — [J. Coat. Technol., Wang (paint.org PDF)](https://www.paint.org/wp-content/uploads/2021/09/jctDEC01-Wang.pdf).

### Inferences
- **Matrix effect:** PE, PP, PVC, PMMA and acrylic binders all have n ≈ 1.45–1.55 and are largely NIR-transparent. So the scattering contrast with a given pigment is similar, and the pigment dominates. The main matrix-specific differences are:
  1. polymer NIR absorption bands (C–H overtones);
  2. PE crystallinity, which causes some intrinsic scattering;
  3. surface gloss and roughness (specular versus diffuse share; a rotomolded surface is matte);
  4. degradation chemistry (Q3).
- **Geometry and formulation dominate the error, not the polymer.** A rotomolded PE wall is several mm thick and colored through its whole thickness ("mass-tone"). It is therefore effectively an infinitely thick layer with no distinct backing. A coating measured over a white or black substrate is not equivalent unless it is opaque across 300–2500 nm. For NIR-transmitting colored pigments, a thick bulk part with low TiO2 behaves somewhere between the "over black" and "over white" coating values. The over-white value overestimates reflectance.
- **Defensible proxy hierarchy:**
  1. a measured value for the actual product or a same-color PE sample;
  2. a polyolefin (PP) sample with the same pigment, measured as an opaque mass-tone plaque;
  3. an opaque coating with the same pigment and loading, giving a bounded estimate with documented uncertainty;
  4. otherwise, report "hesaplanamadı" or the white-to-black bracket.
- Visible color (L*a*b*) cannot be converted to solar absorptance. About half of solar energy is NIR, and pigments of the same visible color can differ widely there (this is the whole basis of "cool colors").

### Gaps
- I found no study that measured the same pigment in PE and in another matrix side by side, so no direct quantification of the matrix effect is available.
- I found no published K/S data for PE-specific pigment packages, such as typical rotomolding colorants. The LBNL pigment database gives per-pigment spectra that could in principle drive a Kubelka–Munk calculation. That is a model, not a measurement, and would need the PE loading and particle details, which are unknown.

## Q3. How much does solar reflectance change after UV/weathering?

### Takeaway
Quantified aging data in solar-reflectance terms exists mainly for roofing products, through CRRC 3-year natural exposure. Thermoplastic single-ply membranes (PVC, TPO) are the closest plastic analog. Bright surfaces lose reflectance, mostly from soiling, black carbon and biomass rather than pigment change. Very dark surfaces tend to gain slightly. Losses are about 2–3× larger in hot, humid Florida than in hot, dry Arizona. I found no solar-reflectance aging data for colored bulk PE, PP or ABS parts. Plastic-aging literature reports color change (ΔE, visible), carbonyl index and similar measures, not solar absorptance.

### Cited Findings
- **Sleiman et al. 2011:** CRRC and ENERGY STAR 3-year aged data. High-initial-reflectance products lost reflectance, while very-low-initial-reflectance products tended to gain. Absolute losses for medium-to-high reflectance samples were 2–3× greater in Florida than in Arizona, with Ohio intermediate. Losses were largest for field-applied coatings, modified bitumen and single-ply membranes, and smallest for factory-applied coatings and metal — Sol. Energy Mater. Sol. Cells 95:3385–3399 — [eScholarship full text](https://escholarship.org/content/qt4n18r135/qt4n18r135.pdf); [LBNL record](https://heatisland.lbl.gov/publications/soiling-building-envelope-surfaces).
- **Single-ply membranes** (defined there as including thermoplastic PVC and TPO): nearly all lost reflectance. Fitted soiling resistance γ (formula ρ_aged = 0.20 + γ(ρ_init − 0.20)) was 0.79 (CRRC1, n=34) and 0.82 (EPA1, n=73). Fractional loss for the most-affected categories was 5–20 % — same source, text and Table 4.
- The **2008 Title 24 provisional formula** is ρ_aged = 0.20 + 0.70(ρ_init − 0.20). It over-predicts aged reflectance for 17.6 % (CRRC1) and 24.0 % (EPA1) of single-ply membranes — same source, Eq. (2) and Table 5.
- **Mechanism:** soot / black carbon was identified as the primary cause of long-term reflectance loss on PVC roofing weathered for 18 years, and microbial growth sped up losses on thermoplastic membranes. Rain and wind washing partly restored reflectance — [Berdahl et al., "Weathering of roofing materials – An overview" (OSTI)](https://www.osti.gov/servlets/purl/1163272); [ORNL/LBNL presentation](https://info.ornl.gov/sites/publications/files/Pub24436.pdf); [aging of cool roofing membranes (eScholarship)](https://escholarship.org/content/qt3qb8j3k7/qt3qb8j3k7.pdf).
- **Accelerated aging:** the LBNL soiling and weathering protocol reproduces 3-year field values in about 3 days and was standardized as ASTM D7897 — [Sleiman et al. 2013 Part II, LBNL-6714E](https://eta-publications.lbl.gov/sites/default/files/lbnl-6714e.pdf); [LBNL news](https://newscenter.lbl.gov/2015/04/14/new-cool-roof-time-machine-will-accelerate-cool-roof-deployment/).
- **Pigment stability:** inorganic IR-reflecting pigments are claimed not to degrade or migrate because the property is intrinsic to the pigment chemistry. This is an industry claim, not independent data — [PCI Magazine](https://pcimag.com/articles/102920-ir-reflective-pigments-a-black-rainbow-of-options). Perylene pigments are described as having excellent lightfastness and weatherfastness — [LBNL commentary](https://coolcolors.lbl.gov/LBNL-Pigment-Database/assets/LBNL-commentary/black+brown.pdf).
- **Carbon-black PP absorbers:** aging was tracked through stabilizer depletion, oxidation temperature, carbonyl index and mechanical properties. I did not find reports of a change in solar absorptance — [Povacz et al. 2016, IEA-SHC copy](https://52.iea-shc.org/Data/Sites/1/publications/160301,%20Energy%20Procedia_SHC%202015_Povacz.pdf); [Wallner et al., Solar Energy 2016 lifetime modelling](https://pubd.iea-shc.org/Data/Sites/1/publications/Lifetime%20modeling%20of%20polypropylene%20absorber%20materials%20for%20overheating%20protected%20hot%20water%20collectors.pdf).

### Inferences
- For a dark or carbon-black PE object (initial ρ ≈ 0.05), the CRRC trend suggests aging changes absorptance only slightly. Soiling pulls reflectance toward roughly 0.2, the soil-layer reflectance assumed in the formula, so a black part may even gain a little reflectance. For white or light parts, aging lowers reflectance and therefore raises absorptance. The γ ≈ 0.7–0.8 range applies to roofing membranes on low-slope, 5° tilt exposure racks. Playground surfaces see different soiling (people, sand) and some cleaning, so these numbers can only be cited as an analogy.
- For mid-tone colors, UV fading and chalking change visible color first. I found no quantified link to solar absorptance.
- The tool should treat aging as a sensitivity range (for example, initial versus Title-24-style aged) rather than as a predicted value, and label it as a roofing-membrane analogy.

### Gaps
- I found no measured solar-reflectance change for weathered colored PE, PP or ABS bulk parts. Plastics weathering studies (Polymer Degradation and Stability and similar) report ΔE, gloss or carbonyl index, which are visible or chemical measures, not solar.
- Climate-specific aging values are given only for Florida, Arizona and Ohio (CRRC), not for any candidate pilot region.

## Q4. Documented solar absorptance of carbon-black PE and white TiO2 PE

### Takeaway
I found no peer-reviewed, solar-weighted absorptance number specifically for carbon-black-filled PE. The closest measured value is carbon-black PP at 0.95–0.96 (integral solar absorbance). Combined with LBNL's finding that carbon black absorbs strongly across the entire solar spectrum, this makes a strong proxy. For white TiO2-PE, measured studies exist (the 1989 PE foil study and the 2014 TiO2-HDPE study), but I could not retrieve their numeric solar values. Value depends on TiO2 loading and thickness.

### Cited Findings
- Carbon-black PP: integral solar absorbance of 95–96 %, weakly dependent on pigment concentration (abstract-level) — [JKU FoDok V_ID=11503](https://fodok.jku.at/fodok/vortrag.xsql?V_ID=11503); [JKU FoDok V_ID=13789](https://fodok.jku.at/fodok/vortrag.xsql?V_ID=13789).
- Carbon black is the most strongly absorbing of the non-selective blacks, with strong absorption across the whole solar spectrum — [LBNL commentary / Part II](https://coolcolors.lbl.gov/LBNL-Pigment-Database/assets/LBNL-commentary/black+brown.pdf); [Part II, OSTI 929074](https://www.osti.gov/biblio/929074).
- TiO2-PE foils (SPIE 1989) — [Scilit](https://scilit.com/publications/80818e70b4bb07513bc267dad543fc20); TiO2-HDPE (2014) — [doi:10.1080/1023666X.2014.885340](https://informahealthcare.com/doi/full/10.1080/1023666X.2014.885340). Numeric solar values were not retrieved.
- Opaque TiO2 coating reference: R ≈ 0.93 (coating, not PE; abstract-level) — [paint.org Wang PDF](https://www.paint.org/wp-content/uploads/2021/09/jctDEC01-Wang.pdf).
- Glass-fiber PP up to 0.94 solar reflectance (abstract-level) — [doi:10.3390/polym17030274](https://doi.org/10.3390/polym17030274).

### Inferences
- Black PE: α_solar ≈ 0.95–0.96, labeled "PP proxy, Wallner/Povacz (JKU)". The error from the matrix change is likely small because carbon black dominates absorption, and the measured insensitivity to concentration supports this. This inference should be stated in the limitations section.
- White PE: a measured PE source exists but the number is still unverified. Do not insert 0.9x values until the 2014 HDPE or 1989 foil paper is read in full. Note that loading (2.5–3 wt % in the 2014 study) and thickness both matter.
- Colors between white and black: use a bracket or "hesaplanamadı" (see Q1 and Q2).

### Gaps
- No full-text verification was possible for the black-PP absorbance, the white HDPE solar reflectance, or the GF-PP reflectance, because of 403 errors.
- I found no solar absorptance for rotomolded colored PE playground products from manufacturers or independent labs.
