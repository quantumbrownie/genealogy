#!/usr/bin/env python3
"""Look for things in a tree that can't be right. It only reports: nothing is changed.

    python3 tools/check_tree.py app/family.json
    python3 tools/check_tree.py people=FILE kin=FILE records=FILE events=FILE
    python3 tools/check_tree.py ... --accepted data/checks-accepted.json

The first form reads a whole tree. The second reads the collections of a private tree,
each saved by db_query (as_file). Give all the collections you have; people is required.

A "problem" is between entries the tree is fairly sure of. It's "worth a look" when one
of them is marked unsure or lead. Only problems make this fail (exit code 1).

Clashes the family has decided to keep go in the --accepted file, a list like
    [{"rule": "parent-too-old", "who": ["rf", "r"], "why": "Two records disagree"}]
"""
import argparse, json, re, sys
from datetime import date

OLDEST = 105          # age at death
YOUNGEST_PARENT = 14
OLDEST_MOTHER = 50
OLDEST_FATHER = 65
YOUNGEST_MARRIED = 15
AROUND = 3            # years of leeway for "c."

MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
DATE = re.compile(r'(?:(?:(\d{1,2}) )?([A-Za-z]{3,9}) )?(\d{4})')


def one(text):
    """A single date as (first day it could be, last day it could be)."""
    m = DATE.fullmatch(text.strip())
    if not m:
        return None
    day, month, year = m.groups()
    y = int(year)
    if month is None:
        return date(y, 1, 1), date(y, 12, 31)
    month = month.lower()
    full = ('january february march april may june july august september '
            'october november december').split()
    if month not in MONTHS and month not in full and month != 'sept':
        return None
    n = MONTHS.index(month[:3]) + 1
    try:
        if day:
            d = date(y, n, int(day))
            return d, d
        last = date(y + (n == 12), n % 12 + 1, 1).toordinal() - 1
        return date(y, n, 1), date.fromordinal(last)
    except ValueError:
        return None


def when(text):
    """A date as written in the tree, as (earliest, latest). None if it can't be read."""
    m = re.fullmatch(r'\s*(c\.|probably|by|before|after)?\s*(?:early |late )?(.+?)( or earlier| or later)?\s*', str(text))
    if not m:
        return None
    how, rest, open_end = m.groups()
    parts = [one(p) for p in re.split(r' to |–|-', rest)]
    if not all(parts) or len(parts) > 2:
        return None
    lo, hi = parts[0][0], parts[-1][1]
    if how in ('c.', 'probably'):
        lo, hi = date(lo.year - AROUND, 1, 1), date(hi.year + AROUND, 12, 31)
    elif how in ('by', 'before'):
        lo = date.min
    elif how == 'after':
        hi = date.max
    if open_end == ' or earlier':
        lo = date.min
    elif open_end:
        hi = date.max
    return lo, hi


def years_between(a, b):
    """Whole years from day a to day b, negative if b comes first."""
    if b < a:
        return -years_between(b, a)
    return b.year - a.year - ((b.month, b.day) < (a.month, a.day))


