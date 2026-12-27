"""Opens the page in a real browser and tries every view.

    pip install playwright && playwright install chromium
    python3 -m unittest tests.test_page

Without internet, set LIBS to a folder holding d3.min.js and topojson-client.min.js.
"""
import functools, http.server, json, os, threading, unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
LIBS = os.environ.get('LIBS')
SHOTS = os.environ.get('SHOTS')

# a stand-in for the artifact database, so editing can be tried without one
STUB = '''(full=>{const subs=[],st=JSON.parse(JSON.stringify(full));window.__st=st;
const snap=c=>({docs:Object.entries(st[c]||{}).map(([id,d])=>({id,data:()=>d})),empty:!Object.keys(st[c]||{}).length,metadata:{}}),fire=c=>subs.filter(s=>s[0]==c).forEach(s=>s[1](snap(c)));
const doc=p=>{const[c,id]=p.split('/');return{set:async d=>{(st[c]??={})[id]=d;fire(c)},delete:async()=>{delete st[c][id];fire(c)}}};let n=0;
window.claude={use:async k=>k=='db'?{doc,collection:c=>({doc:()=>doc(c+'/new'+n++),onSnapshot:f=>{subs.push([c,f]);setTimeout(()=>f(snap(c)))}})}:null}})'''


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@unittest.skipUnless(sync_playwright, 'playwright is not installed')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=APP))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        cls.srv.server_close()

    def open(self, config=None, stub=None, size=(430, 900), at='', before=None):
        page = self.browser.new_page(viewport={'width': size[0], 'height': size[1]})
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        if LIBS:
            for name in ('d3', 'topojson-client'):
                page.route(f'**/{name}*.min.js', self.lib(name))
            page.route('**/fonts.googleapis.com/**', lambda r: r.abort())
        if config is not None:
            page.route('**/config.json', lambda r: r.fulfill(json=config))
        if before:
            before(page)
        if stub:
            page.add_init_script(STUB + '(' + json.dumps(stub) + ')')
        page.goto(f'http://127.0.0.1:{self.srv.server_port}/index.html{at}')
        page.wait_for_function("/people|empty/.test(document.getElementById('status').textContent)")
        page.wait_for_timeout(300)
        return page

    @staticmethod
    def lib(name):
        return lambda route: route.fulfill(path=os.path.join(LIBS, name + '.min.js'))

    def shot(self, page, name):
        if SHOTS:
            page.screenshot(path=os.path.join(SHOTS, name + '.png'))

    def test_every_view_opens(self):
        for size in ((430, 900), (1280, 800)):
            page = self.open(size=size)
            self.assertIn('Ashgrove', page.title())
            self.assertIn('Ashgrove', page.locator('#fan').text_content())
            self.shot(page, f'fan{size[0]}')
            for name in ('Branches', 'Sideways', '3D', 'Fan'):
                page.get_by_role('button', name=name, exact=True).click()
                page.wait_for_timeout(300)
                self.shot(page, f'{name}{size[0]}')
            for name in ('Records', 'Leads', 'Time', 'Places', 'Story', 'Tree'):
                page.locator('nav button', has_text=name).click()
                page.wait_for_timeout(500)
                self.shot(page, f'{name}{size[0]}')
            self.assertEqual(self.errors, [])
            page.close()

    def test_map_finds_the_places(self):
        page = self.open()
        page.locator('nav button', has_text='Places').click()
        page.wait_for_selector('#map .pin')
        self.assertEqual(page.locator('#mapnote').text_content(), '')

    def test_read_only_has_no_editing(self):
        page = self.open()
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        panel = page.locator('#panel')
        self.assertIn('Clockmaker', panel.text_content())
        self.assertEqual(panel.get_by_role('button', name='Edit', exact=True).count(), 0)
        self.assertNotIn('Add', panel.text_content())
        self.assertFalse(page.locator('#addrec').is_visible())

    def mine(self, checks=None, **k):
        with open(os.path.join(APP, '..', 'sample', 'full.json'), encoding='utf-8') as f:
            full = json.load(f)
        return self.open(config={'title': 'Mine', 'editable': True}, stub={**full, 'checks': checks or {}}, **k)

    @staticmethod
    def check(a, b, x, y):
        return {'--'.join(sorted((a, b))): {'people': [a, b], 'names': {a: x, b: y}, 'on': '2026-01-01'}}

    def test_a_link_can_be_verified_and_undone(self):
        page = self.mine()
        self.assertEqual(page.locator('.vk, .vm, .hv.yes').count(), 0)
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        panel = page.locator('#panel')
        tag = panel.locator('[data-tie="rff--rfff"]')
        self.assertEqual(tag.text_content(), 'Verify')
        self.assertGreaterEqual(tag.bounding_box()['height'], 44)
        tag.click()
        page.wait_for_function("document.querySelector('[data-tie=\"rff--rfff\"]').textContent=='✓ Human verified'")
        saved = page.evaluate('window.__st.checks')
        self.assertEqual(list(saved), ['rff--rfff'])
        self.assertEqual(saved['rff--rfff']['names'], {'rff': 'Walter Ashgrove', 'rfff': 'Herbert Ashgrove'})
        self.assertEqual(page.evaluate('window.__st.people.rfff.sure'), 'confirmed')
        self.assertEqual(page.locator('#fan .vk').count(), 1)
        self.assertEqual(panel.locator('.hv.yes').count(), 1)
        self.shot(page, 'verified')
        tag.click()
        page.wait_for_function("document.querySelector('[data-tie=\"rff--rfff\"]').textContent=='Verify'")
        self.assertEqual(page.evaluate('window.__st.checks'), {})
        self.assertEqual(page.locator('#fan .vk').count(), 0)
        self.assertEqual(self.errors, [])

    def test_verifying_keeps_your_place_in_the_panel(self):
        page = self.mine(size=(375, 600))
        page.locator('#fan [aria-label^="Samuel Ashgrove"]').first.click()
        tag = page.locator('[data-tie="george--rffff"]')
        tag.scroll_into_view_if_needed()
        before = page.locator('#panel').evaluate('p=>p.scrollTop')
        self.assertGreater(before, 0)
        tag.click()
        page.wait_for_selector('.hv.yes')
        self.assertEqual(page.locator('#panel').evaluate('p=>p.scrollTop'), before)

    def test_every_kind_of_link_can_be_verified(self):
        page = self.mine()
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        ties = lambda: set(page.locator('#panel [data-tie]').evaluate_all('x=>x.map(e=>e.dataset.tie)'))
        self.assertEqual(ties(), {'rff--rfff', 'rff--rffm', 'rff--rfm', 'peter--rff', 'rf--rff'})
        page.locator('#panel .li', has_text='Peter Ashgrove').click()
        self.assertEqual(ties(), {'peter--spouse', 'peter--rff', 'peter--rfm', 'peter--tess'})
        page.locator('[data-tie="peter--spouse"]').click()
        page.wait_for_selector('.hv.yes')
        self.assertEqual(page.evaluate("window.__st.checks['peter--spouse'].names.spouse"), 'Helen Marsh')

    def test_links_that_do_not_exist_cannot_be_verified(self):
        page = self.mine()
        # Ernest has no link to the family yet
        page.locator('#fan [aria-label^="Samuel Ashgrove"]').first.click()
        self.assertIn('Ernest', page.locator('#panel').text_content())
        self.assertEqual(page.locator('[data-tie="ernest--rffff"]').count(), 0)
        page.keyboard.press('Escape')
        # Maria is from Nikos's first marriage, so she is only his
        page.evaluate("window.claude.use('db').then(d=>d.doc('people/rmmm').set({name:'Zoe Vourla',sure:'told'}))")
        page.wait_for_selector('#fan [aria-label^="Zoe Vourla"]')
        page.locator('#fan [aria-label^="Zoe Vourla"]').first.click()
        self.assertEqual(page.locator('[data-tie="maria--rmmm"]').count(), 0)
        self.assertEqual(page.locator('[data-tie="rmm--rmmm"]').count(), 1)

    def test_a_changed_name_asks_to_be_checked_again(self):
        page = self.mine(self.check('rff', 'rfff', 'Walter Ashgrove', 'Somebody Else'))
        self.assertEqual(page.locator('#fan .vk').count(), 0)
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        tag = page.locator('[data-tie="rff--rfff"]')
        self.assertEqual(tag.text_content(), 'Check again')
        tag.click()
        page.wait_for_selector('.hv.yes')
        self.assertEqual(page.evaluate("window.__st.checks['rff--rfff'].names.rfff"), 'Herbert Ashgrove')

    def test_ticks_show_in_every_view(self):
        checks = {**self.check('r', 'rf', 'Robin Ashgrove', 'Daniel Ashgrove'), **self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove'),
                  **self.check('peter', 'rff', 'Peter Ashgrove', 'Walter Ashgrove'), **self.check('rffff', 'rfff', 'Samuel Ashgrove', 'Herbert Ashgrove')}
        for size in ((375, 760), (1280, 800)):
            page = self.mine(checks, size=size)
            self.assertEqual(page.locator('#fan .vk').count(), 3)
            self.shot(page, f'vfan{size[0]}')
            for name, marks in (('Branches', '#kinl .vm'), ('Sideways', '#sd .vm'), ('3D', None)):
                page.get_by_role('button', name=name, exact=True).click()
                page.wait_for_timeout(500)
                if marks:
                    self.assertGreaterEqual(page.locator(marks).count(), 2, name)
                self.shot(page, f'v{name}{size[0]}')
            self.assertEqual(self.errors, [])
            page.close()

    def test_verified_links_in_groups_and_paths(self):
        page = self.mine(self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove'))
        page.locator('#grp').click()
        self.assertIn('Human verified1', page.locator('#panel').text_content())
        self.shot(page, 'vgroups')
        page.keyboard.press('Escape')
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        page.get_by_role('button', name='Path to Robin').click()
        self.assertIn('1 of 2 links human verified', page.locator('#panel').text_content())
        self.assertEqual(page.locator('.steps .vm').count(), 1)
        self.shot(page, 'vpath')

    def test_a_read_only_page_has_no_verify_buttons(self):
        page = self.open()
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        self.assertEqual(page.locator('.hv').count(), 0)
        self.assertFalse(page.locator('#vt').is_visible())
        page.locator('#grp').click()
        self.assertNotIn('verified', page.locator('#panel').text_content())

    def test_one_switch_hides_and_shows_every_tick(self):
        page = self.mine(self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove'))
        switch = page.locator('#vt')
        self.assertEqual(switch.get_attribute('aria-pressed'), 'true')
        self.assertTrue(page.locator('#fan .vk').is_visible())
        self.shot(page, 'switchon')
        switch.click()
        self.shot(page, 'switchoff')
        self.assertEqual(switch.get_attribute('aria-pressed'), 'false')
        self.assertFalse(page.locator('#fan .vk').is_visible())
        for name, marks in (('Branches', '#kinl .vm'), ('Sideways', '#sd .vm')):
            page.get_by_role('button', name=name, exact=True).click()
            page.wait_for_timeout(400)
            self.assertEqual(page.locator(marks + ':visible').count(), 0, name)
            self.assertTrue(switch.is_visible(), name)
            self.shot(page, 'switch' + name)
        page.get_by_role('button', name='3D', exact=True).click()
        page.wait_for_timeout(300)
        self.shot(page, 'switch3D')
        page.get_by_role('button', name='Fan', exact=True).click()
        page.locator('#grp').click()
        self.assertNotIn('verified', page.locator('#panel').text_content())
        page.keyboard.press('Escape')
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        self.assertEqual(page.locator('#panel .hv:visible').count(), 0)
        page.get_by_role('button', name='Path to Robin').click()
        self.assertNotIn('human verified', page.locator('#panel').inner_text())
        page.keyboard.press('Escape')
        self.assertEqual(len(page.evaluate('window.__st.checks')), 1)
        page.reload()
        page.wait_for_selector('#fan .vk', state='attached')
        self.assertEqual(switch.get_attribute('aria-pressed'), 'false')
        self.assertFalse(page.locator('#fan .vk').is_visible())
        switch.click()
        self.assertTrue(page.locator('#fan .vk').is_visible())
        self.assertEqual(self.errors, [])

    def test_switching_off_leaves_a_verified_group(self):
        page = self.mine(self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove'))
        page.locator('#grp').click()
        page.locator('#panel .g', has_text='Not verified yet').click()
        self.assertTrue(page.locator('#chip').is_visible())
        page.locator('#vt').click()
        self.assertFalse(page.locator('#chip').is_visible())

    def test_a_read_only_page_shows_ticks_but_no_buttons(self):
        with open(os.path.join(APP, 'family.json'), encoding='utf-8') as f:
            shared = json.load(f)
        shared['checks'] = self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove')
        page = self.open(config={'title': 'Shared'}, before=lambda p: p.route('**/family.json', lambda r: r.fulfill(json=shared)))
        self.assertEqual(page.locator('#fan .vk').count(), 1)
        page.locator('#fan [aria-label^="Walter Ashgrove"]').first.click()
        self.assertEqual(page.locator('#panel .hv').all_text_contents(), ['✓ Human verified'])
        self.assertEqual(page.locator('#panel button.hv').count(), 0)
        self.assertTrue(page.locator('#vt').is_visible())
        page.locator('#grp').click()
        self.assertIn('Human verified1', page.locator('#panel').text_content())
        self.assertNotIn('Not verified yet', page.locator('#panel').text_content())
        self.shot(page, 'sharedgroups')

    def test_countries_colour_the_fan(self):
        page = self.open(size=(1280, 800))
        page.locator('#ct').click()
        fill = lambda name: page.locator(f'#fan [aria-label^="{name}"] path.s').first.get_attribute('fill')
        said = lambda name: page.locator(f'#fan [aria-label^="{name}"]').first.get_attribute('aria-label')
        self.assertEqual(fill('Walter Ashgrove'), 'var(--c0)')  # born and died in Australia, the commonest
        self.assertEqual(fill('Pietro Moretti'), 'var(--c1)')
        # Samuel was born in England and died in Australia, so England is on the outside
        self.assertEqual(page.evaluate("u=>[...document.querySelector(u.slice(4,-1)).children].map(s=>s.style.stopColor)", fill('Samuel Ashgrove')), ['var(--c0)', 'var(--c2)'])
        self.assertIn('born in England, died in Australia', said('Samuel Ashgrove'))
        self.assertEqual(fill('Daniel Ashgrove'), 'var(--line)')
        self.assertIn('countries not known', said('Daniel Ashgrove'))
        key = page.locator('#status').text_content()
        for word in ('Australia', 'England', 'Italy', 'Outside: born. Inside: died', 'Not certain yet'):
            self.assertIn(word, key)
        page.locator('#ct').click()
        self.assertNotIn('var(--c0)', fill('Walter Ashgrove'))
        self.assertEqual(self.errors, [])

    def test_countries_show_in_every_view(self):
        for size in ((375, 760), (1280, 800)):
            page = self.open(size=size)
            page.locator('#ct').click()
            self.shot(page, f'cfan{size[0]}')
            page.get_by_role('button', name='Branches', exact=True).click()
            self.assertEqual(page.locator('[data-k="george"] .cs').get_attribute('aria-label'), 'born in Australia, died in Belgium')
            page.get_by_role('button', name='Sideways', exact=True).click()
            page.locator('#sda').click()
            self.assertGreater(page.locator('#sd .c.x').count(), 3)
            self.assertIn('Right: born. Left: died', page.locator('#ctl').text_content())
            page.locator('#ct').click()
            page.locator('#ct').click()
            page.get_by_role('button', name='Fan', exact=True).click()
            self.assertIn('Outside: born. Inside: died', page.locator('#status').text_content())
            page.get_by_role('button', name='3D', exact=True).click()
            page.wait_for_timeout(300)
            self.assertEqual(page.locator('#ctb').evaluate('d=>d.open'), size[0] > 600)
            self.assertEqual(self.errors, [])
            page.close()

    def test_only_the_known_half_is_coloured(self):
        people = {'r': {'name': 'Robin'}, 'rf': {'name': 'Prf', 'birthPlace': 'Leeds, England'}, 'rm': {'name': 'Prm', 'deathPlace': 'Leeds, England'},
                  'rff': {'name': 'Prff', 'birthPlace': 'York, England', 'deathPlace': 'York, England'}}
        page = self.open(config={'title': 'Plain', 'editable': True}, stub={'people': people})
        page.locator('#ct').click()
        # stops run from the inside (death) to the outside (birth)
        stops = lambda k: page.evaluate("u=>[...document.querySelector(u.slice(4,-1)).children].map(s=>s.style.stopColor)", page.locator(f'#fan [aria-label^="P{k},"] path.s').first.get_attribute('fill'))
        self.assertEqual(stops('rf'), ['var(--line)', 'var(--c0)'])
        self.assertEqual(stops('rm'), ['var(--c0)', 'var(--line)'])
        self.assertEqual(page.locator('#fan [aria-label^="Prff,"] path.s').first.get_attribute('fill'), 'var(--c0)')
        self.assertNotIn('Paler', page.locator('#status').text_content())
        self.assertEqual(page.locator('#ov').count(), 0)
        self.assertEqual(self.errors, [])

    def test_countries_are_read_from_places(self):
        places = {'rf': ('Leeds, Yorkshire, England', 'Kew, Victoria'), 'rm': ('Victoria, British Columbia, Canada', ''), 'rff': ('Perth, Scotland', 'Boston, USA'),
                  'rfm': ('the old farm', ''), 'rmf': ('Kew, Melbourne, Australia', 'Hobart, Tas.'), 'rmm': ('', 'Izmir, Turkey')}
        people = {'r': {'name': 'Robin'}, **{k: {'name': 'P' + k, 'birthPlace': b, 'deathPlace': d} for k, (b, d) in places.items()}}
        page = self.open(config={'title': 'Plain', 'editable': True}, stub={'people': people})
        page.locator('#ct').click()
        said = {k: page.locator(f'#fan [aria-label^="P{k},"]').first.get_attribute('aria-label') for k in places}
        for k, words in {'rf': 'born in England, died in Australia', 'rm': 'born in Canada', 'rff': 'born in Scotland, died in United States', 'rfm': 'countries not known',
                         'rmf': 'born in Australia, died in Australia', 'rmm': 'birthplace not known, died in Turkey'}.items():
            self.assertTrue(said[k].endswith(words), said[k])
        self.assertEqual(self.errors, [])

    def test_probable_birth_countries_are_dotted(self):
        page = self.open(size=(1280, 800))
        page.locator('#ct').click()
        hannah = page.locator('#fan [aria-label^="Hannah Pellow"]')
        self.assertIn('probably born in England, died in Australia', hannah.get_attribute('aria-label'))
        self.assertEqual(hannah.locator('path.dots').count(), 1)
        self.assertEqual(page.locator('#fan path.dots').count(), 1)
        self.assertIn('Dots: probably born there', page.locator('#status').text_content())
        self.shot(page, 'dots')
        page.get_by_role('button', name='Branches', exact=True).click()
        page.locator('#fams').select_option(page.locator('#fams option', has_text='Moretti').first.get_attribute('value'))
        self.assertEqual(page.locator('[data-k="marco"] .cs').get_attribute('aria-label'), 'probably born in Italy')
        page.locator('[data-k="marco"]').first.click()
        self.assertIn('1925, probably in Italy', page.locator('#panel').text_content())
        self.assertEqual(self.errors, [])

    def test_probable_births_never_beat_records_or_show_for_living_people(self):
        people = {'r': {'name': 'Robin'}, 'rf': {'name': 'Prf', 'birthLikely': 'China', 'birthPlace': 'Leeds, England'},
                  'rm': {'name': 'Prm', 'birthLikely': 'China', 'nameOnly': True}, 'rmf': {'name': 'Prmf', 'birthLikely': 'China'}, 'rmm': {'name': 'Prmm', 'birthLikely': 'China'}}
        page = self.open(config={'title': 'Plain', 'editable': True}, stub={'people': people})
        page.locator('#ct').click()
        said = lambda k: page.locator(f'#fan [aria-label^="P{k},"]').first.get_attribute('aria-label')
        self.assertTrue(said('rf').endswith('born in England') and 'probably' not in said('rf'))
        self.assertTrue(said('rm').endswith('countries not known'))
        self.assertTrue(said('rmf').endswith('probably born in China'))
        # England has the only recorded place, so it keeps the first colour
        fill = page.locator('#fan [aria-label^="Prf,"] path.s').first.get_attribute('fill')
        self.assertEqual(page.evaluate("u=>[...document.querySelector(u.slice(4,-1)).children].map(s=>s.style.stopColor)", fill), ['var(--line)', 'var(--c0)'])
        self.assertEqual(self.errors, [])

    def test_no_places_hides_countries(self):
        page = self.open(config={'editable': True}, stub={'people': {'r': {'name': 'Robin Ashgrove'}}})
        self.assertFalse(page.locator('#ct').is_visible())

    def leads(self, records, **config):
        """Open the Leads page on a tree holding just these records."""
        page = self.open(config={'editable': True, **config}, stub={'people': {'r': {'name': 'Robin Ashgrove'}}, 'records': records})
        page.locator('nav button', has_text='Leads').click()
        return page

    def test_leads_are_sorted_into_groups(self):
        page = self.open()
        page.locator('nav button', has_text='Leads').click()
        self.assertEqual(page.locator('#ldn').text_content(), '5 questions on file.')
        titles = lambda part: page.locator(f'#{part} .q b').all_text_contents()
        self.assertEqual(titles('ltop'), ['Is Josiah Samuel’s father?', 'Where was Hannah Trewin born?'])
        self.assertEqual(titles('lneed'), ['Ask Peter if he knows the three on the left', 'Ask Tess to scan the back of the photo',
                                           'Order Hannah and William’s marriage certificate'])
        self.assertEqual(page.locator('#lneed h3').all_text_contents(), ['To ask', 'To order'])
        self.assertEqual(titles('ldead'), ['Did Samuel sail on the Halcyon?'])
        self.assertEqual(page.locator('#ldead .tag').all_text_contents(), ['Someone else'])
        self.assertEqual(titles('lrest'), ['Who was Nikos’s first wife?'])
        self.assertEqual(page.locator('#ldj button').all_text_contents(), ['Most promising2', 'Needs a person3', 'Dead ends1', 'Still open1'])
        self.assertEqual(self.errors, [])

    def test_a_lead_opens_with_what_it_needs(self):
        page = self.open()
        page.locator('nav button', has_text='Leads').click()
        page.locator('#lneed .q', has_text='Ask Tess').click()
        panel = page.locator('#panel').text_content()
        self.assertIn('Who is in the orchard photo?', panel)
        self.assertIn('What it needs', panel)
        self.assertIn('Ask Peter', panel)

    def test_jump_buttons_scroll_to_their_group(self):
        page = self.open(size=(430, 500))
        page.locator('nav button', has_text='Leads').click()
        page.locator('#ldj button', has_text='Dead ends').click()
        page.wait_for_function("document.getElementById('ldead').getBoundingClientRect().top<200")

    def test_leads_are_not_listed_as_records(self):
        page = self.open()
        page.locator('nav button', has_text='Records').click()
        self.assertIn('Carlo’s passenger card', page.locator('#docs').text_content())
        self.assertNotIn('Josiah', page.locator('#docs').text_content())

    def test_plain_leads_need_no_sorting_fields(self):
        page = self.leads({'b': {'status': 'lead', 'title': 'Second', 'order': 2}, 'a': {'status': 'lead', 'title': 'First', 'order': 1}})
        self.assertEqual(page.locator('#leads h2').all_text_contents(), ['Open questions'])
        self.assertEqual(page.locator('#leads .q b').all_text_contents(), ['First', 'Second'])
        self.assertEqual(page.locator('#ldj button').count(), 0)
        self.assertEqual(self.errors, [])

    def test_no_leads(self):
        page = self.leads({})
        self.assertEqual(page.locator('#ldn').text_content(), 'No open questions.')
        self.assertEqual(page.locator('#leads section').count(), 0)

    def test_leads_stay_hidden_on_a_read_only_page(self):
        # the sample data holds leads, so this checks the page hides them wherever they could turn up
        page = self.open(config={'title': 'Shared'}, at='#leads')
        self.assertFalse(page.locator('nav button', has_text='Leads').is_visible())
        self.assertTrue(page.locator('#v-tree').is_visible())
        page.evaluate("location.hash='leads'")
        page.wait_for_timeout(200)
        self.assertFalse(page.locator('#v-leads').is_visible())
        self.assertNotIn('Josiah', page.locator('#leads').text_content())
        page.locator('#find').click()
        page.locator('#panel input').fill('Halcyon')
        self.assertIn('Nothing matches', page.locator('#panel').text_content())
        page.keyboard.press('Escape')
        page.locator('nav button', has_text='Tree').click()
        page.locator('#fan [aria-label^="Samuel Ashgrove"]').first.click()
        self.assertIn('apple trees', page.locator('#panel').text_content())
        self.assertNotIn('Halcyon', page.locator('#panel').text_content())
        self.assertEqual(self.errors, [])

    def test_an_editable_page_shows_leads_without_the_setting(self):
        page = self.leads({'a': {'status': 'lead', 'title': 'First'}})
        self.assertTrue(page.locator('nav button', has_text='Leads').is_visible())
        self.assertEqual(page.locator('#ldn').text_content(), '1 question on file.')

    def test_menu_fits_a_small_phone(self):
        for width in (320, 375, 430):
            page = self.open(size=(width, 700))
            self.assertTrue(page.evaluate("(n=>n.scrollWidth<=n.clientWidth)(document.querySelector('nav'))"), width)
            page.close()

    def test_editing_saves(self):
        with open(os.path.join(APP, '..', 'sample', 'full.json'), encoding='utf-8') as f:
            full = json.load(f)
        page = self.open(config={'title': 'Mine', 'editable': True, 'badge': 'Private'}, stub=full)
        self.assertEqual(page.locator('#badge').text_content(), 'Private')
        page.locator('#fan [aria-label^="Eleni"]').first.click()
        self.assertIn('walnut', page.locator('#panel').text_content())
        page.locator('#panel').get_by_role('button', name='Edit', exact=True).click()
        page.locator('#f-work').fill('Baker')
        page.locator('#panel button[type=submit]').click()
        page.wait_for_function("window.__st.people.rmm.work=='Baker'")
        page.wait_for_timeout(200)
        self.assertIn('Baker', page.locator('#panel').text_content())
        self.assertEqual(self.errors, [])

    def test_close_button_stays_in_view(self):
        for size in ((390, 700), (1280, 420)):
            page = self.open(size=size)
            page.locator('#fan [aria-label^="Eleni"]').first.click()
            panel, x = page.locator('#panel'), page.locator('#panel .x')
            # a long entry with a photo, so there is plenty to scroll
            panel.evaluate("""p=>{const i=document.createElement('img');i.style.cssText='height:900px;background:#456';p.append(i)}""")
            before = x.bounding_box()
            self.assertLess(before['y'] - panel.bounding_box()['y'], 20)
            self.shot(page, f'close-top{size[0]}')
            self.assertGreater(panel.evaluate('p=>(p.scrollTop=700,p.scrollTop)'), 300)
            page.wait_for_timeout(100)
            self.shot(page, f'close-scrolled{size[0]}')
            after = x.bounding_box()
            self.assertAlmostEqual(after['x'], before['x'], delta=1)
            self.assertAlmostEqual(after['y'], before['y'], delta=1)
            x.click()
            self.assertTrue(panel.is_hidden())
            self.assertEqual(self.errors, [])
            page.close()

    def test_an_empty_tree_can_be_started(self):
        page = self.open(config={'editable': True}, stub={'people': {}})
        page.get_by_role('button', name='Start with yourself').click()
        page.locator('#f-name').fill('Someone New')
        page.locator('#panel button[type=submit]').click()
        page.wait_for_function("window.__st.people.r?.name=='Someone New'")
        self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
