# Databases, standards and manufacturer datasheets: measured solar reflectance / absorptance of colored plastics (PE)

Scope note: research was done 2026-12-03 with web search and fetch. Several primary PDFs (CPSC handbook, a geomembrane paper) could not be text-extracted in this environment; those gaps are flagged explicitly. No numeric optical value in this file was invented. Where only a search-engine snippet was seen, it is labelled "snippet, unverified".

## 1. Does the CRRC Rated Products Directory (or similar listings) include polyethylene or other plastic products with colored finishes?

### Takeaway
No polyethylene product with a CRRC rating was found. The CRRC directories rate roof and wall products, which include polymer-molded roofing, and list initial and 3-year aged solar reflectance and thermal emittance. They are not a source for HDPE/LLDPE playground plastics, and no PE entry could be retrieved.

### Cited Findings
- CRRC maintains two public Rated Products Directories, one for roofs and one for walls. Only products with active ratings are listed — [CRRC product rating overview](https://coolroofs.org/product-rating/overview); [CRRC Roof Directory](https://coolroofs.org/directory/roof); [CRRC Wall Directory](https://coolroofs.org/directory/wall)
- Wall directory fields: Date Added, CRRC Product ID, Manufacturer, Brand and Model, Product Type, Color, Solar Reflectance (Initial, 3-Year), Thermal Emittance (Initial, 3-Year). Filters: keyword, product type, color, SR/TE ranges, manufacturer, product market. The filters do not cover material composition (e.g., "polyethylene"). The page is rendered dynamically, and an automated fetch returned "No results found", so no listings could be read — [CRRC Wall Directory](https://coolroofs.org/directory/wall)
- An automated fetch of the roof directory also returned no listings, so the list of product-type options could not be read — [CRRC Roof Directory](https://coolroofs.org/directory/roof)
- CRRC does not require rated products to meet any minimum SR or TE value; it only reports measured values. New products may first show "Rapid Ratings", which the measured 3-year aged values replace after field weathering. This was seen in a search summary of CRRC pages, not verified verbatim — [CRRC Roof Program FAQs](https://coolroofs.org/programs/roof-rating-program/roof-program-faqs); [CRRC-1 Roof Product Rating Program Manual 2025-01-23](https://coolroofs.org/documents/CRRC-1-Roof-Product-Rating-Program-Manual_2025-01-23.pdf)
- The CRRC-1 manual has a rule for "polymer-molded shake/slate/tile": all shapes must be tested to find the lowest solar reflectance. This covers polymer roofing products, not PE sheet or rotomolded parts. Seen in a search summary only — [CRRC-1 Roof Product Rating Program Manual 2025-01-23](https://coolroofs.org/documents/CRRC-1-Roof-Product-Rating-Program-Manual_2025-01-23.pdf)
- A CRRC-2 Wall Rating Program Manual exists, current version 2025-10-01 — [CRRC-2 Wall Rating Program Manual 2025-10-01](https://coolroofs.org/documents/CRRC-2-Wall-Rating-Program-Manual_2025-10-01.pdf)

### Inferences
- Even if a polymer roofing tile (often a filled polyolefin or PVC compound) is listed, its SR applies to that specific product and pigment package. It cannot be used as a value for a colored HDPE/LLDPE playground part. At best it could serve as an order-of-magnitude illustration, and it must be labelled as a different product.
- The CRRC format (initial and 3-year aged SR) is a useful template for how this project should report optical inputs: the source, the initial vs. aged value, and the test method.

### Gaps
- Not checked: the directory content (it needs an interactive browser session), the ENERGY STAR roof products list (now retired/archived) and the LBNL Cool Wall listings. Whether any specific polymer/PVC/TPO entries exist, and their SR values, is unknown. An interactive browser query of coolroofs.org filtered by product type would answer this.
- The exact test methods named in CRRC-1/CRRC-2 (expected to be ASTM C1549, ASTM E903, ASTM E1918 for SR and ASTM C1371 for emittance) were not verified from the manual text in this session.

## 2. Do HDPE playground sheet makers or rotomolding compound/masterbatch suppliers publish solar reflectance/absorptance per color?

### Takeaway
None of the datasheets checked contain any solar reflectance, solar absorptance, NIR reflectance or color-measurement value. They give mechanical and thermal properties, sometimes service temperature, and qualitative "UV-stabilized / colorfast" claims. Quantified TSR (total solar reflectance) data exists for cool pigments sold to plastics compounders (BASF, etc.), but not for specific PE playground grades or colors.

### Cited Findings
- **Röchling Play-Tec UV-stabilized green (PE-HD / PE 300), product ID 590987, TDS v1.0, released 11/12/2024.** I read the full text by decompressing the PDF. It contains no optical, solar or color-measurement data. It describes the material qualitatively as "UV-stabilized", "Colourfast" and "UV-resistant". Its numeric properties:
  - density > 0.96 g/cm³ (DIN EN ISO 1183-1)
  - melting temperature 130–135 °C (ISO 11357-3)
  - thermal conductivity 0.40 W/(m·K) (DIN 52612-1)
  - thermal capacity 1.90 kJ/(kg·K) (DIN 52612)
  - CLTE 150–230 ×10⁻⁶ /K (DIN 53752)
  - long-term service temperature −30 to 80 °C; short-term maximum 100 °C
  - Vicat B 67 °C (DIN EN ISO 306)
  - Values are described as "average values … in accordance with DIN EN 15860" and are non-binding.
  — [Röchling Play-Tec UV-stabilized green TDS (EN)](https://www.roechling.com/fileadmin/assets/87/09/Play-Tec®%20UV-stabilized%20green%20–%20Technical%20Data%20Sheet%20(EN)%20[590987].pdf)
- Röchling publishes TDS for other Play-Tec variants (PCR black, PCR bicolor). These were not read in full, and nothing indicates they contain optical data — [Play-Tec UV stabilized PCR black TDS (PL)](https://www.roechling.com/fileadmin/assets/Play-Tec®%20UV-stabilized%20PCR%20black%20–%20Technical%20Data%20Sheet%20(PL).pdf); [Play-Tec PCR bicolor 746635 TDS](https://www.roechling.com/fileadmin/assets/Technical%20Data%20Sheet%20Play-Tec®%20UV-stabilized%20PCR%20bicolor%20746635%20PL.pdf)
- **King Plastic King ColorCore (HDPE).** Distributor copies of the data sheet describe it as "environmentally stabilized" for outdoor use, saying it will not rust, delaminate or rot under UV, humidity or water. That is a qualitative claim with no optical numbers. A distributor properties sheet gives a heat deflection temperature of 75 °C (167 °F) at 66 psi (ASTM D648) and a brittleness temperature below −76 °C (ASTM D746). These figures come from a search summary, and the document date is unknown. No solar reflectance values were found — [Curbell: King ColorCore HDPE Data Sheet](https://www.curbellplastics.com/wp-content/uploads/2022/11/King-ColoreCore-HDPE-Data-Sheet.pdf); [AC Plastics: ColorCore Properties](https://www.acplasticsinc.com/media/ColorCore%20Properties.pdf); [TAP Plastics: King ColorCore literature](https://www.tapplastics.com/image/pdf/King-ColorCore-Literature.pdf)
- **King ColorBoard.** Listed for playground equipment, with a matte surface on both sides. Distributor pages give density 0.955 g/cm³ (ASTM D792) and tensile strength 4,100 psi (ASTM D638). No optical data — [Boedeker: King ColorBoard](https://www.boedeker.com/Product/King-ColorBoard); [Alro ColorBoard brochure](https://www.alro.com/dataPDF/Plastics/PlasticsBrochures/Brochure_ColorBoard.pdf)
- **Vycom (Plaskolite) Playboard HDPE.** The line card says "UV stable" and easy to clean. No optical data was found — [Curbell: HDPE Playboard Line Card](https://www.curbellplastics.com/wp-content/uploads/2022/11/HDPE-Playboard-Line-Card.pdf); [Plaskolite/Vycom HDPE fabrication guide](https://plaskolite.com/docs/default-source/fab/fab057_vyc_hdpe.pdf)
- **Pigment suppliers (not PE grades).** BASF markets NIR-reflective "cool pigments" for plastics (Sicopal, Sicotan, Meteor Plus, Lumogen black) and offers a TSR calculation tool (CoolSim). According to a search summary, BASF says its NIR-transparent/reflective blacks reach about 30–35 % TSR, while carbon-black systems can be as low as about 4 % TSR. These are pigment-level and marketing-level figures, not product measurements of a PE part with a stated method — [BASF: Cool pigments for plastics](https://aerospace.basf.com/cool-pigments-for-plastics.html); [BASF: Heat-reflective cool pigments](https://aerospace.basf.com/heat-reflective-cool-pigments.html)
- A PCI Magazine article describes solar-reflective colorants and TSR computed over 300–2500 nm, weighted with ASTM G173-03. That article is about coatings, not PE — [PCI Mag: Solar reflective colorants](https://www.pcimag.com/articles/98308-solar-reflective-colorants)
- Rowa Masterbatch announced a deep-black NIR-reflective masterbatch in 2026 (Fakuma). The listed carriers are PC, PMMA and PA, not PE. No TSR number was seen — [Fakuma product novelty](https://www.fakuma-messe.de/en/Product-Innovations/14409-deep-black-design-meets-functionality--new-nir-reflective-black-masterbatch)
- Teknor Apex sells dry colorants for rotational molders. Nothing indicates solar-reflective grades or published TSR — [Teknor Apex colorants & masterbatches](https://teknorapex.com/colorants-masterbatches)
- A COLOSOL Premium White listing says it is suitable for rotomolding, but the search snippet showed no TSR data — [UL Prospector: COLOSOL Premium White](https://additives.ulprospector.com/additives/en/datasheet/266166/colosol-premium-white)
- **Rotomolded tanks.** Poly Processing (a tank maker) says black tanks run warmer than light or white tanks but calls the difference "nominal". This is a qualitative vendor statement with no measured reflectance — [Poly Processing: black tanks for outdoor use](https://blog.polyprocessing.com/blog/black-tanks-for-outdoor-use); [Poly Processing: changing tank color](https://blog.polyprocessing.com/blog/changing-the-color-of-a-polyethylene-tank-what-to-consider)
- **HDPE geomembranes (snippet, unverified).** A Geosynthetics Society proceedings paper (S22-04) reported xenon-arc surface temperatures: smooth white HDPE geomembrane about 43 °C, white/gray about 49 °C, textured black about 64 °C, smooth black about 67 °C. It ties the heat gain to solar reflectance. The PDF could not be text-extracted here, so the authors, year, conditions and any SR values are unverified. This is a temperature result, not an absorptance value, and the paper should be read before it is cited — [Geosynthetics Society S22-04](https://library.geosyntheticssociety.org/wp-content/uploads/resources/proceedings/122021/S22-04.pdf)

### Inferences
- In this search, no traceable, product-level α or ρ value exists for colored HDPE playground sheet or rotomolded LLDPE. For the PoC, the absorptance of a colored PE part currently has to be treated as "hesaplanamadı" (could not be calculated), or taken from peer-reviewed spectral measurements, which are another researcher's scope.
- The Röchling TDS values (k = 0.40 W/m·K, c = 1.90 kJ/kg·K, service temperature up to 80 °C) are sourced thermal parameters that could be useful later for the surface-temperature phase (Aşama 2). They are not optical parameters.
- Carbon black, the usual UV stabilizer and black pigment in PE, gives very high absorptance. Black PE parts should therefore sit near the high-α end, but there is no product-level number for them.

### Gaps
- Not checked: Polymer Industries (SEABOARD/ColorBoard), Simona, Matrix Polymers, Ampacet, Clariant, Avient, LyondellBasell, Borealis and ExxonMobil rotomolding grade datasheets. This was due to time and tool-call limits, so absence of data is not proven for them. In my experience, resin grade TDS list MFI, density and ESCR but not optical data. That is an expectation, not a verified finding.
- To get per-color solar reflectance, the next step is a direct request to the manufacturer asking whether any ASTM E903 or C1549 measurement exists, or measuring samples yourself.

## 3. Do playground standards or guidance (EN 1176, ASTM F1487, CPSC Handbook) mention surface temperature, color or solar reflectance of plastic parts?

### Takeaway
The guidance found is qualitative only. CPSC warns about burns from sun-heated equipment (metal explicitly, and in older and secondary material also plastic and dark-colored surfaces) and recommends shade and orientation. No playground standard or handbook found gives a solar reflectance requirement or an optical property for plastics. EN 1176-1 explicitly excludes UV-exposure risk from its scope.

### Cited Findings
- CPSC Document #5036, "Prevent Burns on Hot Metal Playground Equipment" (reposted by NJ DCA), says bare or painted steel decks, slides or steps in direct sunlight can get hot enough to cause serious contact burns within seconds. Children have suffered second- and third-degree burns. It covers metal only; plastic, color, shade and orientation are not mentioned — [NJ DCA repost of CPSC #5036](https://www.nj.gov/dca/divisions/dhcr/rec/burns.html)
- The current CPSC Public Playground Safety Handbook (Pub. 325; a Washington State document of 2026 refers to the 2025 edition) was downloaded but could not be text-extracted here. Its exact wording on burns, shade or color is not verified — [CPSC Pub. 325](https://www.cpsc.gov/s3fs-public/325.pdf); [CPSC public playground handbook](https://www.cpsc.gov/s3fs-public/cpsc-public-playground-handbook.pdf)
- According to a search summary, a Washington State DOH document (2026) cites the CPSC Handbook. It advises shading playgrounds from direct sunlight, considering the orientation of equipment to reduce sun exposure, and having adults touch surfaces with the back of the hand before children use them. It also says that materials other than metal (plastic, rubber) can cause burns. Not verified verbatim — [WA DOH Playground Safety 333-419](https://doh.wa.gov/sites/default/files/2026-04/333-419-EPH-Playground-Safety.pdf)
- According to a search summary, an older CPSC-related publication (No. 3200, archived) lists dark-colored plastics and rubbers among surfaces of concern. Not verified against the current edition — [UNT web archive: CPSC 3200](https://webarchive.library.unt.edu/web/20120916104037/http://www.cpsc.gov/cpscpub/pubs/3200.pdf)
- The current edition of EN 1176-1 is EN 1176-1:2017+A1:2023. Its scope states that it does not cover the risk of exposure to excessive UV radiation. No surface-temperature clause could be confirmed from the public previews — [BSI Knowledge: EN 1176-1](https://knowledge.bsigroup.com/products/playground-equipment-and-surfacing-general-safety-requirements-and-test-methods); [iTeh: EN 1176-1](https://standards.iteh.ai/catalog/standards/cen/4e52b84a-5cf9-406a-ae26-05b212e3e88c/en-1176-1-2008)

### Inferences
- The fact that playground standards say nothing about optical properties is itself a point for the project's limitations section. The tool's "relative exposure" output fills a gap that the guidance only covers qualitatively ("shade it, orient it").
- A burn-threshold side output (an open question in CLAUDE.md) would need a sourced contact-burn temperature/time threshold. None was found in these documents; the CPSC text gives no numeric threshold.

### Gaps
- ASTM F1487 text was not accessed (paywalled), so it is unknown whether it addresses hot surfaces.
- Whether EN 1176-1:2017+A1:2023 has any clause on surface temperature is not verified.
- The exact 2025 CPSC Handbook text needs to be extracted (e.g., with pdftotext) to quote it.

## 4. Measurement standards and definitions: ASTM E903, C1549, E1918, G173, ISO 9050, EN 410; is α = 1 − ρ for opaque samples?

### Takeaway
ASTM E903 is the reference lab method: a spectrophotometer with an integrating sphere measures spectral reflectance, absorptance and transmittance, which are then weighted with a reference solar spectrum. ASTM C1549 is a portable 4-wavelength reflectometer method for opaque surfaces that is checked against E903. For an opaque sample, energy conservation gives α = 1 − ρ − τ with τ = 0, so α = 1 − ρ. This identity was not found quoted verbatim in the pages accessed.

### Cited Findings
- ASTM E903 "covers the measurement of spectral absorptance, reflectance, and transmittance of materials using spectrophotometers equipped with integrating spheres" and specifies methods for computing solar-weighted properties from the spectral values. It uses standard reference solar spectral distributions, or other spectra if their source is reported — [ASTM E903-20](https://store.astm.org/e0903-20.html)
- ASTM C1549 (C1549-16, reapproved 2022) determines the solar reflectance of flat opaque materials, in the lab or the field, with a portable solar reflectometer. The instrument reads at 380, 500, 650 and 1220 nm and is calibrated with specimens of known solar reflectance. The standard does not replace E903, which measures 250–2500 nm with integrating spheres, and it is validated by comparison with E903. It applies to specimens with specular and diffuse properties and is "particularly suited" to opaque materials. Its stated purpose is to supply SR data for evaluating surface temperatures and heat flows — [ASTM C1549 (active)](https://store.astm.org/standards/c1549)
- TSR for cool pigments is computed over 300–2500 nm using the ASTM G173-03 reference spectrum (coatings context) — [PCI Mag: Solar reflective colorants](https://www.pcimag.com/articles/98308-solar-reflective-colorants)

### Inferences
- For an opaque PE part (pigmented, a few mm thick), α_solar = 1 − ρ_solar holds if transmittance is truly zero. Thin or lightly pigmented PE (natural or white grades) can transmit some sunlight, so opacity should be checked or τ measured as in E903. A solar-weighted α also depends on the reference spectrum used (e.g., G173 global tilt vs. direct normal), because the hourly spectrum differs from the reference. This is a modelling approximation to state in the limitations.
- For the MVP formula absorbed = α × DNI·cosθ: strictly, the α that matches direct-beam irradiance would be weighted with a direct-normal spectrum. Using a hemispherical/global-weighted α is a small but real approximation, and it should be stated.

### Gaps
- Not verified in this session: ASTM E1918 (field pyranometer method for large horizontal surfaces), ASTM G173 (definitions of the AM1.5 global tilt and direct-normal spectra), ISO 9050 and EN 410 (glazing standards that define solar direct transmittance/reflectance and the solar direct absorptance α_e = 1 − τ_e − ρ_e). They are listed here from general knowledge only and should be confirmed from standard abstracts before being cited.
- The CRRC manuals' exact list of accepted test methods was not verified.
