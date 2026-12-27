#!/usr/bin/env python3
"""Export the tree as GEDCOM 5.5.1, which most family tree programs can open.

    python3 tools/gedcom.py app/family.json family.ged
"""
import json, re, sys

MONTHS = 'JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC'.split()


def when(text):
    t = str(text or '').strip()
    if not t:
        return None
    m = re.fullmatch(r'(c\.|about|before|after|by)?\s*(?:(\d{1,2})\s+)?(?:([A-Za-z]{3})[a-z]*\s+)?(\d{4})', t)
    if m and (not m[3] or m[3].upper() in MONTHS):
        pre = {'c.': 'ABT ', 'about': 'ABT ', 'before': 'BEF ', 'by': 'BEF ', 'after': 'AFT '}.get(m[1] or '', '')
        return pre + ' '.join(x for x in (m[2], m[3] and m[3].upper(), m[4]) if x)
    return '(' + t.replace('(', '').replace(')', '') + ')'


def text(level, tag, value, out):
    """Long text is split over CONT (new line) and CONC (same line) as the standard asks."""
    first = True
    for line in str(value).split('\n'):
        parts = [line[i:i + 200] for i in range(0, len(line), 200)] or ['']
        for i, p in enumerate(parts):
            if first:
                out.append(f'{level} {tag} {p}'.rstrip())
                first = False
            else:
                out.append(f'{level + 1} {"CONC" if i else "CONT"} {p}')


def export(data):
    people, kin, records = (data.get(k, {}) for k in ('people', 'kin', 'records'))
    everyone = {**people, **kin}
    ids = {k: f'@I{i}@' for i, k in enumerate(everyone, 1)}
    recs = {k: f'@S{i}@' for i, k in enumerate(records, 1)}
    fams, extra = {}, {}

    def family(father, mother, spouse=None):
        return fams.setdefault((father, mother, spouse), [])

    mate = lambda k: k[:-1] + ('m' if k[-1] == 'f' else 'f')
    for k in people:
        f, m = k + 'f', k + 'm'
        if f in people or m in people:
            family(f if f in people else None, m if m in people else None).append(k)
    for k, p in kin.items():
        u = p.get('under')
        if u in people:
            other = mate(u) if len(u) > 1 and mate(u) in people and not p.get('half') else None
            if len(u) == 1:
                other = None
            pair = (u, other) if u[-1] == 'f' else (other, u)
            family(*pair).append(k)
        elif u in kin:
            pair = (None, u) if kin[u].get('sex') == 'f' else (u, None)
            family(*pair, kin[u].get('spouse') or None).append(k)
    for k, p in kin.items():
        if p.get('spouse') and not any(p.get('spouse') == s and k in (f, m) for f, m, s in fams):
            family(*((None, k) if p.get('sex') == 'f' else (k, None)), p['spouse'])

    fid = {key: f'@F{i}@' for i, key in enumerate(fams, 1)}
    child_in, parent_in = {}, {}
    for key, children in fams.items():
        for c in children:
            child_in.setdefault(c, []).append(fid[key])
        for p in key[:2]:
            if p:
                parent_in.setdefault(p, []).append(fid[key])
        if key[2]:
            extra[key] = f'@X{len(extra) + 1}@'

    out = ['0 HEAD', '1 SOUR FAMILY_TREE_PAGE', '1 GEDC', '2 VERS 5.5.1', '2 FORM LINEAGE-LINKED', '1 CHAR UTF-8',
           '1 SUBM @U1@', '0 @U1@ SUBM', '1 NAME Family tree page']
    for k, p in everyone.items():
        out.append(f'0 {ids[k]} INDI')
        name = p.get('maiden') or p.get('name') or 'Unknown'
        given, _, surname = name.rpartition(' ')
        out.append(f'1 NAME {given} /{surname}/' if given and not p.get('unnamed') else f'1 NAME {name}')
        if p.get('maiden') and p.get('name') and p['maiden'] != p['name']:
            g, _, s = p['name'].rpartition(' ')
            out += [f'1 NAME {g} /{s}/', '2 TYPE married']
        if p.get('native'):
            out += [f'1 NAME {p["native"]}', '2 TYPE aka']
        sex = p.get('sex') or (k[-1] == 'f' and 'm' or 'f' if k in people and len(k) > 1 else '')
        if sex:
            out.append('1 SEX ' + sex.upper())
        for tag, d, place in (('BIRT', 'born', 'birthPlace'), ('DEAT', 'died', 'deathPlace')):
            if p.get(d) or p.get(place):
                out.append(f'1 {tag}')
                if when(p.get(d)):
                    out.append(f'2 DATE {when(p[d])}')
                if p.get(place):
                    out.append(f'2 PLAC {p[place]}')
        if p.get('work'):
            out.append(f'1 OCCU {p["work"]}')
        if p.get('lives'):
            out += ['1 RESI', f'2 PLAC {p["lives"]}']
        if p.get('sure') == 'unsure':
            out.append('1 NOTE Not certain yet: this link is likely but not proved.')
        if p.get('notes'):
            text(1, 'NOTE', p['notes'], out)
        for r, rec in records.items():
            if k in (rec.get('people') or []) or r in (p.get('rec') or []):
                out.append(f'1 SOUR {recs[r]}')
        out += [f'1 FAMC {f}' for f in child_in.get(k, [])] + [f'1 FAMS {f}' for f in parent_in.get(k, [])]
    for key, x in extra.items():
        given, _, surname = key[2].rpartition(' ')
        out += [f'0 {x} INDI', f'1 NAME {given} /{surname}/' if given else f'1 NAME {surname}', f'1 FAMS {fid[key]}']
    for key, children in fams.items():
        f, m, _ = key
        out.append(f'0 {fid[key]} FAM')
        husb, wife = f and ids[f], m and ids[m]
        if key in extra:
            husb, wife = husb or extra[key], wife or extra[key]
        out += [f'1 HUSB {husb}'] if husb else []
        out += [f'1 WIFE {wife}'] if wife else []
        out += [f'1 CHIL {ids[c]}' for c in children]
    for r, rec in records.items():
        out.append(f'0 {recs[r]} SOUR')
        text(1, 'TITL', rec.get('title', 'Untitled'), out)
        if rec.get('kind') or rec.get('when'):
            text(1, 'PUBL', ', '.join(x for x in (rec.get('kind'), rec.get('when')) if x), out)
        if rec.get('text'):
            text(1, 'TEXT', rec['text'], out)
        if rec.get('note'):
            text(1, 'NOTE', rec['note'], out)
        if rec.get('url'):
            out.append(f'1 NOTE {rec["url"]}')
    return '\n'.join(out + ['0 TRLR', ''])


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    ged = export(json.load(open(sys.argv[1], encoding='utf-8')))
    open(sys.argv[2], 'w', encoding='utf-8').write(ged)
    print(ged.count(' INDI\n'), 'people,', ged.count(' FAM\n'), 'families')
