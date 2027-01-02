"""Opens the page in a real browser and tries every view.

    pip install playwright && playwright install chromium
    python3 -m unittest tests.test_page

Without internet, set LIBS to a folder holding d3.min.js and topojson-client.min.js.
"""
import functools, http.server, itertools, json, os, re, threading, unittest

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

    def test_3d(self):
        page = self.open(size=(1280, 800))
        page.emulate_media(reduced_motion='reduce')
        # 3D starts coloured by country, and leaves the other views as they were
        self.assertEqual(page.locator('#ct').get_attribute('data-mode'), '0')
        page.get_by_role('button', name='3D', exact=True).click()
        self.assertEqual(page.locator('#ct').get_attribute('data-mode'), '1')
        page.get_by_role('slider', name='Year').fill('1900')
        self.assertRegex(page.locator('#t3n').text_content(), r'about \d+ alive')
        page.get_by_role('button', name='From above').click()
        self.assertEqual(page.locator('#t3a').get_attribute('aria-pressed'), 'true')
        page.get_by_role('button', name='Fit the whole tree').click()
        self.assertEqual(page.locator('#t3a').get_attribute('aria-pressed'), 'false')
        # find someone by tapping across the picture
        page.get_by_role('slider', name='Year').press('End')
        page.wait_for_timeout(1500)
        for y, x in itertools.product((300, 420, 500), range(200, 900, 16)):
            page.mouse.click(x, y)
            if page.locator('#panel').is_visible():
                break
        self.assertTrue(page.locator('#panel h2').text_content())
        page.wait_for_timeout(300)
        page.get_by_role('button', name='Close').click()
        page.get_by_role('button', name='Fan', exact=True).click()
        self.assertFalse(page.locator('#t3').is_visible())
        self.assertEqual(page.locator('#ct').get_attribute('data-mode'), '0')
        self.assertEqual(self.errors, [])

    def rings(self, page):
        page.emulate_media(reduced_motion='reduce')
        page.get_by_role('button', name='Rings', exact=True).click()
        page.wait_for_selector('#rg .nd')
        return page.evaluate('''()=>Object.fromEntries([...document.querySelectorAll('#rg .nd')].map(e=>{const m=e.getAttribute('transform').match(/translate\\(([^,]+),([^)]+)/);return[e.dataset.k,Math.hypot(m[1],m[2])]}))''')

    def test_rings_put_earlier_births_further_out(self):
        page = self.open(size=(1280, 800))
        out = self.rings(page)
        with open(os.path.join(APP, 'family.json'), encoding='utf-8') as f:
            people = json.load(f)['people']
        self.assertEqual(set(out), set(people) - {'r'})
        born = {k: int(re.search(r'\d{4}', p['born'])[0]) for k, p in people.items() if k != 'r' and re.search(r'\d{4}', p.get('born') or '')}
        self.assertGreater(len(born), 5)
        for a, b in itertools.combinations(born, 2):
            if born[a] < born[b]:
                self.assertGreater(out[a], out[b], (a, b))
        self.shot(page, 'rings')
        self.assertEqual(self.errors, [])

    def test_rings_show_what_is_not_known(self):
        def family(page):
            page.route('**/family.json', lambda r: r.fulfill(json={'people': {
                'r': {'name': 'Ann Ash'}, 'rf': {'name': 'Bob Ash', 'born': '1950', 'died': '2001', 'sure': 'confirmed'},
                'rm': {'name': 'Cat Ash', 'nameOnly': True}, 'rff': {'name': 'Dan Ash', 'died': '1990', 'sure': 'unsure'},
                'rfm': {'name': 'Eve Ash', 'born': 'c. 1920', 'died': '1999'}}}))
        page = self.open(size=(1280, 800), before=family)
        self.rings(page)
        ring = lambda k: page.locator(f'#rg .nd[data-k={k}]')
        self.assertIn('birth year not recorded, placed near', ring('rff').get_attribute('aria-label'))
        self.assertIn('not certain yet', ring('rff').get_attribute('aria-label'))
        self.assertIn('born c. 1920', ring('rfm').get_attribute('aria-label'))
        self.assertEqual(page.locator('#rg .ed.un').count(), 1)
        self.assertEqual(ring('rff').locator('.h').count(), 1)
        self.assertEqual(ring('rf').locator('.h').count(), 0)
        self.assertIn('1920?', page.locator('#rg .rt').text_content())
        # nobody living is given a year, even a guessed one
        self.assertNotRegex(ring('rm').get_attribute('aria-label'), r'\d{4}')
        self.assertIn('1 of 4 have no birth year', page.locator('#sdh').text_content())
        ring('rff').press('Enter')
        self.assertIn('No birth year is recorded', page.locator('#panel').text_content())
        self.assertEqual(page.locator('#rg .ed.on').count(), 2)
        page.keyboard.press('Escape')
        self.assertEqual(page.locator('#rg .ed.on').count(), 0)
        ring('rm').press('Enter')
        self.assertNotRegex(page.locator('#panel').text_content(), r'\d{4}')
        self.assertEqual(self.errors, [])

    def test_names_stay_the_same_while_moving_the_rings(self):
        page = self.open(size=(1280, 800))
        page.emulate_media(reduced_motion='reduce')
        self.rings(page)
        names = lambda: page.evaluate("[...document.querySelectorAll('#rg text.n')].filter(t => t.checkVisibility({visibilityProperty: true})).map(t => t.textContent).sort()")
        # opening someone fades the other names and leaves them where they are
        before = names()
        page.locator('#rg .nd').last.press('Enter')
        page.wait_for_timeout(200)
        self.assertGreaterEqual(set(names()), set(before))
        page.keyboard.press('Escape')
        self.assertEqual(names(), before)
        for _ in range(3):
            before = names()
            self.assertTrue(before)
            for dx, dy in ((160, 90), (-420, 30), (200, -260), (0, -300)):
                page.mouse.move(700, 450)
                page.mouse.down()
                page.mouse.move(700 + dx, 450 + dy, steps=6)
                page.mouse.up()
                page.wait_for_timeout(200)
                self.assertEqual(names(), before)
            page.locator('#zi').click()
            page.wait_for_timeout(500)
        self.assertEqual(self.errors, [])

    def test_names_stay_the_same_while_turning_3d(self):
        page = self.open(size=(1280, 800))
        page.emulate_media(reduced_motion='reduce')
        # keep a note of the words written in the latest picture
        page.evaluate("""() => {const p = CanvasRenderingContext2D.prototype, fill = p.fillText, wipe = p.clearRect; window.words = [];
          p.clearRect = function (...a) {if (this.canvas.id == 'o3') words = []; return wipe.apply(this, a)};
          p.fillText = function (t, ...a) {if (this.canvas.id == 'o3' && isNaN(t)) words.push(t); return fill.call(this, t, ...a)}}""")
        page.get_by_role('button', name='3D', exact=True).click()
        page.get_by_role('slider', name='Year').press('End')
        page.wait_for_timeout(800)
        # stop the slow turn it opens with
        page.mouse.move(500, 400)
        page.mouse.down()
        page.mouse.move(520, 400, steps=3)
        names = lambda: page.evaluate('[...words].sort()')
        page.wait_for_timeout(300)
        before = names()
        self.assertGreater(len(before), 3)
        # round, and tipped over until it is seen from above
        for x in range(560, 1100, 60):
            page.mouse.move(x, 400 + (x - 560) // 2, steps=2)
            page.wait_for_timeout(100)
            self.assertEqual(names(), before)
        page.mouse.up()
        self.assertEqual(self.errors, [])

    def test_rings_work_with_the_other_buttons(self):
        for size in ((320, 640), (1280, 800)):
            page = self.open(size=size)
            before = self.rings(page)
            self.assertLessEqual(page.locator('#tv').evaluate('b=>b.getBoundingClientRect().right'), size[0])
            for _ in range(4):
                page.locator('#ct').click()
            for button in ('#zi', '#zi', '#zo', '#zf'):
                page.locator(button).click()
                page.wait_for_timeout(300)
            # a tap near a dot opens that person
            box = page.locator('#rg .nd[data-k=rf] .b').bounding_box()
            page.mouse.click(box['x'] + box['width'] / 2 + 8, box['y'] + box['height'] / 2)
            self.assertTrue(page.locator('#panel h2').text_content())
            page.locator('#panel button', has_text='Centre').first.click()
            page.wait_for_timeout(200)
            self.assertLess(page.locator('#rg .nd').count(), len(before))
            page.locator('#fchip').click()
            page.wait_for_timeout(200)
            self.assertEqual(page.locator('#rg .nd').count(), len(before))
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

    def mine(self, checks=None, links=None, **k):
        with open(os.path.join(APP, '..', 'sample', 'full.json'), encoding='utf-8') as f:
            full = json.load(f)
        return self.open(config={'title': 'Mine', 'editable': True}, stub={**full, 'checks': checks or {}, 'links': links or {}}, **k)

    @staticmethod
    def check(a, b, x, y):
        return {'--'.join(sorted((a, b))): {'people': [a, b], 'names': {a: x, b: y}, 'on': '2026-01-01'}}

    def open_person(self, page, name):
        page.locator(f'#fan [aria-label^="{name}"]').first.click()
        return page.locator('#panel')

    def test_an_entry_can_be_verified_and_undone(self):
        page = self.mine(size=(375, 760))
        panel = self.open_person(page, 'Walter Ashgrove')
        button = panel.locator('[data-hv="rff"]')
        self.assertEqual(button.text_content(), 'Mark human verified')
        self.assertGreaterEqual(button.bounding_box()['height'], 44)
        self.assertEqual(panel.locator('.tag.hv').count(), 0)
        button.click()
        page.wait_for_selector('#panel .tag.hv')
        saved = page.evaluate('window.__st.checks')
        self.assertEqual((saved['rff']['person'], saved['rff']['name']), ('rff', 'Walter Ashgrove'))
        self.assertEqual(panel.locator('.tags .tag').all_text_contents(), ['Confirmed by a record', '✓ Human verified'])
        self.assertEqual(panel.locator('[data-hv="rff"]').text_content(), 'Undo')
        self.shot(page, 'verified')
        panel.locator('[data-hv="rff"]').click()
        page.wait_for_function("!document.querySelector('#panel .tag.hv')")
        self.assertEqual(page.evaluate('window.__st.checks'), {})
        self.assertEqual(self.errors, [])

    def test_the_evidence_for_a_parent_shows_under_their_name(self):
        same = {'grade': 'moderate', 'why': 'A baptism fits his age.', 'settle': 'A will naming Walter'}
        links = {'grades': {'rff': {'grade': 'strong', 'why': 'His birth record names them.'}, 'rfff': same, 'rffm': same, 'rfm': {'grade': 'nonsense'}}}
        page = self.mine(links=links, size=(375, 760))
        panel = self.open_person(page, 'Walter Ashgrove')
        self.assertEqual(panel.locator('.proof summary').all_text_contents(), ['Evidence for both: moderate'])
        self.assertFalse(panel.get_by_text('A baptism fits his age.').is_visible())
        self.assertGreaterEqual(panel.locator('.proof summary').bounding_box()['height'], 44)
        panel.locator('.proof summary').click()
        self.assertTrue(panel.get_by_text('A baptism fits his age.').is_visible())
        self.assertIn('What would settle it: A will naming Walter', panel.locator('.proof').text_content())
        self.shot(page, 'evidence')
        panel.locator('.li', has_text='Daniel Ashgrove').first.click()
        self.assertEqual(panel.locator('.proof summary').all_text_contents(), ['Evidence: strong'])
        self.assertEqual(self.errors, [])

    def test_a_relative_can_be_verified(self):
        page = self.mine()
        panel = self.open_person(page, 'Walter Ashgrove')
        panel.locator('.li', has_text='Peter Ashgrove').click()
        panel.locator('[data-hv="peter"]').click()
        page.wait_for_selector('#panel .tag.hv')
        self.assertEqual(page.evaluate('window.__st.checks.peter.name'), 'Peter Ashgrove')

    def test_a_changed_name_asks_to_be_checked_again(self):
        page = self.mine({'rff': {'person': 'rff', 'name': 'Somebody Else'}})
        panel = self.open_person(page, 'Walter Ashgrove')
        self.assertEqual(panel.locator('[data-hv="rff"]').text_content(), 'Check again')
        self.assertEqual(panel.locator('.tag.hv').count(), 0)
        panel.locator('[data-hv="rff"]').click()
        page.wait_for_selector('#panel .tag.hv')

    def test_older_link_ticks_show_on_the_entry(self):
        checks = {**self.check('r', 'rf', 'Robin Ashgrove', 'Daniel Ashgrove'), **self.check('rf', 'rff', 'Daniel Ashgrove', 'Walter Ashgrove'),
                  **self.check('rf', 'rfm', 'Daniel Ashgrove', 'Edith Ashgrove'), **self.check('rf', 'rm', 'Daniel Ashgrove', 'Sofia Ashgrove')}
        with open(os.path.join(APP, '..', 'sample', 'full.json'), encoding='utf-8') as f:
            people = json.load(f)['people']
        for c in checks.values():
            c['names'] = {k: people[k]['name'] for k in c['people']}
        page = self.mine(checks)
        page.locator('#grp').click()
        self.assertIn('Human verified4', page.locator('#panel').text_content())
        self.shot(page, 'vgroups')
        page.keyboard.press('Escape')
        panel = self.open_person(page, 'Walter Ashgrove')
        panel.locator('[data-hv="rff"]').click()
        page.wait_for_function("!document.querySelector('#panel .tag.hv')")
        self.assertEqual(page.evaluate('window.__st.checks.rff'), {'person': 'rff', 'off': True})
        panel.locator('[data-hv="rff"]').click()
        page.wait_for_selector('#panel .tag.hv')
        self.assertEqual(self.errors, [])

    def test_nothing_is_marked_on_the_tree_itself(self):
        page = self.mine({'rff': {'person': 'rff', 'name': 'Walter Ashgrove'}})
        self.assertEqual(page.locator('#vt, .vk, .vm, [data-tie]').count(), 0)

    def test_a_read_only_page_shows_the_tag_but_no_buttons(self):
        with open(os.path.join(APP, 'family.json'), encoding='utf-8') as f:
            shared = json.load(f)
        shared['checks'] = {'rff': {'person': 'rff', 'name': 'Walter Ashgrove'}}
        page = self.open(config={'title': 'Shared'}, before=lambda p: p.route('**/family.json', lambda r: r.fulfill(json=shared)))
        panel = self.open_person(page, 'Walter Ashgrove')
        self.assertEqual(panel.locator('.tag.hv').count(), 1)
        self.assertEqual(panel.locator('[data-hv]').count(), 0)
        page.keyboard.press('Escape')
        page.locator('#grp').click()
        self.assertIn('Human verified1', panel.text_content())
        self.assertNotIn('Not verified yet', panel.text_content())

    def test_a_read_only_page_without_tags_says_nothing(self):
        page = self.open()
        panel = self.open_person(page, 'Walter Ashgrove')
        self.assertNotIn('verified', panel.text_content())
        page.keyboard.press('Escape')
        page.locator('#grp').click()
        self.assertNotIn('verified', panel.text_content())

    def test_countries_colour_the_fan(self):
        page = self.open(size=(1280, 800))
        page.locator('#ct').click()
        fill = lambda name: page.locator(f'#fan [aria-label^="{name}"] path.s').first.get_attribute('fill')
        said = lambda name: page.locator(f'#fan [aria-label^="{name}"]').first.get_attribute('aria-label')
        self.assertEqual(fill('Walter Ashgrove'), 'var(--k-au)')  # born and died in Australia
        self.assertEqual(fill('Pietro Moretti'), 'var(--k-it)')
        # Samuel was born in England and died in Australia, so England is on the outside
        self.assertEqual(page.evaluate("u=>[...document.querySelector(u.slice(4,-1)).children].map(s=>s.style.stopColor)", fill('Samuel Ashgrove')), ['var(--k-au)', 'var(--k-en)'])
        self.assertIn('born in England, died in Australia', said('Samuel Ashgrove'))
        self.assertEqual(fill('Daniel Ashgrove'), 'var(--line)')
        self.assertIn('countries not known', said('Daniel Ashgrove'))
        key = page.locator('#status').text_content()
        for word in ('Australia', 'England', 'Italy', 'Outside: born. Inside: died', 'Not certain yet'):
            self.assertIn(word, key)
        for _ in range(3):  # lived-in, states, then off again
            page.locator('#ct').click()
        self.assertNotIn('var(--k-au)', fill('Walter Ashgrove'))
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
            for _ in range(4):  # once round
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
        self.assertEqual(stops('rf'), ['var(--line)', 'var(--k-en)'])
        self.assertEqual(stops('rm'), ['var(--k-en)', 'var(--line)'])
        self.assertEqual(page.locator('#fan [aria-label^="Prff,"] path.s').first.get_attribute('fill'), 'var(--k-en)')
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
        # the recorded birthplace wins, in England's colour
        fill = page.locator('#fan [aria-label^="Prf,"] path.s').first.get_attribute('fill')
        self.assertEqual(page.evaluate("u=>[...document.querySelector(u.slice(4,-1)).children].map(s=>s.style.stopColor)", fill), ['var(--line)', 'var(--k-en)'])
        self.assertEqual(self.errors, [])

    def test_probable_deaths_are_dotted_on_the_inner_half(self):
        people = {'r': {'name': 'Robin'}, 'rf': {'name': 'Prf', 'birthPlace': 'Leeds, England', 'deathLikely': 'England'},
                  'rm': {'name': 'Prm', 'birthLikely': 'China', 'deathLikely': 'China'}, 'rff': {'name': 'Prff', 'deathPlace': 'York, England', 'deathLikely': 'China'},
                  'rfm': {'name': 'Prfm', 'deathLikely': 'China', 'nameOnly': True}}
        page = self.open(config={'title': 'Plain', 'editable': True}, stub={'people': people})
        page.locator('#ct').click()
        cell = lambda k: page.locator(f'#fan [aria-label^="P{k},"]')
        self.assertIn('born in England, probably died in England', cell('rf').first.get_attribute('aria-label'))
        self.assertEqual(cell('rf').locator('path.dots').count(), 1)
        self.assertIn('probably born in China, probably died in China', cell('rm').first.get_attribute('aria-label'))
        self.assertTrue(cell('rff').first.get_attribute('aria-label').endswith('died in England') and 'probably' not in cell('rff').first.get_attribute('aria-label'))
        self.assertTrue(cell('rfm').first.get_attribute('aria-label').endswith('countries not known'))
        self.assertIn('Dots: probably, not recorded', page.locator('#status').text_content())
        for view in ('Branches', 'Sideways', '3D'):
            page.get_by_role('button', name=view, exact=True).click()
        self.assertEqual(self.errors, [])

    def test_the_button_cycles_through_lived_in_and_states(self):
        people = {'r': {'name': 'Robin'}, 'rf': {'name': 'Prf', 'birthPlace': 'Leeds, England', 'deathPlace': 'Kew, Victoria',
                                               'livedIn': ['South Australia', 'Sydney, Australia', 'Singapore']},
                  'rm': {'name': 'Prm', 'birthPlace': 'York, England', 'lives': 'York, England'},
                  'rff': {'name': 'Prff', 'nameOnly': True, 'lives': 'Perth, Western Australia', 'livedIn': ['Queensland']}}
        page = self.open(size=(1280, 800), config={'title': 'Plain', 'editable': True}, stub={'people': people})
        cell = lambda k: page.locator(f'#fan [aria-label^="P{k},"]').first
        said = lambda k: cell(k).get_attribute('aria-label')
        for _ in range(2):
            page.locator('#ct').click()
        self.assertEqual(page.locator('#ct').get_attribute('data-mode'), '2')
        self.assertIn('lived in Australia and Singapore', said('rf'))
        self.assertEqual(cell('rf').locator('path.cut').count(), 2)  # two countries share the middle band
        self.assertEqual(cell('rm').locator('path.cut').count(), 0)  # born there and only ever lived there
        self.assertNotIn('lived in', said('rff'))
        self.assertIn('Middle: lived', page.locator('#status').text_content())
        for view in ('Branches', 'Sideways', '3D', 'Fan'):
            page.get_by_role('button', name=view, exact=True).click()
        page.locator('#ct').click()
        self.assertTrue(said('rf').endswith('lived in South Australia, New South Wales and Victoria'), said('rf'))
        self.assertEqual(cell('rf').locator('path.cut').count(), 3)
        self.assertTrue(said('rm').endswith('no Australian state known'))
        self.assertTrue(said('rff').endswith('no Australian state known'))
        self.assertNotIn('Queensland', page.locator('#status').text_content())
        self.shot(page, 'states')
        for view in ('Branches', 'Sideways', '3D', 'Fan'):
            page.get_by_role('button', name=view, exact=True).click()
        page.locator('#ct').click()
        self.assertEqual(page.locator('#ct').get_attribute('data-mode'), '0')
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

    # an invented Chinese family, with one paragraph nobody has translated
    MEI = {'people': {'r': {'name': 'Ann Lin', 'sure': 'confirmed'},
                      'rm': {'name': 'Mei Lin', 'native': '林梅', 'sure': 'confirmed', 'sex': 'f', 'born': '3 May 1950', 'birthPlace': 'Rivertown, China',
                             'notes': 'She kept bees.\n\nShe also painted.'},
                      'rmf': {'name': 'Bo Lin', 'native': '林波', 'sure': 'told', 'born': '1920'}, 'rmm': {'name': 'Mei’s mother', 'sure': 'unsure'}},
           'kin': {'tao': {'name': 'Tao Lin', 'native': '林涛', 'under': 'rmf', 'sex': 'm', 'born': '1953', 'sure': 'told'},
                   'jun': {'name': 'Jun Lin', 'native': '林军', 'under': 'tao', 'sex': 'm', 'sure': 'told'}},
           'zh': {'people-rm': {'pairs': [{'en': 'She kept bees.', 'zh': '她养蜂。'}, {'en': 'Mei’s mother', 'zh': '林梅的母亲'}, {'en': 'Rivertown', 'zh': '河镇'}]}}}

    def chinese(self, **k):
        page = self.open(config={'title': 'The Lins', 'editable': True, 'nativeLang': 'zh', 'zh': {'The Lins': '林家'}}, stub=self.MEI, **k)
        page.locator('#lang').click()
        page.wait_for_timeout(200)
        return page

    def test_the_page_turns_chinese_and_back(self):
        page = self.chinese()
        self.assertEqual((page.title(), page.evaluate('document.documentElement.lang')), ('林家', 'zh-Hans'))
        self.assertEqual(page.locator('nav button').all_text_contents(), ['家谱', '资料', '线索', '时间', '地点', '故事'])
        self.assertIn('林梅的母亲', page.locator('#fan').text_content())
        page.locator('#fan [aria-label^="林梅"]').first.press('Enter')
        panel = page.locator('#panel').text_content()
        for said in ('林梅', 'Mei Lin', '1950年5月3日', '中国河镇', '她养蜂。', 'She also painted.'):
            self.assertIn(said, panel)
        self.assertNotIn('She kept bees', panel)
        page.reload()
        page.wait_for_function("/人/.test(document.getElementById('status').textContent)")
        page.locator('#lang').click()
        self.assertEqual((page.title(), page.locator('#lang').text_content()), ('The Lins', '中文'))
        page.locator('#fan [aria-label^="Mei Lin"]').first.press('Enter')
        self.assertIn('She kept bees.', page.locator('#panel').text_content())
        self.assertEqual(self.errors, [])

    def test_relatives_are_named_the_chinese_way(self):
        page = self.chinese()
        self.assertIn('外祖父', page.locator('#fan [aria-label^="林波"]').first.get_attribute('aria-label'))
        page.locator('#tvb').click()
        for name, how in (('林涛', '舅舅'), ('林军', '表兄弟')):
            page.locator('#kinl .n', has_text=name).click()
            self.assertIn(how, page.locator('#panel').text_content())
            page.keyboard.press('Escape')

    def test_every_view_opens_in_chinese(self):
        for size in ((320, 700), (1280, 800)):
            page = self.chinese(size=size)
            self.assertTrue(page.evaluate("[...document.querySelectorAll('nav button')].every(b=>b.scrollHeight<=b.clientHeight+1)&&(n=>n.scrollWidth<=n.clientWidth)(document.querySelector('nav'))"), size)
            self.assertLessEqual(page.locator('#lang').evaluate('b=>b.getBoundingClientRect().right'), size[0])
            for button in ('#tvr', '#tvb', '#tvs', '#tv3', '#tvf', *(f'nav [data-v={v}]' for v in ('records', 'leads', 'timeline', 'places', 'story', 'tree'))):
                page.locator(button).click()
                page.wait_for_timeout(200)
            self.shot(page, f'chinese{size[0]}')
            self.assertEqual(self.errors, [])
            page.close()

    def test_saving_in_chinese_keeps_the_names_as_they_were(self):
        page = self.chinese()
        page.locator('#fan [aria-label^="林梅"]').first.press('Enter')
        page.locator('#panel .hvb').click()
        page.wait_for_function("window.__st.checks?.rm?.name=='Mei Lin'")
        page.locator('#panel').get_by_role('button', name='编辑', exact=True).click()
        self.assertEqual((page.locator('#f-name').input_value(), page.locator('#f-notes').input_value()), ('Mei Lin', self.MEI['people']['rm']['notes']))
        page.locator('#f-work').fill('Beekeeper')
        page.locator('#panel button[type=submit]').click()
        page.wait_for_function("window.__st.people.rm.work=='Beekeeper'")
        self.assertEqual(page.evaluate('[__st.people.rm.name,__st.people.rm.native]'), ['Mei Lin', '林梅'])
        self.assertEqual(self.errors, [])

    def test_no_language_button_without_chinese_names(self):
        page = self.open()
        self.assertTrue(page.locator('#lang').is_hidden())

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