def check(tree, accepted=()):
    people, kin = tree.get('people', {}), tree.get('kin', {})
    records, events = tree.get('records', {}), tree.get('events', {})
    every = {**people, **kin}
    found = []

    def name(k):
        return f"{every[k].get('name', '?')} [{k}]" if k in every else k

    def add(rule, who, text):
        if any(a.get('rule') == rule and a.get('who') == list(who) for a in accepted):
            return
        unsure = any(every.get(k, records.get(k, events.get(k, {}))).get('sure') in ('unsure', 'lead')
                     for k in who)
        found.append({'rule': rule, 'who': list(who), 'level': 'look' if unsure else 'problem',
                      'text': f"{' and '.join(name(k) for k in who)}: {text}"})

    born, died = {}, {}
    today = date.today()
    for k, p in every.items():
        for field, into in (('born', born), ('died', died)):
            if p.get(field):
                d = when(p[field])
                if not d:
                    add('unreadable-date', [k], f'{field} "{p[field]}" can\'t be read as a date')
                elif d[0] > today:
                    add('future-date', [k], f'{field} "{p[field]}" is in the future')
                else:
                    into[k] = d
        if k in born and k in died:
            if died[k][1] < born[k][0]:
                add('died-before-born', [k], f"died {p['died']}, born {p['born']}")
            elif years_between(born[k][1], died[k][0]) > OLDEST:
                add('very-old', [k], f"born {p['born']}, died {p['died']}, over {OLDEST}")
        if p.get('nameOnly'):
            extra = [f for f in ('born', 'died', 'birthPlace', 'deathPlace', 'notes', 'work',
                                 'lives', 'livedIn', 'private') if p.get(f)]
            if extra:
                add('private-detail', [k], 'shown by name only, but also has ' + ', '.join(extra))

    # Who is whose parent. Direct ancestors are keyed by the path to them: rf is r's father.
    parents = []  # (parent, child, is the mother)
    for k in people:
        if len(k) > 1 and k[-1] in 'fm' and k[:-1] in people:
            parents.append((k, k[:-1], k[-1] == 'm'))
    for k, p in kin.items():
        up = p.get('under')
        if up and up not in every:
            add('missing-link', [k], f'listed under "{up}", which is not in the tree')
        line = p.get('line')
        if line and line not in people:
            add('missing-link', [k], f'leads to "{line}", which is not in the tree')
        # "gens" above 1 means generations are missing in between.
        if (p.get('gens') or 1) > 1 or up not in every:
            continue
        pair = [up]
        if up in people and len(up) > 1 and up[-1] in 'fm' and not p.get('half'):
            mate = up[:-1] + ('m' if up[-1] == 'f' else 'f')
            if mate in people:
                pair.append(mate)
        for x in pair:
            mother = x[-1] == 'm' if x in people else every[x].get('sex') == 'f'
            parents.append((x, k, mother))

    for parent, child, mother in parents:
        if child not in born:
            continue
        lo, hi = born[child]
        if parent in born:
            if years_between(born[parent][0], hi) < YOUNGEST_PARENT:
                add('parent-too-young', [parent, child],
                    f"parent born {every[parent]['born']}, child born {every[child]['born']}")
            limit = OLDEST_MOTHER if mother else OLDEST_FATHER
            if lo > born[parent][1] and years_between(born[parent][1], lo) > limit:
                add('parent-too-old', [parent, child],
                    f"parent born {every[parent]['born']}, child born {every[child]['born']}")
        if parent in died:
            last = died[parent][1]
            # A father can die up to nine months before the birth.
            if not mother and last < date(9999, 1, 1):
                last = date.fromordinal(last.toordinal() + 280)
            if lo > last:
                add('born-after-death', [parent, child],
                    f"parent died {every[parent]['died']}, child born {every[child]['born']}")

    for kind, things in (('records', records), ('events', events), ('entry', every)):
        for k, r in things.items():
            for p in r.get('people') or []:
                if p not in every:
                    add('missing-link', [k], f'{kind} names "{p}", who is not in the tree')
            if kind == 'entry' and records:
                for x in r.get('rec') or []:
                    if x not in records:
                        add('missing-link', [k], f'cites record "{x}", which is not there')

    for k, e in events.items():
        title, who = e.get('title', ''), [p for p in e.get('people') or [] if p in every]
        d = when(e['when']) if e.get('when') else None
        if not who or not d:
            continue
        # A birth or death event lists its subject first.
        for words, field, have in ((r'\bis born\b', 'born', born), (r'\bdies\b', 'died', died)):
            x = who[0]
            if re.search(words, title) and x in have and (d[1] < have[x][0] or d[0] > have[x][1]):
                add('event-disagrees', [x], f'"{title}" is dated {e["when"]}, the entry says {field} {every[x][field]}')
        if re.search(r'\bmarr(y|ies)\b', title):
            for x in who[:2]:
                if x in born and years_between(born[x][0], d[1]) < YOUNGEST_MARRIED:
                    add('married-too-young', [x], f'"{title}" in {e["when"]}, born {every[x]["born"]}')
                if x in died and d[0] > died[x][1]:
                    add('married-after-death', [x], f'"{title}" in {e["when"]}, died {every[x]["died"]}')
    return found


def read_export(path):
    out = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and 'id' in d and 'data' in d:
                out[d['id']] = d['data']
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('tree', nargs='+', help='a whole tree file, or collection=FILE for each export')
    a.add_argument('--accepted', help='clashes to leave out, decided by the family')
    o = a.parse_args()
    if len(o.tree) == 1 and '=' not in o.tree[0]:
        with open(o.tree[0], encoding='utf-8') as f:
            tree = json.load(f)
    else:
        tree = {k: read_export(v) for k, v in (t.split('=', 1) for t in o.tree)}
    if not tree.get('people'):
        a.error('no people found, so nothing was checked')
    accepted = []
    if o.accepted:
        with open(o.accepted, encoding='utf-8') as f:
            accepted = json.load(f)
    found = check(tree, accepted)
    for level, heading in (('problem', 'Problems'), ('look', 'Worth a look (marked unsure)')):
        some = [f for f in found if f['level'] == level]
        if some:
            print(f'{heading}:')
            for f in some:
                print(f"  {f['rule']}: {f['text']}")
    problems = sum(f['level'] == 'problem' for f in found)
    print(f"Checked {len(tree['people']) + len(tree.get('kin', {}))} entries: "
          f"{problems} problems, {len(found) - problems} worth a look.")
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
