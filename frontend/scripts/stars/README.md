# Bright stars

From `frontend`, run `python3 scripts/stars/generate.py --check` to reproduce and validate
`app/components/starCatalog.ts`. Omit `--check` to regenerate it. The first run downloads
the catalogues into an ignored `.cache/` directory. Subsequent runs work offline.
The site ships just the generated rows and the handwritten facts in `solarSystemData.ts`.

## Selection and accuracy

- Rank the 4,995 Hipparcos entries with Johnson V < 6 over both hemispheres by
  increasing V, then numeric HIP identifier. At rank 1,000 the value is 4.59.
  Keep all 998 brighter entries and all 13 at that value. Magnitudes are catalogue
  values. Variable stars can change brightness, and some multiple systems have
  combined photometry while others have separate entries.
- `curated.csv` links the original 365 display names to HIP identifiers by position.
  All were within 6 arcseconds of the updated coordinates. Fourteen fainter entries
  bring the total to 1,025. Existing names take priority, followed by IAU names
  and then Bayer, Flamsteed or HR designations from Yale.
- Read VizieR's proper-motion-corrected J2000 equatorial coordinates in degrees
  from the Hipparcos new reduction. Round to five decimals. Match by Henry Draper
  number against Yale J2000 coordinates. The 1,023 comparisons have a median
  separation of 0.476 arcsec and maximum of 10.926 arcsec (HR 2948).
  Xi Ursae Majoris and Xi Scorpii lack Hipparcos astrometric solutions. Use Yale
  J2000 coordinates and check against Hipparcos Input Catalogue J2000
  positions (0.93 and 7.63 arcsec away, respectively).
  These checks catch mismatches. They do not measure astrometric uncertainties.
- The generator rejects discrepancies above 12 arcseconds, duplicate names,
  duplicate positions and unexpected pairs within 2 arcminutes. Alpha Centauri
  (A) and Toliman (B) are 16.48 arcseconds apart. Beta1 and Beta2 Tucanae are
  26.99 arcseconds apart. Both pairs have distinct HIP and HD identifiers.
- Spectral classes are coarse color hints. Preserve curated classes and use the
  first letter of the Hipparcos spectrum for new entries. For approximate distances
  in light-years divide 3261.56 by parallax in milliarcseconds. Keep existing
  estimates when parallax is below 20 times its reported standard error.
  For new entries require at least 5 times the error. Zero indicates an uncertain
  distance (28 entries). Both Alpha Centauri components use the same orbital
  parallax of 750.81 mas from [Akeson et al. 2021](https://doi.org/10.3847/1538-3881/abfaff).

## Sources and credits

This work made use of the VizieR catalogue access tool, CDS, Strasbourg, France
([Ochsenbein et al. 2000](https://ui.adsabs.harvard.edu/abs/2000A%26AS..143...23O/abstract)).

- ESA 1997, [Hipparcos Main Catalogue, I/239](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/239)
  for V magnitudes, spectra and identifiers.
- F. van Leeuwen 2007, [Hipparcos, the New Reduction, I/311](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/311)
  for astrometry and parallaxes.
- D. Hoffleit and W. H. Warren Jr. 1991, [Yale Bright Star Catalogue, fifth revised edition, V/50](https://cdsarc.cds.unistra.fr/viz-bin/cat/V/50)
  for cross-checks, designations and two positions.
- C. Turon et al. 1993, [Hipparcos Input Catalogue, I/196](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/196)
  for the two checks of Yale positions.
- Names adapted from the IAU Working Group on Star Names,
  [IAU Catalog of Star Names](https://www.iau.org/public/themes/naming_stars/),
  [2022-04-04 ASCII names](https://www.pas.rochester.edu/~emamajek/WGSN/IAU-CSN.txt),
  Creative Commons Attribution. Constellation abbreviations expanded to
  [Latin genitives](https://www.iau.org/IAU/IAU/Astronomy-FAQs/Constellations.aspx).
