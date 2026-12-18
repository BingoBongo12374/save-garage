"""The NPC clothes wardrobe section (1.65.0, npcclothesui): the read-only GET /api/npc-clothes endpoint and its catalog
shape, that the existing Outfit editor allowUnwritten path writes an npcclothes garment at its real worn state (as
'unwritten_garment', no try-on table touched) and still refuses an impossible state cleanly as 'bad_state', and that
the UI (ui/wardrobe/browse.js source toggle and ui/wardrobe/browse-npc.js) builds the right request and surfaces the
honest limits, with the new words in all 15 languages. Nothing here reads or writes a real save."""
import email.message
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))

import synth  # noqa: F401  (puts engine/ on the path)
import app
import items
import npcclothes as NC
import outfiteditor as X
import savedit
import test_outfits as T

ROOT = pathlib.Path(__file__).resolve().parents[1]
WD = ROOT / 'ui' / 'wardrobe'
NPC_JS = (WD / 'browse-npc.js').read_text('utf-8')
BROWSE_JS = (WD / 'browse.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')
BASE = '44e21c90'
SPARE = 0x6d89bedc                                               # a spare Lucia outfit slot (test_outfit_editor)
LABEL = 'cbe62f7c'                                               # a bundled outfit label the editor accepts

# the new English strings this feature adds to the page
NEW_STRINGS = [
    'NPC clothes', 'Your wardrobe', 'What to browse',
    'These are clothes the game’s other characters wear. Try them on. Some have no 3D model yet, and some need Experimental options turned on to write.',
    'The game has no wearable state for this on your character.',
    'Made for another character. A PS5 may drop it from a saved outfit.',
    'Your Xbox save never shows this one.',
    'This one can’t be written to your save.',
    'Turn on Experimental options to write this one.']


def request(method, path, body=None):
    """A request to the app's handler, without a server (test_api_guards pattern): (HTTP status, answer)."""
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, answer = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(answer)


def code(fn):
    try:
        fn()
    except savedit.SaveError as e:                               # FeatureError is one
        return str(e)
    return None


class Endpoint(unittest.TestCase):
    def test_get_returns_the_catalog(self):
        st, out = request('GET', '/api/npc-clothes')
        self.assertEqual(st, 200)
        self.assertEqual(set(out), {'version', 'count', 'slots', 'bodies', 'counts', 'items'})
        self.assertEqual(out['version'], NC.version())
        self.assertEqual(out['count'], NC.count())
        self.assertGreater(out['count'], 1000)
        self.assertEqual(out['slots'], list(NC.slots()))
        self.assertEqual(set(out['bodies']), {'female', 'male', 'both'})

    def test_items_grouped_by_body_with_the_fields_the_ui_needs(self):
        _, out = request('GET', '/api/npc-clothes')
        self.assertEqual(set(out['items']), {'female', 'male', 'both'})
        total = sum(len(v) for v in out['items'].values())
        self.assertEqual(total, out['count'])
        self.assertTrue(out['items']['female'] and out['items']['male'])
        for e in out['items']['female'][:50] + out['items']['male'][:50]:
            self.assertEqual(set(e), {'hash', 'state', 'slot', 'name'})
            self.assertRegex(e['hash'], r'^[0-9a-f]{8}$')
            self.assertRegex(e['state'], r'^[0-9a-f]{8}$')
            self.assertIn(e['slot'], NC.SLOTS)
            self.assertTrue(e['name'] is None or isinstance(e['name'], str))

    def test_static_get_needs_no_sign_in_or_save(self):
        # a read-only static GET (like /api/item-code): no sign-in gate, and it answers with no save open
        self.assertNotIn('/api/npc-clothes', app.NEEDS_SIGNIN)
        st, out = request('GET', '/api/npc-clothes')
        self.assertEqual(st, 200)
        self.assertNotIn('error', out)


