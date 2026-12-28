import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'check_tree.py')
sys.path.insert(0, os.path.join(ROOT, 'tools'))

from check_tree import check, when  # noqa: E402


def tree(people=None, kin=None, **rest):
    return {'people': people or {}, 'kin': kin or {}, **rest}


def who(born=None, died=None, sure='confirmed', **more):
    p = {'name': 'Someone', 'sure': sure, **more}
    if born:
        p['born'] = born
    if died:
        p['died'] = died
    return p


def found(data, accepted=()):
    return {(f['rule'], tuple(f['who']), f['level']) for f in check(data, accepted)}


class Dates(unittest.TestCase):
    def test_reads_the_ways_the_tree_writes_dates(self):
        for text in ('1927', '2 Jul 1927', 'Jul 1927', '2 July 1927', 'c. 1900', 'by 1855', 'before 1788',
                     'after 1850', 'c. 1909 to 1912', 'c. 1909–1912', 'c. Oct 1850', 'c. 9 Apr 1850',
                     'before 12 Apr 1850', 'after Mar 1850',
                     'by early 2004', 'c. 1940 or earlier', 'probably 1892'):
            self.assertIsNotNone(when(text), text)

    def test_or_earlier_leaves_the_start_open(self):
        self.assertEqual(found(tree({'r': who('1945', 'c. 1940 or earlier')})),
                         {('died-before-born', ('r',), 'problem')})
        self.assertEqual(found(tree({'r': who('1900', 'c. 1940 or earlier')})), set())

    def test_reports_a_date_it_cannot_read(self):
        for text in ('19227', '31 Feb 1900', 'Smarch 1900', '12'):
            self.assertIn(('unreadable-date', ('r',), 'problem'), found(tree({'r': who(born=text)})), text)

    def test_reports_a_date_in_the_future(self):
        self.assertIn(('future-date', ('r',), 'problem'), found(tree({'r': who(born='2999')})))


class OneLife(unittest.TestCase):
    def test_died_before_born(self):
        self.assertEqual(found(tree({'r': who('1900', '1890')})), {('died-before-born', ('r',), 'problem')})

    def test_loose_dates_get_the_benefit_of_the_doubt(self):
        for born, died in (('c. 1900', '1897'), ('1900', '1900'), ('after 1850', '1860'), ('2 Jul 1900', '1900')):
            self.assertEqual(found(tree({'r': who(born, died)})), set(), (born, died))

    def test_very_old_age(self):
        self.assertEqual(found(tree({'r': who('1800', '1920')})), {('very-old', ('r',), 'problem')})


class Parents(unittest.TestCase):
    def pair(self, father, mother, child):
        return tree({'r': who(child), 'rf': father, 'rm': mother})

    def test_child_born_before_the_parent_could_have_one(self):
        self.assertIn(('parent-too-young', ('rf', 'r'), 'problem'),
                      found(self.pair(who('1890'), who('1880'), '1900')))

    def test_old_parents(self):
        got = found(self.pair(who('1830'), who('1840'), '1900'))
        self.assertIn(('parent-too-old', ('rf', 'r'), 'problem'), got)
        self.assertIn(('parent-too-old', ('rm', 'r'), 'problem'), got)

    def test_born_after_a_parent_died(self):
        got = found(self.pair(who('1870', '1897'), who('1872', '1899'), '1900'))
        self.assertIn(('born-after-death', ('rf', 'r'), 'problem'), got)
        self.assertIn(('born-after-death', ('rm', 'r'), 'problem'), got)

    def test_father_may_die_just_before_the_birth(self):
        self.assertEqual(found(self.pair(who('1870', '1899'), who('1872'), 'Mar 1900')), set())

    def test_children_listed_under_an_ancestor_get_both_parents(self):
        data = tree({'rf': who('1870'), 'rm': who('1890')}, {'sis': who('1900', under='rf')})
        self.assertIn(('parent-too-young', ('rm', 'sis'), 'problem'), found(data))

    def test_half_siblings_are_not_given_the_other_parent(self):
        data = tree({'rf': who('1870'), 'rm': who('1890')}, {'sis': who('1900', under='rf', half=True)})
        self.assertEqual(found(data), set())

    def test_an_entry_standing_for_several_generations_is_skipped(self):
        data = tree({'r': who('1900')}, {'x': who('1600', under='r'), 'y': who('1700', under='x', gens=2)})
        self.assertNotIn('born-after-death', {r for r, _, _ in found(data)})
        self.assertNotIn(('parent-too-old', ('x', 'y'), 'problem'), found(data))


