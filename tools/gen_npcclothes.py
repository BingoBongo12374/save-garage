# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Generate engine/npcclothes.json, the NPC clothes wardrobe catalog read by engine/npcclothes.py.

Offline and read-only. Mines the garment (clothing) hash lists worn by the game's other people from the engine's
own look data:
  - charlooksworn.LOOKS[id]['outfit']   clothes confirmed worn on a console (highest authority)
  - charlooksdata.PRESETS[*]['outfit']  hand-made / picked preset outfits
  - charlooksnpc.LOOKS[*][9]            the generated NPC looks: the last field is the outfit kit string
  - a short hand list of named character chains (tryonpieces.py) that no mined look wears (chains-165)

Each outfit token is a garment item code (8 hex) optionally worn at a non-base StateName (8 hex); base is 44e21c90.
In charlooksnpc a non-base state is written as 'hash.state'. The catalog is de-duplicated by (hash, state). slot and
the resolved model name come from npcpiecedata.PIECES (the authoritative component/slot catalog). body is aggregated
from the looks that wear the piece (lucia -> female, jason -> male, both -> both), falling back to the garment's own
body fit when no look resolves a wearer. No hashes or names are invented; slot is 'unknown' and name null when the
piece is not in npcpiecedata.

Run:  python3 tools/gen_npcclothes.py        (writes engine/npcclothes.json)
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'engine')
sys.path.insert(0, ENGINE)

import charlooksdata
import charlooksnpc
import charlooksworn
import npcpiecedata as D

BASE_STATE = '44e21c90'
FIT_WHO = {'fr1': 'lucia', 'mr1': 'jason'}
WHO_BODY = {'lucia': 'female', 'jason': 'male'}
VALID_SLOTS = {'tops', 'bottoms', 'feet', 'acc', 'under', 'full', 'other', 'unknown'}


def norm_hash(h):
    return str(h or '').strip().lower().removeprefix('0x').zfill(8)


def piece_fit(h):
    p = D.PIECES.get(h)
    if p and p[0] and '_' in p[0]:
        return p[0].split('_')[1]
    return None


# model (e.g. cs_vicki) -> who, learned from the sources that carry both; used for charlooksworn (no 'who' field).
MODEL_WHO = {}
for row in charlooksnpc.LOOKS:
    MODEL_WHO.setdefault(row[1], row[2])
for pr in charlooksdata.PRESETS:
    if pr.get('model') and pr.get('who') in WHO_BODY:
        MODEL_WHO.setdefault(pr['model'], pr['who'])


class Entry:
    __slots__ = ('hash', 'state', 'whos', 'source')

    def __init__(self, h, state):
        self.hash, self.state, self.whos, self.source = h, state, set(), None


entries = {}


def add(h, state, who, source):
    h = norm_hash(h)
    state = norm_hash(state) if state else BASE_STATE
    if len(h) != 8 or len(state) != 8:
        return
    e = entries.get((h, state))
    if e is None:
        e = entries[(h, state)] = Entry(h, state)
    if who in WHO_BODY:
        e.whos.add(who)
    if e.source is None and source:               # first (most authoritative) source wins, by call order
        e.source = source


# 1) charlooksworn: confirmed worn clothes.
for lid, look in charlooksworn.LOOKS.items():
    look_who = MODEL_WHO.get(look.get('model'))
    for pair in look.get('outfit', []):
        h, state = pair[0], (pair[1] if len(pair) > 1 else BASE_STATE)
        add(h, state, look_who or FIT_WHO.get(piece_fit(norm_hash(h))), 'charlooksworn:%s' % lid)

# 2) charlooksdata presets: hand-made / picked outfits.
for pr in charlooksdata.PRESETS:
    who = pr.get('who')
    pid = pr.get('id') or pr.get('model') or '?'
    for pair in pr.get('outfit', []):
        h, state = pair[0], (pair[1] if len(pair) > 1 else BASE_STATE)
        w = who if who in WHO_BODY else FIT_WHO.get(piece_fit(norm_hash(h)))
        add(h, state, w, 'charlooksdata:%s' % pid)

# 3) charlooksnpc: generated NPC looks (last field is the outfit kit string).
for row in charlooksnpc.LOOKS:
    lid, who, kit = row[0], row[2], row[9]
    for tok in (kit or '').split():
        h, state = tok.split('.', 1) if '.' in tok else (tok, BASE_STATE)
        w = who if who in WHO_BODY else FIT_WHO.get(piece_fit(norm_hash(h)))
        add(h, state, w, 'charlooksnpc:%s' % lid)

# 4) character chains (chains-165): named necklaces made for a player body that the community asked for (Discord
# thread 1583128788676378624), each defined as a try-on piece in tryonpieces.py. These are worn by no mined look, so
# the three below would never appear from the sources above; they are listed here so the catalog holds them by name.
# slot ('acc') and the model name come from npcpiecedata like every other entry, nothing invented. a1f5ca2e (Roxy's
# Chain, Silver) and feaf853e (Sexyy Red's Chain) are already present from mined looks, so they are not repeated.
CHARACTER_CHAINS = (
    ('10591fb9', 'lucia'),   # Roxy's Chain (Gold)
    ('d59862c3', 'lucia'),   # Bae-Luxe Chain
    ('9f6df893', 'jason'),   # Boobie Ike's Chain
)
for _h, _who in CHARACTER_CHAINS:
    add(_h, BASE_STATE, _who, 'tryonpieces:%s' % _h)


def body_of(e):
    ws = e.whos
    if ws == {'lucia'}:
        return 'female'
    if ws == {'jason'}:
        return 'male'
    if 'lucia' in ws and 'jason' in ws:
        return 'both'
    w = FIT_WHO.get(piece_fit(e.hash))             # no look resolved a wearer: use the garment's own body fit
    return WHO_BODY[w] if w else 'both'


out = []
for (h, state), e in entries.items():
    p = D.PIECES.get(h)
    if p:
        slot = p[1] if p[1] in VALID_SLOTS else 'other'
        name = p[0] or None
    else:
        slot, name = 'unknown', None
    out.append({'hash': h, 'state': state, 'slot': slot, 'body': body_of(e), 'name': name, 'source': e.source})

out.sort(key=lambda r: (r['hash'], r['state']))

catalog = {
    'version': '1.65.0',
    'note': ("NPC clothes (garment) hashes mined from the game's other-people looks: charlooksworn (confirmed), "
             'charlooksdata presets, charlooksnpc (generated), plus named character chains (tryonpieces) no look '
             'wears. De-duplicated by (hash, state). slot and name from npcpiecedata; body from the looks that wear '
             'the piece. Display data only; no save is read or written.'),
    'base_state': BASE_STATE,
    'slots': sorted(VALID_SLOTS),
    'count': len(out),
    'entries': out,
}

dest = os.path.join(ENGINE, 'npcclothes.json')
with open(dest, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, indent=1, sort_keys=False)
    f.write('\n')
print('wrote %s (%d entries)' % (dest, len(out)))
