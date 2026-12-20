"""Generate the site star catalogue, or reproduce and verify it with --check."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import re
import statistics
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / '../../app/components/starCatalog.ts'
VIZIER = 'https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?'
IAU = 'https://www.pas.rochester.edu/~emamajek/WGSN/IAU-CSN.txt'


def fetch(filename, url):
    path = ROOT / '.cache' / filename
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        with urlopen(url, timeout=60) as response:
            data = response.read()
        if b'IAU-CSN' not in data and b'#Table' not in data:
            raise ValueError(f'Unexpected catalogue response from {url}')
        path.write_bytes(data)
    return path.read_text(encoding='utf-8').splitlines()


def vizier(filename, source, fields=None, **limits):
    params = {'-source': source}
    if fields:
        params.update({'-out.max': 'unlimited', '-out.add': '_RAJ2000,_DEJ2000',
                       '-out': fields, '-oc.form': 'd'}, **limits)
    lines = fetch(filename, VIZIER + urlencode(params))
    table = (line.split('\t') for line in lines if line and not line.startswith('#'))
    columns = next(table)
    next(table)  # units
    next(table)  # separator
    return [{k: v.strip() for k, v in zip(columns, row)} for row in table]


GREEK = dict(zip(
    'Alp Bet Gam Del Eps Zet Eta The Iot Kap Lam Mu Nu Xi Omi Pi Rho Sig Tau Ups Phi Chi Psi Ome'.split(),
    'Alpha Beta Gamma Delta Epsilon Zeta Eta Theta Iota Kappa Lambda Mu Nu Xi Omicron Pi Rho Sigma Tau Upsilon Phi Chi Psi Omega'.split(),
))
GENITIVE = dict(item.split(' ', 1) for item in """
And Andromedae
Ant Antliae
Aps Apodis
Aqr Aquarii
Aql Aquilae
Ara Arae
Ari Arietis
Aur Aurigae
Boo Bootis
Cae Caeli
Cam Camelopardalis
Cnc Cancri
CVn Canum Venaticorum
CMa Canis Majoris
CMi Canis Minoris
Cap Capricorni
Car Carinae
Cas Cassiopeiae
Cen Centauri
Cep Cephei
Cet Ceti
Cha Chamaeleontis
Cir Circini
Col Columbae
Com Comae Berenices
CrA Coronae Australis
CrB Coronae Borealis
Crv Corvi
Crt Crateris
Cru Crucis
Cyg Cygni
Del Delphini
Dor Doradus
Dra Draconis
Equ Equulei
Eri Eridani
For Fornacis
Gem Geminorum
Gru Gruis
Her Herculis
Hor Horologii
Hya Hydrae
Hyi Hydri
Ind Indi
Lac Lacertae
Leo Leonis
LMi Leonis Minoris
Lep Leporis
Lib Librae
Lup Lupi
Lyn Lyncis
Lyr Lyrae
Men Mensae
Mic Microscopii
Mon Monocerotis
Mus Muscae
Nor Normae
Oct Octantis
Oph Ophiuchi
Ori Orionis
Pav Pavonis
Peg Pegasi
Per Persei
Phe Phoenicis
Pic Pictoris
Psc Piscium
PsA Piscis Austrini
Pup Puppis
Pyx Pyxidis
Ret Reticuli
Sge Sagittae
Sgr Sagittarii
Sco Scorpii
Scl Sculptoris
Sct Scuti
Ser Serpentis
Sex Sextantis
Tau Tauri
Tel Telescopii
Tri Trianguli
TrA Trianguli Australis
Tuc Tucanae
UMa Ursae Majoris
UMi Ursae Minoris
Vel Velorum
Vir Virginis
Vol Volantis
Vul Vulpeculae
""".strip().splitlines())


def designation(yale):
    name = yale['Name'].replace(' ', '')
    if not name:
        return 'HR ' + yale['HR']
    flamsteed, bayer, component = re.fullmatch(r'(\d+)?([a-zA-Z]+)?(\d)?', name[:-3]).groups()
    prefix = GREEK[bayer] + (component or '') if bayer else flamsteed
    return prefix + ' ' + GENITIVE[name[-3:]]


def sexagesimal(value):
    degrees, minutes, seconds = map(float, value.split())
    return math.copysign(abs(degrees) + minutes/60 + seconds/3600, degrees)


def separation(a, b):
    """Angular separation of nearby (RA, dec) points in arcseconds."""
    ra1, dec1, ra2, dec2 = map(math.radians, (*a, *b))
    hav = (math.sin((dec2-dec1)/2)**2 +
           math.cos(dec1)*math.cos(dec2)*math.sin((ra2-ra1)/2)**2)
    return math.degrees(2*math.asin(math.sqrt(hav))) * 3600


def distance(astrometry, curated):
    # Binary orbit solution for both components (Akeson et al. 2021).
    if astrometry['HIP'] in {'71683', '71681'}:
        return round(3261.56 / 750.81, 2)
    plx = float(astrometry['Plx'] or 0)
    error = float(astrometry['e_Plx'] or 0)
    if curated and (not error or plx < 20*error):
        return json.loads(curated['lightYears'])
    if not error or plx < 5*error:
        return 0  # uncertain distance
    ly = 3261.56 / plx
    return round(ly, 1) if ly < 20 else round(ly)


def catalogue():
    with (ROOT / 'curated.csv').open(encoding='utf-8') as f:
        curated = {s['hip']: s for s in csv.DictReader(f)}
    names = {line[89:96].strip(): line[:18].strip() for line in fetch('iau.txt', IAU)
             if line and line[0].isalpha() and line[89:96].strip().isdigit()}
    stars = vizier('hip.tsv', 'I/239/hip_main', 'HIP,HD,Vmag,SpType,Plx,e_Plx', Vmag='<6')
    positions = {s['HIP']: s for s in vizier('hip2.tsv', 'I/311/hip2', 'HIP,Plx,e_Plx,Hpmag', Hpmag='<7')}
    yale = {s['HD']: s for s in vizier('yale.tsv', 'V/50/catalog') if s['HD'] and s['RAJ2000']}
    hic = {s['HD']: s for s in vizier('hic.tsv', 'I/196/main', 'HD', HD='98230,144069')}
    stars.sort(key=lambda s: (float(s['Vmag']), int(s['HIP'])))
    cutoff = float(stars[999]['Vmag'])
    selected = [s for s in stars if float(s['Vmag']) <= cutoff or s['HIP'] in curated]
    rows, residuals, fallback = [], [], {}
    for star in selected:
        hip = star['HIP']
        old = curated.get(hip)
        bsc = yale[star['HD']]
        name = old['name'] if old else names.get(hip) or designation(bsc)
        astrometry = positions.get(hip, star)
        reference = (sexagesimal(bsc['RAJ2000'])*15, sexagesimal(bsc['DEJ2000']))
        if astrometry['_RAJ2000']:
            ra, dec = float(astrometry['_RAJ2000']), float(astrometry['_DEJ2000'])
            residuals.append((separation((round(ra, 5), round(dec, 5)), reference), name))
        else:
            # Xi UMa and Xi Sco have no Hipparcos astrometric solution.
            ra, dec = reference
            check = hic[star['HD']]
            other = (float(check['_RAJ2000']), float(check['_DEJ2000']))
            fallback[hip] = separation((round(ra, 5), round(dec, 5)), other)
        spectral = old['spectral'] if old else star['SpType'][0]
        rows.append([name, round(ra, 5), round(dec, 5), float(star['Vmag']), spectral, distance(astrometry, old)])

    print(f'{len(stars)} Hipparcos candidates, {sum(r[3] < cutoff for r in rows)} brighter, '
          f'{sum(r[3] == cutoff for r in rows)} at V={cutoff}, {len(rows)} total')
    print(f'{len(residuals)} J2000 checks vs Yale, median {statistics.median(d for d, _ in residuals):.3f}", '
          f'maximum {max(residuals)[0]:.3f}" ({max(residuals)[1]})')
    print('Yale fallback vs HIC J2000 in arcseconds:', fallback)
    print('Uncertain distances:', sum(not row[-1] for row in rows))
    if not (len(stars) == 4995 and cutoff == 4.59 and len(rows) == 1025 and
            sum(r[3] <= cutoff for r in rows) == 1011 and len(curated) == 365 and
            curated.keys() <= {s['HIP'] for s in selected} and
            len({s['HD'] for s in selected}) == len({s['HIP'] for s in selected}) == len(rows)):
        raise ValueError('Unexpected catalogue selection')
    if set(fallback) != {'55203', '78727'} or max(fallback.values()) > 12 or max(residuals)[0] > 12:
        raise ValueError('Coordinate cross-check failed')
    if len({r[0].casefold() for r in rows}) != len(rows) or len({(r[1], r[2]) for r in rows}) != len(rows):
        raise ValueError('Duplicate name or position')
    close_pairs = [(a[0], b[0], round(separation(a[1:3], b[1:3]), 2))
                   for i, a in enumerate(rows) for b in rows[i+1:]
                   if abs(a[2] - b[2]) < 120/3600 and separation(a[1:3], b[1:3]) < 120]
    print('Pairs within 2 arcminutes (separation in arcseconds):', close_pairs)
    if {frozenset(p[:2]) for p in close_pairs} != {
        frozenset(('Alpha Centauri', 'Toliman')), frozenset(('Beta1 Tucanae', 'Beta2 Tucanae'))
    }:
        raise ValueError('Unexpected close pair')
    for name, ra, dec, mag, spectral, ly in rows:
        if not (name and 0 <= ra < 360 and -90 <= dec <= 90 and -2 <= mag < 6 and spectral in 'OBAFGKM' and ly >= 0):
            raise ValueError(f'Invalid entry for {name}')
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='verify without rewriting the generated module')
    args = parser.parse_args()
    rows = catalogue()
    text = """// Generated by scripts/stars/generate.py. Sources and credits in scripts/stars/README.md.
// Display name, J2000 RA and declination (degrees), Johnson V, spectral class, approximate light-years.
export const STAR_ROWS: [string, number, number, number, 'O' | 'B' | 'A' | 'F' | 'G' | 'K' | 'M', number][] = [
"""
    text += ''.join('  ' + json.dumps(r, separators=(',', ':')) + ',\n' for r in rows) + '];\n'
    print(f'{len(gzip.compress(text.encode())):,} bytes gzipped')
    if args.check:
        if OUTPUT.read_text(encoding='utf-8') != text:
            raise SystemExit('Out of date. Run python3 scripts/stars/generate.py')
    else:
        OUTPUT.write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