class Events(unittest.TestCase):
    def test_event_and_entry_give_different_years(self):
        data = tree({'r': who('1900', '1970')},
                    events={'a': {'title': 'R is born', 'when': '1901', 'people': ['r']},
                            'b': {'title': 'R dies', 'when': '2 May 1971', 'people': ['r']}})
        self.assertEqual({r for r, _, _ in found(data)}, {'event-disagrees'})
        self.assertEqual(len(check(data)), 2)

    def test_marriage_too_young_or_after_death(self):
        data = tree({'rf': who('1900'), 'rm': who('1880', '1905')},
                    events={'m': {'title': 'A marries B', 'when': '1910', 'people': ['rf', 'rm']}})
        got = found(data)
        self.assertIn(('married-too-young', ('rf',), 'problem'), got)
        self.assertIn(('married-after-death', ('rm',), 'problem'), got)


class Links(unittest.TestCase):
    def test_pointing_at_something_that_is_not_there(self):
        data = tree({'r': who(rec=['gone'])}, {'k': who(under='nobody')},
                    records={'x': {'title': 't', 'people': ['ghost']}})
        self.assertEqual({r for r, _, _ in found(data)}, {'missing-link'})
        self.assertEqual(len(check(data)), 3)

    def test_name_only_people_carry_nothing_else(self):
        data = tree({'r': who('1990', nameOnly=True)})
        self.assertIn(('private-detail', ('r',), 'problem'), found(data))


class UnsureAndAccepted(unittest.TestCase):
    def test_a_clash_involving_an_unsure_entry_is_only_worth_a_look(self):
        data = tree({'r': who('1900', '1890', sure='unsure')})
        self.assertEqual(found(data), {('died-before-born', ('r',), 'look')})

    def test_a_clash_the_family_keeps_is_left_out(self):
        data = tree({'r': who('1900', '1890')})
        self.assertEqual(found(data, [{'rule': 'died-before-born', 'who': ['r'], 'why': 'kept'}]), set())


class CommandLine(unittest.TestCase):
    def run_tool(self, *args):
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True)

    def write(self, name, text):
        path = os.path.join(self.dir.name, name)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        return path

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_fails_on_a_problem_and_leaves_the_file_alone(self):
        text = json.dumps(tree({'r': who('1900', '1890')}))
        path = self.write('t.json', text)
        done = self.run_tool(path)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn('died-before-born', done.stdout)
        with open(path, encoding='utf-8') as f:
            self.assertEqual(f.read(), text)

    def test_passes_when_only_worth_a_look(self):
        path = self.write('t.json', json.dumps(tree({'r': who('1900', '1890', sure='unsure')})))
        done = self.run_tool(path)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('died-before-born', done.stdout)

    def test_reads_database_exports_one_entry_a_line(self):
        people = self.write('p', 'header\n' + json.dumps({'id': 'r', 'data': who('1900', '1890')}) + '\n')
        done = self.run_tool('people=' + people)
        self.assertEqual(done.returncode, 1, done.stderr)

    def test_an_empty_export_is_an_error_not_a_pass(self):
        done = self.run_tool('people=' + self.write('p', ''))
        self.assertNotIn(done.returncode, (0, 1))

    def test_accepted_file(self):
        path = self.write('t.json', json.dumps(tree({'r': who('1900', '1890')})))
        ok = self.write('ok.json', json.dumps([{'rule': 'died-before-born', 'who': ['r'], 'why': 'kept'}]))
        self.assertEqual(self.run_tool(path, '--accepted', ok).returncode, 0)

    def test_the_sample_family_has_no_problems(self):
        done = self.run_tool(os.path.join(ROOT, 'app', 'family.json'))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == '__main__':
    unittest.main()
