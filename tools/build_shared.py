#!/usr/bin/env python3
"""Build the copy you share (family.json) from your full data.

    python3 tools/build_shared.py sample/full.json app/family.json

What it leaves out:
  * anything marked  hide, and everything below a hidden relative
  * every  private  note
  * people and events whose link to the family isn't found yet (sure: "lead")
  * leads, unless you pass --leads
  * for anyone who may be living: everything except the name and how they are related
  * Chinese wording (zh) for anything the shared copy doesn't say
  * human verified tags that are out of date, or on someone the shared copy doesn't show

Someone counts as past if they have a death date, were born at least --years ago
(default 110), or are marked  living: "no".  Everyone else counts as living, so a
missing date can't expose anybody by accident.
"""
import argparse, json, re, sys
from datetime import date

KEEP = ('name', 'native', 'order', 'sex', 'sure', 'under', 'line', 'unnamed', 'gens', 'half')
KINDS = ('people', 'kin', 'records', 'events', 'story', 'groups')


def year(text):
    m = re.search(r'\b1\d{3}\b|\b20\d{2}\b', str(text or ''))
    return int(m.group()) if m else None


def is_past(p, years, today=None):
    if p.get('unnamed') or p.get('living') == 'no':
        return True
    if p.get('living') == 'yes':
        return False
    if p.get('died'):
        return True
    born = year(p.get('born'))
    return bool(born and born <= (today or date.today().year) - years)


def clean(d):
    return {k: v for k, v in d.items() if k not in ('private', 'hide', 'living')}


def build(full, years=110, leads=False):
    src = {k: full.get(k, {}) for k in KINDS}
    out = {k: {} for k in KINDS}
    names_only = []

    def person(key, p, past):
        if past:
            return clean(p)
        names_only.append(p.get('name', key))
        return {**{f: p[f] for f in KEEP if f in p}, 'abroad': '', 'nameOnly': True}

    for k, p in src['people'].items():
        if p.get('hide') or p.get('sure') == 'lead':
            continue
        out['people'][k] = person(k, p, is_past(p, years) or born_long_ago(k, src['people'], years))

    gone = {k for k, p in src['kin'].items() if p.get('hide') or p.get('sure') == 'lead'}
    while True:
        more = {k for k, p in src['kin'].items() if p.get('under') in gone} - gone
        if not more:
            break
        gone |= more
    for k, p in src['kin'].items():
        if k not in gone:
            out['kin'][k] = person(k, p, is_past(p, years))

    for kind in ('records', 'events', 'story', 'groups'):
        for k, r in src[kind].items():
            if r.get('hide') or r.get('sure') == 'lead' or r.get('status') == 'lead' and not leads:
                continue
            out[kind][k] = clean(r)

    here = set(out['people']) | set(out['kin'])
    for kind in KINDS:
        for r in out[kind].values():
            if r.get('people'):
                r['people'] = [p for p in r['people'] if p in here]
            if r.get('rec'):
                r['rec'] = [x for x in r['rec'] if x in out['records']]
    if full.get('checks'):
        out['checks'] = ticks(full, out)
    if full.get('zh'):
        out['zh'] = chinese(full['zh'], out)
    return out, names_only, sorted(gone)


def chinese(zh, out):
    """The Chinese wording to share: only for English that is in the shared copy.

    Each entry is a list of pairs, one for a paragraph or a short phrase. A pair is kept
    only if its English is still there, so the Chinese can't say more than the English.
    """
    have = []

    def texts(v):
        if isinstance(v, str):
            have.append(v)
        for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
            texts(x)

    texts({k: v for k, v in out.items() if k not in ('zh', 'checks')})
    parts = {p.strip() for t in have for p in [t, *t.split('\n\n'), *t.split(', '), *t.split(' · ')]}
    kept = {}
    for k, d in zh.items():
        pairs = [p for p in d.get('pairs', []) if p['en'].strip() in parts]
        if pairs:
            kept[k] = {'pairs': pairs}
    return kept


def ticks(full, out):
    """The human verified tags to show in the shared copy, with the names it uses.

    A tag is kept only if the person is in the shared copy and the name has not changed
    since it was checked. The date and anything else on the entry stay behind. Older
    entries are links between two people, kept on the same terms for both ends.
    """
    def name(data, key):
        return {**data.get('people', {}), **data.get('kin', {})}.get(key, {}).get('name')

    def same(key, saved):
        return bool(name(out, key)) and saved == name(full, key)

    kept = {}
    for k, c in full.get('checks', {}).items():
        if c.get('off'):  # undoes an older link for this person
            if name(out, c.get('person')):
                kept[k] = {'person': c['person'], 'off': True}
        elif 'person' in c:
            if same(c['person'], c.get('name')):
                kept[k] = {'person': c['person'], 'name': name(out, c['person'])}
        else:
            a, b = c.get('people') or (None, None)
            if all(same(x, (c.get('names') or {}).get(x)) for x in (a, b)):
                kept[k] = {'people': [a, b], 'names': {x: name(out, x) for x in (a, b)}}
    return kept


def born_long_ago(key, people, years):
    """A direct ancestor with no dates is past if a child of theirs on the line is."""
    k = key[:-1]
    while len(k) > 1:
        if is_past(people.get(k, {}), years) and year(people.get(k, {}).get('born')) \
                and year(people[k]['born']) <= date.today().year - years + 14:
            return True
        k = k[:-1]
    return False


def leaks(full, out):
    """Runs of eight words from private or hidden text that also appear in the shared copy."""
    words = lambda t: re.findall(r'\w+', t)
    shared = ' ' + ' '.join(words(json.dumps(out, ensure_ascii=False))) + ' '
    found = set()
    for kind in KINDS:
        for r in full.get(kind, {}).values():
            texts = [r.get('private') or '']
            if r.get('hide'):
                texts += [str(r.get(f) or '') for f in ('notes', 'note', 'text')]
            for t in texts:
                w = words(t)
                for i in range(len(w) - 7):
                    run = ' '.join(w[i:i + 8])
                    if ' ' + run + ' ' in shared:
                        found.add(run)
    return sorted(found)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('full')
    a.add_argument('out')
    a.add_argument('--years', type=int, default=110)
    a.add_argument('--leads', action='store_true', help='keep leads: open questions and where to look next')
    a.add_argument('--never', help='text file of words or phrases that must not appear, one a line')
    o = a.parse_args()
    full = json.load(open(o.full, encoding='utf-8'))
    out, names, gone = build(full, o.years, o.leads)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if o.never:
        bad = [w for w in open(o.never, encoding='utf-8').read().split('\n') if w.strip() and w.strip() in text]
        if bad:
            sys.exit('Stopped, nothing written. The shared copy would contain: ' + ', '.join(bad))
    open(o.out, 'w', encoding='utf-8').write(text + '\n')
    print({k: len(v) for k, v in out.items()})
    print('Names only:', ', '.join(names) or 'nobody')
    print('Left out:', ', '.join(gone) or 'nobody')
    for run in leaks(full, out):
        print('CHECK, this wording is also in a private note:', run)


if __name__ == '__main__':
    main()
