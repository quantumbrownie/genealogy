"""python3 -m unittest discover tests"""
import json, os, re, sys, unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from build_shared import build, is_past, leaks  # noqa: E402
from gedcom import export, when  # noqa: E402

FULL = json.load(open(os.path.join(ROOT, 'sample', 'full.json'), encoding='utf-8'))


class Shared(unittest.TestCase):
    def setUp(self):
        self.out, self.names, self.gone = build(FULL)
        self.text = json.dumps(self.out, ensure_ascii=False)

    def test_private_notes_never_appear(self):
        self.assertNotIn('walnut', self.text)
        self.assertNotIn('shipping company', self.text)
        self.assertNotIn('"private"', self.text)

    def test_living_people_are_names_only(self):
        for k in ('r', 'rf', 'rm'):
            self.assertTrue(self.out['people'][k]['nameOnly'])
            self.assertFalse({'born', 'birthPlace', 'notes', 'work'} & set(self.out['people'][k]))
        self.assertNotIn('born', self.out['kin']['tess'])

    def test_no_dates_counts_as_living(self):
        self.assertFalse(is_past({'name': 'Someone'}, 110))
        self.assertFalse(is_past({'name': 'Someone', 'born': 'soon after the war'}, 110))

    def test_past_people_keep_their_details(self):
        self.assertEqual(self.out['people']['rfff']['died'], '1971')
        self.assertEqual(self.out['people']['rfffff']['born'], 'c. 1838')

    def test_undated_ancestor_of_someone_long_ago_is_past(self):
        full = json.loads(json.dumps(FULL))
        full['people']['rffffff'] = {'name': 'Abel Ashgrove', 'sure': 'unsure', 'notes': 'No dates.'}
        self.assertNotIn('nameOnly', build(full)[0]['people']['rffffff'])

    def test_hidden_relatives_take_their_descendants_with_them(self):
        full = json.loads(json.dumps(FULL))
        full['kin']['marco']['hide'] = 'yes'
        self.assertFalse({'marco', 'livia'} & set(build(full)[0]['kin']))

    def test_unlinked_people_and_leads_stay_out(self):
        self.assertNotIn('ernest', self.out['kin'])
        self.assertNotIn('josiah', self.out['records'])
        self.assertIn('josiah', build(FULL, leads=True)[0]['records'])

    def test_kept_leads_keep_the_fields_that_sort_them(self):
        kept = build(FULL, leads=True)[0]['records']
        self.assertEqual((kept['josiah']['rank'], kept['josiah']['place']), ('top', 1))
        self.assertEqual(kept['halcyon']['end'], 'Someone else')
        self.assertEqual(len(kept['orchardphoto']['needs']), 2)

    @staticmethod
    def checked(**names):
        a, b = names
        return {'--'.join(sorted(names)): {'people': [a, b], 'names': names, 'on': '2026-01-01'}}

    def ticks(self, *checks, **changes):
        full = json.loads(json.dumps({**FULL, 'checks': {k: v for c in checks for k, v in c.items()}}))
        for k, change in changes.items():
            full['kin'][k].update(change)
        return build(full)[0]['checks']

    def test_human_verified_links_are_shared_without_the_date(self):
        got = self.ticks(self.checked(rf='Daniel Ashgrove', rff='Walter Ashgrove'))
        self.assertEqual(got, {'rf--rff': {'people': ['rf', 'rff'], 'names': {'rf': 'Daniel Ashgrove', 'rff': 'Walter Ashgrove'}}})

    def test_out_of_date_ticks_stay_out(self):
        self.assertEqual(self.ticks(self.checked(rf='Daniel Ashgrove', rff='Somebody Else')), {})

    def test_ticks_on_people_left_out_stay_out(self):
        tick = self.checked(marco='Marco Moretti', rmff='Pietro Moretti')
        self.assertEqual(len(self.ticks(tick)), 1)
        self.assertEqual(self.ticks(tick, marco={'hide': 'yes'}), {})
        self.assertEqual(self.ticks(self.checked(ernest='Ernest Ashgrove', rffff='Samuel Ashgrove')), {})

    def test_a_spouse_known_only_by_name_is_never_shared_by_a_tick(self):
        self.assertEqual(self.ticks(self.checked(marco='Marco Moretti', spouse='Anna Furlan')), {})

    def test_a_verified_entry_is_shared_without_the_date(self):
        got = self.ticks({'rff': {'person': 'rff', 'name': 'Walter Ashgrove', 'on': '2026-01-01'}})
        self.assertEqual(got, {'rff': {'person': 'rff', 'name': 'Walter Ashgrove'}})

    def test_an_out_of_date_or_hidden_entry_stays_out(self):
        self.assertEqual(self.ticks({'rff': {'person': 'rff', 'name': 'Somebody Else'}}), {})
        self.assertEqual(self.ticks({'marco': {'person': 'marco', 'name': 'Marco Moretti'}}, marco={'hide': 'yes'}), {})

    def test_an_undo_is_shared(self):
        self.assertEqual(self.ticks({'rff': {'person': 'rff', 'off': True}}), {'rff': {'person': 'rff', 'off': True}})

    def test_chinese_is_shared_only_for_english_that_is_shared(self):
        rmm = FULL['people']['rmm']
        zh = {'people-rmm': {'pairs': [{'en': rmm['private'], 'zh': '私事'}, {'en': 'Eleni Moretti', 'zh': '埃莱尼'}, {'en': 'Greece', 'zh': '希腊'}]},
              'people-rf': {'pairs': [{'en': FULL['people']['rf']['born'], 'zh': '生日'}]}}
        self.assertEqual(build({**FULL, 'zh': zh})[0]['zh'],
                         {'people-rmm': {'pairs': [{'en': 'Eleni Moretti', 'zh': '埃莱尼'}, {'en': 'Greece', 'zh': '希腊'}]}})
        self.assertNotIn('zh', self.out)

    def test_the_sample_page_is_up_to_date(self):
        with open(os.path.join(ROOT, 'app', 'family.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f), build(FULL, leads=True)[0])

    def test_pointers_all_resolve(self):
        here = set(self.out['people']) | set(self.out['kin'])
        for kind in self.out.values():
            for r in kind.values():
                self.assertLessEqual(set(r.get('people') or []), here)
                self.assertLessEqual(set(r.get('rec') or []), set(self.out['records']))

    def test_private_wording_copied_into_a_public_note_is_caught(self):
        full = json.loads(json.dumps(FULL))
        full['people']['rmm']['notes'] = full['people']['rmm']['private']
        self.assertTrue(leaks(full, build(full)[0]))
        self.assertFalse(leaks(FULL, self.out))


class Gedcom(unittest.TestCase):
    def test_dates(self):
        for a, b in {'21 Jul 1863': '21 JUL 1863', 'c. 1830': 'ABT 1830', 'Mar 1776': 'MAR 1776', 'after Mar 1851': 'AFT MAR 1851',
                     '1901': '1901', '': None, 'early 1950s': '(early 1950s)'}.items():
            self.assertEqual(when(a), b)

    def test_every_pointer_has_a_target_and_lines_are_short(self):
        ged = export(FULL)
        defined = set(re.findall(r'^0 (@\w+@)', ged, re.M))
        used = set(re.findall(r'^[1-9] \w+ (@\w+@)$', ged, re.M))
        self.assertLessEqual(used, defined)
        self.assertLess(max(map(len, ged.split('\n'))), 256)

    def test_links_go_both_ways(self):
        ged = export(FULL)
        fams = {}
        for block in ged.split('\n0 '):
            m = re.match(r'(@F\d+@) FAM', block)
            if m:
                fams[m[1]] = set(re.findall(r'^1 CHIL (@I\d+@)$', block, re.M))
        for block in ged.split('\n0 '):
            m = re.match(r'(@I\d+@) INDI', block)
            for f in re.findall(r'^1 FAMC (@F\d+@)$', block, re.M) if m else []:
                self.assertIn(m[1], fams[f])


if __name__ == '__main__':
    unittest.main()
