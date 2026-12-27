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

    def open(self, config=None, stub=None, size=(430, 900), at=''):
        page = self.browser.new_page(viewport={'width': size[0], 'height': size[1]})
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        if LIBS:
            for name in ('d3', 'topojson-client'):
                page.route(f'**/{name}*.min.js', self.lib(name))
            page.route('**/fonts.googleapis.com/**', lambda r: r.abort())
        if config is not None:
            page.route('**/config.json', lambda r: r.fulfill(json=config))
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

    def test_birthplaces(self):
        page = self.open()
        page.locator('#ov').click()
        self.assertGreater(page.locator('#fan .od').count(), 5)
        self.assertIn('Born in Australia', page.locator('#status').text_content())

    def test_no_home_country_hides_birthplaces(self):
        page = self.open(config={'title': 'Plain'})
        self.assertFalse(page.locator('#ov').is_visible())
        self.assertEqual(self.errors, [])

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