class ApplyThroughAllowUnwritten(unittest.TestCase):
    """The npcclothes hash+state goes through the EXISTING Outfit editor allowUnwritten override (outfiteditor.py),
    not a try-on table: a garment at its real worn state writes as 'unwritten_garment'; an impossible state is still
    refused as 'bad_state'."""
    def setUp(self):
        self.b = T.save(lucia=T.own_outfit(), lucia_owned=T.OWN)

    def _edit(self, h, state, allow=True):
        t = {'kits': [[h, state]], 'label': LABEL}
        if allow is not None:
            t['allowUnwritten'] = allow
        return {'lucia': {'slots': {'%08x' % SPARE: t}, 'acknowledgeUnverified': False}}

    def _npc_garment(self):
        """A female npcclothes garment at BASE that the catalogue does not hold and that allowUnwritten accepts."""
        for e in NC.by_body('female'):
            h = e['hash']
            if e['state'] != BASE or int(h, 16) in items.ITEMS:
                continue
            try:
                if X.check(self.b, self._edit(h, BASE)) == {'lucia': {'%08x' % SPARE: ['unwritten_garment']}}:
                    return e
            except savedit.SaveError:
                continue
        return None

    def test_allowunwritten_accepts_an_npc_garment_at_its_worn_state(self):
        e = self._npc_garment()
        self.assertIsNotNone(e, 'no npcclothes garment went through allowUnwritten as unwritten_garment')
        # the override writes it (no try-on table, no acknowledgeUnverified needed), as 'unwritten_garment'
        out, log = X.apply(self.b, self._edit(e['hash'], e['state']))
        self.assertEqual(log[-1]['unverified'], ['unwritten_garment'])
        lucia = next(c for c in X.read(out)['characters'] if c['key'] == 'lucia')
        slot = next(s for s in lucia['slots'] if s['slot'] == '%08x' % SPARE)
        self.assertIn(e['hash'], [k['id'] for k in slot['kits']])
        # the same garment is NOT in the try-on catalogue: it is only written because the slot allows it
        self.assertNotIn(int(e['hash'], 16), items.ITEMS)

    def test_default_without_the_override_is_refused(self):
        e = self._npc_garment()
        self.assertIsNotNone(e)
        for allow in (None, False):
            self.assertEqual(code(lambda: X.apply(self.b, self._edit(e['hash'], e['state'], allow))), 'unverified_garment')

    def test_bad_state_is_refused_cleanly(self):
        e = self._npc_garment()
        self.assertIsNotNone(e)
        # an impossible StateName is bad_state, which allowUnwritten does NOT cover (outfiteditor Evidence.garment)
        self.assertEqual(code(lambda: X.apply(self.b, self._edit(e['hash'], '12345678'))), 'bad_state')


class UiBuildsTheRequest(unittest.TestCase):
    def test_npc_view_calls_the_endpoint_and_tries_on_with_the_state(self):
        self.assertIn('/api/npc-clothes', NPC_JS)
        self.assertIn("host.api('/api/npc-clothes')", NPC_JS)
        self.assertIn("emit('item:try'", NPC_JS)
        self.assertRegex(NPC_JS, r"emit\('item:try',\s*\{id,\s*who:\s*who\(\),\s*state:")

    def test_render_only_where_the_manifest_has_the_drawable(self):
        # the spec's gate: a 3D render only where models3d().manifest.items[who][id] has the piece, else an icon
        self.assertIn('models3d', NPC_JS)
        self.assertIn('manifest?.items?.[w]?.[id]', NPC_JS)
        self.assertIn('wdx-is-icon', NPC_JS)

    def test_honest_limits_are_mapped(self):
        for honest_code in ('bad_state', 'not_compatible', 'not_shown'):
            self.assertIn(honest_code, NPC_JS)
        self.assertIn('The game has no wearable state for this on your character.', NPC_JS)
        self.assertIn('Made for another character. A PS5 may drop it from a saved outfit.', NPC_JS)
        self.assertIn('Your Xbox save never shows this one.', NPC_JS)

    def test_browse_has_the_source_toggle(self):
        self.assertIn('data-wdx-src="npc"', BROWSE_JS)
        self.assertIn('NPC clothes', BROWSE_JS)
        self.assertIn('Your wardrobe', BROWSE_JS)
        self.assertIn('function setSource', BROWSE_JS)
        self.assertIn("import('./browse-npc.js'", BROWSE_JS)

    def test_no_em_dash_and_licence_line(self):
        self.assertTrue(NPC_JS.startswith('// Save Garage - Copyright (C) 2026 NotHGM'))
        self.assertNotIn('—', NPC_JS)
        self.assertNotIn('—', BROWSE_JS)

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_js_parses(self):
        for f in ('browse-npc.js', 'browse.js'):
            r = subprocess.run([NODE, '--check', str(WD / f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class Words(unittest.TestCase):
    def test_new_strings_in_every_language(self):
        for s in NEW_STRINGS:
            for codename, d in LANGS.items():
                with self.subTest(lang=codename, s=s):
                    self.assertIn(s, d)
                    self.assertNotIn('—', d[s])


if __name__ == '__main__':
    unittest.main()
