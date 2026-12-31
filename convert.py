"""convert.py READERS ROM NUMBER STAND_IN NAME [PAIR]: an Ultra Sun Pokemon as Battle Revolution models (normal, shiny) in out/parts;
pack.py puts them into the archive. PAIR counts the models of the stand-in: genders or forms.
It takes the place of STAND_IN: the game finds animations and effect points by number, so both keep the numbers of that model."""
import sys; sys.dont_write_bytecode = True; sys.path[:0] = [sys.argv[1]]
import math, struct, json, os, re
import numpy as np
import spots
import rom3ds, gfmodel, gfmotion, gftexture, unfsys, sdr
from sdrwrite import *
HERE, DISC, OUT = os.path.dirname(os.path.abspath(__file__)), os.environ['PBR_DISC'], os.environ['PBR_OUT']
number, stand_in, name = int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]; pair_no = int(sys.argv[6]) if len(sys.argv) > 6 else 0
tag = number if number > 493 else stand_in # an extra Pokemon has files of its own
own_form = 0
FORMS = {201, 351, 386, 412, 413, 421, 422, 423, 493} # the others have a female as second model
def form_of(pair): # as the game's own table of models says
    files = [e[0] for e in unfsys.entries(DISC + '/pkx_%03d.fsys' % stand_in) if e[0] >> 8 & 255 == 4]
    d = next(d for f, _, d in unfsys.entries(DISC + '/common.fsys') if f == 0x00800200); n, size = struct.unpack('>II', d[:8]); at = struct.unpack('>I', d[16:20])[0]
    return next(d[at + i * size + 0x18] for i in range(n) if struct.unpack_from('>I', d, at + i * size + 8)[0] == files[2 * pair])
form = form_of(pair_no) if number in FORMS else 0
if number == 493: form = 0 if form == 9 else form - (form > 9) # it had a type ??? at 9
female = number not in FORMS and pair_no == 1; form = own_form or form
tune = json.load(open(HERE + '/tune.json')).get('%d_%d' % (tag, pair_no), {}) if os.path.exists(HERE + '/tune.json') else {}
UNIT, FPS, SATURATION, GAIN = 0.1 * tune.get('size', 1.0), 30.0, tune.get('saturation', 1.0), tune.get('gain', 1.0)
ZA = SHIELD = GEN9 = False # this file can also convert Pokemon of later games; their readers are not part of this
if SHIELD: tune = {}; UNIT, SATURATION, GAIN = 0.1, 1.25, 1.13 # the newer games add light and colour when they draw; tune.json is for the pictures of Ultra Sun
rom = rom3ds.Rom3DS(sys.argv[2]); slot = rom.read_pokemon_slot(number, form, female); gf = gfmodel.read_gfmodel(slot['model_pc'][0]); read_motion = gfmotion.read_gfmotion
if not SHIELD:
    bank = lambda e: rom3ds.parse_mini(rom.garc('/a/0/9/4').get_entry(1 + slot['asset_slot'] * 9 + e))[1]
    base_slot = slot if not pair_no and not own_form else rom.read_pokemon_slot(number) # females and forms leave out what is the same
    base_bank = lambda e: rom3ds.parse_mini(rom.garc('/a/0/9/4').get_entry(1 + base_slot['asset_slot'] * 9 + e))[1]
original = open(DISC + '/pkx_%03d.fsys' % stand_in, 'rb').read(); old = sdr.load([e for e in unfsys.entries(DISC + '/pkx_%03d.fsys' % stand_in) if e[0] >> 8 & 255 == 4][2 * pair_no][2])['obj'][0]

# --- matrices and quaternions ---
def euler(r):
    (cx, cy, cz), (sx, sy, sz) = np.cos(r), np.sin(r)
    return np.array([[cy*cz, cz*sy*sx - sz*cx, cz*sy*cx + sz*sx], [cy*sz, sz*sy*sx + cz*cx, sz*sy*cx - cz*sx], [-sy, cy*sx, cy*cx]])
def quat(m):
    w = np.sqrt(np.maximum(0, 1 + m[0, 0] + m[1, 1] + m[2, 2])) / 2; x = np.sqrt(np.maximum(0, 1 + m[0, 0] - m[1, 1] - m[2, 2])) / 2
    y = np.sqrt(np.maximum(0, 1 - m[0, 0] + m[1, 1] - m[2, 2])) / 2; z = np.sqrt(np.maximum(0, 1 - m[0, 0] - m[1, 1] + m[2, 2])) / 2
    k = int(np.argmax([w, x, y, z]))
    if k == 0: x, y, z = (m[2,1]-m[1,2])/(4*w), (m[0,2]-m[2,0])/(4*w), (m[1,0]-m[0,1])/(4*w)
    elif k == 1: w, y, z = (m[2,1]-m[1,2])/(4*x), (m[0,1]+m[1,0])/(4*x), (m[0,2]+m[2,0])/(4*x)
    elif k == 2: w, x, z = (m[0,2]-m[2,0])/(4*y), (m[0,1]+m[1,0])/(4*y), (m[1,2]+m[2,1])/(4*y)
    else: w, x, y = (m[1,0]-m[0,1])/(4*z), (m[0,2]+m[2,0])/(4*z), (m[1,2]+m[2,1])/(4*z)
    return np.array([x, y, z, w])
def matrix(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y)], [2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x)], [2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)]])
def to_euler(m): return np.array([math.atan2(m[2,1], m[2,2]), math.asin(max(-1, min(1, -m[2,0]))), math.atan2(m[1,0], m[0,0])])
def affine(m, t): a = np.eye(4); a[:3, :3] = m; a[:3, 3] = t; return a

# --- parts that the games swap between motions: open and folded wings, Gholdengo's board, Sandslash's ball ---
idle = bank(4)[0] if SHIELD else gfmotion.read_gfmotion(slot['battle_motions'][0])
visible = lambda mesh: not idle['visibility'].get(mesh) or any(idle['visibility'][mesh])
SWAP = {'pm0427_00_00_left_straightear_mesh_shape': 'LEarB'} if number == 427 and SHIELD else {} # Buneary: this one is there while the rolled ear is made small
HIDES, EXTRA = set(), set(SWAP) & {m['name'] for m in gf['meshes']}
for e, i in ((4, 8), (4, 9), (4, 12), (4, 16), (4, 17), (6, 3)) if SHIELD else ():
    v = ((bank(e)[i:i + 1] or [None])[0] or {}).get('visibility'); have = {x['name'] for x in gf['meshes']}
    if v is None: continue
    if not (ZA or GEN9): v.update((m, [True]) for m in have if not visible(m) and m not in v) # Shield tells only what is hidden: Pidove's open wings
    now = {m for m in have if any(v.get(m) or ()) and not visible(m)}; gone = {m for m in have if m in v and not all(v[m]) and visible(m)}
    if (e, i) == (6, 3) and not now: # what nothing takes the place of stays, by the user's wish: Ogerpon's mask, Hoopa's hands
        for m in {m for m in gone if 'eye' not in m.lower()}: del v[m]; gone.discard(m); print('stays while it runs', m)
    EXTRA |= now; HIDES |= gone
def own_bones():
    """meshes that share bones with others get bones of their own, copies that hang on the real ones: made tiny they hide just this mesh"""
    names = [b['name'] for b in gf['skeleton']]; kids = {}; users = {}
    for i, b in enumerate(gf['skeleton']): kids.setdefault(b['parent'], []).append(i)
    for m in gf['meshes']:
        for s in m['submeshes'] if visible(m['name']) or m['name'] in EXTRA else (): users.setdefault(m['name'], set()).update(b for w in s['weights'] for b, k in w if k > .004 and b < len(names))
    for m in gf['meshes']:
        n = m['name']; mine = users.get(n)
        if n not in EXTRA | HIDES or not mine: continue
        if not any(mine & x for q, x in users.items() if q != n) and all(c in mine for b in mine for c in kids.get(names[b], [])): continue
        new = {}
        for b in sorted(mine): new[b] = len(gf['skeleton']); gf['skeleton'].append(dict(gf['skeleton'][b], name='%s~%d' % (names[b], new[b]), parent=names[b], flags=0, scale=(1., 1., 1.), rotation=(0., 0., 0.), translation=(0., 0., 0.)))
        for s in m['submeshes']: s['weights'] = [[(new.get(b, b), k) for b, k in w] for w in s['weights']]
        users[n] = set(new.values()); print('bones of its own', n, len(new))
if SHIELD and EXTRA | HIDES and not any('~' in b['name'] for b in gf['skeleton']): own_bones()

# --- bones: those that move or carry skin, under numbers that the stand-in uses for bones of its own ---
bones = [b for b in gf['skeleton'] if not b['name'].endswith('Skin') and '_00' not in b['name']]
at = {b['name']: i for i, b in enumerate(bones)}; all_names = [b['name'] for b in gf['skeleton']]
parent = [at.get(b['parent'], -1) for b in bones]; compensate = [bool(b['flags'] & 1) for b in bones]
rest = [(np.array(b['scale']), quat(euler(b['rotation'])), np.array(b['translation']) * UNIT) for b in bones]
def pose(local):
    """World matrices as GSjoint makes them: scale, rotation, the parent's own scale taken back, translation"""
    out = []
    for i, (s, q, t) in enumerate(local):
        m = matrix(q) * s
        if compensate[i] and parent[i] >= 0: m = m / local[parent[i]][0][:, None]
        a = affine(m, t); out.append(out[parent[i]] @ a if parent[i] >= 0 else a)
    return out
bind = pose(rest); inverse = [np.linalg.inv(m) for m in bind]
special = {n['name']: n for n in old['nodes'] if n['type'] != 2 and (n['name'][:3] in ('ef_', 'ct_') or n['name'] in ('direct_set',))}
skin_node = next(n for n in old['nodes'] if n['type'] == 3); hull = next((n for n in old['nodes'] if n['type'] == 6), None)
taken = {0, skin_node['index']} | {n['index'] for n in special.values()} | ({hull['index']} if hull else set())
free = [i for i in range(len(old['nodes'])) if i not in taken]; free += range(len(old['nodes']), len(old['nodes']) + len(bones) + 2)
ORIGIN, CENTER = free[:2]; free = free[2:]
ids = free[:len(bones)]; spare = [i for i in free[len(bones):] if i < len(old['nodes'])]; total = max(len(old['nodes']), max(ids) + 1, CENTER + 1)

# --- the mesh ---
subs = [(m, s) for m in gf['meshes'] for s in m['submeshes'] if visible(m['name']) or m['name'] in EXTRA]
materials = {m['name']: m for m in gf['materials']}
# what the 3DS does with its shaders and Battle Revolution's materials cannot: replaced or left out
for n, m in materials.items(): # the colours are in the second picture: Marshadow, and where the first one is only a filler
    tc = m['tex_coords']
    if len(tc) > 1 and tc[1]['name'] != 'DummyTex.tga' and tc[1]['mapping'] == 0 and ('mabo17' in m['fsh'] or (tc[0]['name'] == 'DummyTex.tga' and not n.startswith('Fire'))): tc[0], tc[1] = tc[1], tc[0]; print('second picture', n, m['fsh'], tc[0]['name'])
shader = {n: m['fsh'].split('pm_')[-1] for n, m in materials.items()}; adds, ball, wings, late, shell, eyed = set(), {}, set(), set(), set(), {m['tex_coords'][0]['name'] for m in materials.values() if m['tex_coords'] and 'betbeton' not in m['fsh']}
def drawn(n):
    m = materials[n]; tc = m['tex_coords']
    if SHIELD and (n.startswith('eff_') and number in (717, 718) or n.endswith('IncNon') or 990 <= number <= 994 and tag == number and GEN9 and shader[n].endswith('Transparent')): print('left out', n); return False # lights and scales around Yveltal and Zygarde, the light around Morelull's caps and Rapidash's horn; dark glass before the eyes of the Iron ones
    if number == 755: m['cull_mode'] = 0 # its caps are open below
    if not tc: print('no picture', n, shader[n]); return False
    blend = (m['blend_src'], m['blend_dst']) if m['blend_enabled'] else None
    if shader[n].startswith('betbeton_Beto'): return False # shadows of the drips; a hole in the picture
    if shader[n].startswith('betbeton_Eye'): m['blend_enabled'] = False; return tc[0]['name'] not in eyed
    if shader[n].startswith(('uniran_Cell', 'powalen13')) and number == 351: shell.add(n); m['blend_enabled'], m['depth_write'] = True, False; m['render_layer'] = 4 # Castform's weather, seen through
    if blend == (6, 1): # adds light
        if tc[0]['mapping'] == 2 or (shader[n].startswith('pokabu') and number in (183, 184, 313, 490, 477, 355)): return False
        adds.add(n)
    if shader[n].startswith(('paras_Body', 'vibrava_Bug')): ball[n] = tc[1]['name']; m['blend_enabled'] = False # a pupil that looks at the viewer
    if shader[n].startswith('rediba_Wing') or (shader[n].startswith('kurumiru') and number == 291 and 'BodyB' in n): wings.add(n); m['blend_enabled'] = True
    if m['render_layer'] and n not in shell and not n.startswith('Fire') and n not in ball and not m['blend_enabled']: late.add(n); m['blend_enabled'] = True # drawn after the see-through ones
    return True
kept = {n for n in materials if drawn(n)}; subs = [(m, s) for m, s in subs if s['name'] in kept]
iris = {n: s for _, s in subs for n in [s['name']] if 'Iris' in n}
subs = [(m, s) for m, s in subs if s['name'] not in iris]
own = {}
for _, s in subs: # an eye that draws its iris itself (Watchog, Bronzor, Unown): iris, sheet and opening are the three pictures of one material
    n = s['name']; m = materials[n]; tc = m['tex_coords']
    if 'iris' in m['fsh'].lower() and not m['blend_enabled'] and len(tc) > 2 and 'Eye' in tc[1]['name'] and 'Iris' in tc[0]['name'] and 'unit' not in m:
        dummy = dict(tc[0], name='DummyTex.tga'); own['own ' + n] = dict(s, name='own ' + n); materials['own ' + n] = dict(m, name='own ' + n, tex_coords=[tc[0], dummy, tc[2]])
        m['tex_coords'] = [tc[1], dummy, tc[2]]; m['unit'] = 1; print('iris of its own', n)
iris = {**own, **iris}
if tag == 92 and not SHIELD: # Gastly: wisps in place of a ball
    import gas
    core = next(x for x in subs if x[1]['name'] == 'FireCoreA'); subs = [x for x in subs if not x[1]['name'].startswith(('FireCore', 'FireGeom'))]
    for s in gas.layers(core[1]): subs.append((core[0], s)); materials[s['name']] = dict(materials['FireGeomA'], name=s['name'], tex_coords=[dict(materials['FireGeomA']['tex_coords'][0], name='gas %d' % s['gas'], scale=(1.0, 1.0), translation=(0.0, 0.0))]); shader[s['name']] = shader['FireGeomA']
flames = {}
for _, s in subs: # FireSten holds the colours, FireCore and FireGeom the outline: baked into one picture for the latter
    if s['name'].startswith('Fire') and not s['name'].startswith('FireSten'):
        end = s['name'][8:]; cands = [o for _, o in subs if o['name'].startswith('FireSten')]
        flames[s['name']] = [o for o in cands if o['name'][8:] == end] or [o for o in cands if o['name'][8:9] == end[:1]] or cands
subs = [(m, s) for m, s in subs if not s['name'].startswith('FireSten')]
def cell(material, motion, frame):
    """scale and translation of the base texture at a frame"""
    tc = materials[material]['tex_coords'][0]; ch = ((motion or {}).get('uv', {}).get(material) or {}).get(materials[material].get('unit', 0))
    v = list(tc['scale']) + [tc['rotation']] + list(tc['translation'])
    if ch: v = [gfmotion.evaluate_track(c, frame, d) if c else d for c, d in zip(ch, v)]
    pl = (motion or {}).get('places', {}).get(material)
    if pl: k = min(int(frame), motion['frames']); g = lambda n: pl[n][k] if n in pl else 0.0; v[3:5] = -g('ColorBaseU') / v[0] - g('ColorUVTranslateU'), -(g('ColorBaseV') - g('ColorUVTranslateV')) / v[1] # downwards
    return np.array(v[:2]), np.array(v[3:5])
verts, uvs, along, tris, like, baked, where_ball = [], [], {}, {}, {}, {}, {}
# Fire: an outline that climbs, over the colours of FireSten along the flame, over a flicker. All of it glows by itself
fire_loop = next((read_motion(d[25]) for d in (bank(4), base_bank(4)) if len(d) > 25 and d[25]), None) if flames and not SHIELD else None
def speed(material, unit):
    """pictures per second that a texture of the fire moves by, along u and v"""
    ch = ((fire_loop or {}).get('uv', {}).get(material) or {}).get(unit)
    if not ch: return None
    out = []
    for c in ch[3:5]:
        v = np.array([gfmotion.evaluate_track(c, x, 0) for x in range(fire_loop['frames'] + 1)]) if c else np.zeros(2); d = np.diff(v); d = d[np.abs(d) < .4]
        out.append(float(np.median(d)) * FPS if len(d) else 0.0)
    return out
def bake(s):
    """the mesh's coordinates in the outline, and how far along the flame they are"""
    if 'gas' in s: baked[s['name']] = (flames[s['name']][0]['name'], (0, -.30 - .06 * s['gas'])); return np.array(s['uv0']), np.array(s['uv0'])
    tc = next((t for t in materials[s['name']]['tex_coords'][:2] if 'Dummy' not in t['name']), dict(scale=(1, 1), translation=(0, 0), unit=0))
    u = np.array([x[:2] for x in s['uv0']]) * tc['scale'] - np.array(tc['scale']) * tc['translation']; P1 = np.array([p[:3] for p in s['positions']])
    lo, span = u.min(0), np.maximum(np.ptp(u, 0), 1e-3); there = (u - lo) / span; col = None
    if flames[s['name']]:
        o = flames[s['name']][0]; P2 = np.array([p[:3] for p in o['positions']]); d = ((P1[:, None] - P2[None]) ** 2).sum(2); there = np.array([x[:2] for x in o['uv0']])[d.argmin(1)]; col = o['name']
        print('fire', s['name'], 'colours from', col, 'distance %.2f' % math.sqrt(d.min(1).max()), 'along the flame %.2f to %.2f' % (there[:, 1].min(), there[:, 1].max()))
    baked[s['name']] = (col, speed(s['name'], tc['unit']) or (0, -.75)); return u, there
def sharp(t):
    """an outline four times as fine, with a soft edge of its own; it repeats in both directions"""
    from PIL import Image
    h, w = t.shape; k = 4 if max(h, w) <= 64 else 2; big = np.asarray(Image.fromarray(np.tile(t, (3, 3)).astype(np.float32)).resize((3 * w * k, 3 * h * k), Image.BICUBIC))[h * k:2 * h * k, w * k:2 * w * k]
    x = np.clip((big - .3) / .4, 0, 1); return x * x * (3 - 2 * x)
col_of = lambda n: baked[n][0]
smoky = lambda col: bool(col) and shader[col].startswith(('FireSten_cotoise', 'FireSten_dogars'))
def flame(n, tex, shift):
    """(outline, colours, flicker or None) as pictures, and the colour of the flicker"""
    col, _ = baked[n]; parts = [t for t in materials[n]['tex_coords'][:2] if t['name'] in tex and 'Black' not in t['name']]; real = [tex[t['name']][..., 0] / 255. for t in parts if 'Dummy' not in t['name']]
    if real:
        h, w = max(t.shape for t in real); shape = np.zeros((h, w))
        for t in real: shape = np.maximum(shape, t[(np.arange(h) * t.shape[0] // h)[:, None], np.arange(w) * t.shape[1] // w])
        shape = sharp(shape)
    else: shape = np.ones((8, 8))
    H = 1 - (np.arange(64) + .5) / 64; body = np.zeros((64, 8, 4)); flick, b = None, np.zeros(3)
    if col:
        m = materials[col]; mask, noise = m['tex_coords'][2], m['tex_coords'][0]; c = [np.clip(np.array(m['constants'][k][:3]) + shift.get((col, k), (0, 0, 0, 0))[:3], 0, 1) for k in (3, 4)]; a, b = c
        if 'ghos' in shader[n]: a, b = np.clip(np.array((.50, .30, .72)) + shift.get((col, 3), (0, 0, 0, 0))[:3], 0, 1), np.zeros(3)
        t = tex[mask['name']][..., 0] / 255.; light = np.interp(1 - H, (np.arange(t.shape[0]) + .5) / t.shape[0], t[:, t.shape[1] // 2]); light = np.clip(np.maximum(light, .9 * (1 - H / .75).clip(0) ** 1.2), 0, 1); pale = a.sum() > b.sum() > 0; body[..., :3] = np.clip(a + (b - a * pale) * light[:, None], 0, 1)[:, None]; b = b * (.25 if pale else 1) # Magmar's goes from one colour to the other
        if b.any(): flick = tex[noise['name']].copy(); flick[..., 1] = flick[..., 2] = flick[..., 0]; flick[..., 3] = 255
    else: body[..., :3] = (1, .55, .1)
    if smoky(col): b = np.zeros(3)
    body[..., 3] = (gas.cover(int(n[-1]), H) if tag == 92 and n.startswith('FireGeomL') else (1 - .35 * H) * .4 if 'ghos' in shader[n] else .55 * np.clip((1 - H) * 2.5, 0, 1) if smoky(col) else 1 - .35 * H)[:, None]; out = np.full(shape.shape + (4,), 255.); out[..., 3] = shape * 255
    return out.round().astype(np.uint8), (body * 255).round().astype(np.uint8), flick, b
spotted = {n for n in materials if number == 327 and n in spots.LAYERS} # Spinda's
def shared(n): # materials that would come out the same are one: every mesh costs an upload of the whole body
    m = materials[n]; tc = m['tex_coords'][0]; return like.setdefault((tc['name'], tc['wrap_u'], tc['wrap_v'], bool(m['blend_enabled']), 'Eye' in n, n if n in adds or n in ball or n in wings or n in late or n in shell or n in spotted else 0), n)
for mesh, s in subs:
    fire = s['name'] in flames; sc, tr = (None, None) if fire else cell(s['name'], idle, 0); base = len(verts); ub = len(uvs)
    for p, n, w in zip(s['positions'], s['normals'], s['weights']):
        ws = {}
        for b, k in w:
            b = at.get(all_names[b], 0) if b < len(all_names) else 0; ws[b] = ws.get(b, 0) + k
        ws = sorted(ws.items(), key=lambda x: -x[1]); tot = sum(k for _, k in ws) or 1
        verts.append((np.array(p[:3]) * UNIT, np.array(n[:3]), [(b, k / tot) for b, k in ws if k / tot > 0.004] or [(0, 1.0)]))
    if s['name'] in ball: verts[base:] = [(v[0] + .025 * np.ptp([x[0] for x in verts[base:]], axis=0).min() * v[1] / (np.linalg.norm(v[1]) or 1), *v[1:]) for v in verts[base:]] # it lies on a white ball of the same size
    if s['name'] in ball: uvs.extend((.5 + .48 * n[0] / (np.linalg.norm(n[:3]) or 1), .5 - .48 * n[1] / (np.linalg.norm(n[:3]) or 1)) for n in s['normals']); where_ball[s['name']] = np.array([(sc * (np.array(u[:2]) - tr)) for u in s['uv0']])
    elif s['name'] in spotted: uvs.extend(spots.where(s['name'], np.array(p[:3]) * UNIT) for p in s['positions'])
    elif fire: here, there = bake(s); along.update((ub + i, (q[0], 1 - q[1])) for i, q in enumerate(there)); uvs.extend((q[0], 1 - q[1]) for q in here)
    else: uvs.extend((q[0], 1 - q[1]) for q in (sc * (np.array(u[:2]) - tr) for u in s['uv0']))
    T = tris.setdefault(s['name'] if fire else shared(s['name']), []); T.extend((base + a, base + c, base + b, ub + a, ub + c, ub + b) for a, b, c in s['triangles'])
    if fire or materials[s['name']]['cull_mode'] == 0: # the back has its own normals
        back = len(verts); verts.extend((p, -n, w) for p, n, w in verts[base:back]); base += back - base; T.extend((base + a, base + b, base + c, ub + a, ub + b, ub + c) for a, b, c in s['triangles'])
def group(v): w = v[2]; return (0, w[0][0], 0) if len(w) == 1 else (1, w[0][0], w[1][0])
order = sorted(range(len(verts)), key=lambda i: group(verts[i])); place = {v: i for i, v in enumerate(order)}
singles, pairs, pair_w, extra = [], [], [], []
for i, v in enumerate(order):
    g = group(verts[v]); w = verts[v][2]
    if g[0] == 0:
        if singles and singles[-1][1] == g[1]: singles[-1][0] += 1
        else: singles.append([1, g[1]])
    else:
        if pairs and tuple(pairs[-1][1:]) == g[1:]: pairs[-1][0] += 1
        else: pairs.append([1, g[1], g[2]])
        pair_w.append(min(65535, round(w[0][1] / (w[0][1] + w[1][1]) * 65536)))
        if len(w) > 2:
            a, b = w[2], w[3] if len(w) > 3 else None; done = w[0][1] + w[1][1]; s = done + a[1] + (b[1] if b else 0)
            extra.append((i, a[0], b[0] if b else 0xFFFF, min(65535, round(a[1] / s * 65536)), min(65535, round(b[1] / s * 65536)) if b else 0))
P = np.array([verts[v][0] for v in order]); N = np.array([verts[v][1] for v in order])
W = np.zeros((len(P), len(bones)))
for i, v in enumerate(order):
    for b, k in verts[v][2][:4]: W[i, b] = k
W /= W.sum(1, keepdims=True); homogeneous = np.c_[P, np.ones(len(P))]

# --- animations: for each of the stand-in's, the bank and number of the Ultra Sun one ---
kinds = {'kuchu_down': (4, 17), 'kutyu_wait': (4, 0), 'damege': (4, 16), 'ran': (6, 3), 'kime_phy': (4, 9), 'kyukoka': (4, 9), 'hikkaku': (4, 8), 'binta': (4, 8), 'oufuku': (4, 8), 'kurukuru': (4, 9), 'jumpAttack': (4, 9), 'tubame': (4, 9), 'dig': (4, 9), 'ana': (4, 9), 'boomelang': (4, 8), 'naminori': (4, 9), 'wait': (4, 0), 'run': (6, 3), 'down': (4, 17), 'damage': (4, 16), 'punch': (4, 8), 'kick': (4, 9), 'tackle': (4, 9), 'kime': (4, 12), 'kime_a': (4, 12), 'kime_b': (4, 9)}
motions = {}
def motion(kind):
    kind = kind.split('|')[-1]
    want = next((v for k, v in sorted(kinds.items(), key=lambda x: -len(x[0])) if kind.startswith(k)), (4, 0))
    for e, i in (want, (4, 9), (4, 8), (4, 12), (4, 0)):
        if (e, i) not in motions:
            data = next((d for d in (bank(e), base_bank(e)) if i < len(d) and d[i]), None); motions[e, i] = read_motion(data[i]) if data else None
        if motions[e, i] and motions[e, i]['bones']: return motions[e, i], (e, i)
OWN = {} # meshes with bones that move nothing else: these can be hidden by making them tiny (Spearow's folded wings while the others are open)
for mesh, s in subs: OWN.setdefault(mesh['name'], set()).update(at.get(all_names[b], 0) for w in s['weights'] for b, k in w if k > .004 and b < len(all_names))
OWN = {m: b for m, b in OWN.items() if not b & set().union(*(x for q, x in OWN.items() if q != m)) and all(i in b for i in range(len(bones)) for q in [parent[i]] if q in b)}
if EXTRA - set(OWN): print('NO BONES OF THEIR OWN', EXTRA - set(OWN))
def sample(mo):
    out = sample_all(mo); out = sway(list(out), mo) if number in RIBBONS else out; n = mo['frames'] + 1
    for m, own in OWN.items():
        v = mo.get('visibility', {}).get(m)
        if m in EXTRA: v = v or [False]
        if m in SWAP: v = np.asarray(out[at[SWAP[m]]][0])[:, 0] < .5
        if v is None or not len(v) or all(v) or m not in EXTRA and not any(idle['visibility'].get(m) or [1]): continue
        v = np.array([bool(v[min(i, len(v) - 1)]) for i in range(n)])[:, None]
        for i in own: s, q, t = out[i]; out[i] = (np.where(v, s, 1e-3), q, t)
    return out
RIBBONS = {245} # Suicune
def sway(out, mo): # ribbons that stand still in the motion, the game moves them itself: a wave runs along them, the same at the start and at the end of each motion
    n = mo['frames'] + 1; t = 2 * np.pi * max(1, round(mo['frames'] / 60)) * np.arange(n) / max(mo['frames'], 1)
    for i, b in enumerate(bones):
        if not re.fullmatch('[LR]Tail[0-9]+', b['name']): continue
        s, q, p = out[i]; q = np.asarray(q, float)
        if len(q) > 1 and abs(q - q[:1]).max() > 1e-4: continue
        j = int(b['name'][5:]); w = np.radians(1.5 + 2.5 * min(1, j / 8)) * np.sin(t - .45 * j - (b['name'][0] == 'R')); v = .5 * w * np.cos(j * .1); h = np.stack([np.zeros(n), np.sin(v / 2), np.sin(w / 2), np.sqrt(1 - np.sin(v / 2) ** 2 - np.sin(w / 2) ** 2)], 1)
        a = np.broadcast_to(q, (n, 4)) / np.linalg.norm(q[0]); x, y, z, o = a.T; X, Y, Z, O = h.T
        out[i] = (s, np.stack([o * X + x * O + y * Z - z * Y, o * Y - x * Z + y * O + z * X, o * Z + x * Y - y * X + z * O, o * O - x * X - y * Y - z * Z], 1), p)
    return out
def sample_all(mo):
    n = mo['frames'] + 1; frames = list(range(n)); out = []
    for i, b in enumerate(bones):
        m = mo['bones'].get(b['name']); s0, q0, t0 = rest[i]
        if not m and SHIELD and number in RIBBONS and idle['bones'].get(b['name']): # the game moves them itself; here they move as while it waits
            at_idle = np.round(np.linspace(0, idle['frames'], n)).astype(int); m = tuple(None if x is None else np.asarray(x)[at_idle] for x in idle['bones'][b['name']])
        if tag == 1306 and mo is bank(6)[3] and re.search('(?i)arm|hand|finger|ring', b['name']) and idle['bones'].get(b['name']): # Hoopa's hands go through its rings when it runs; here they float along as while it waits
            at_idle = np.round(np.linspace(0, idle['frames'], n)).astype(int); m = tuple(None if x is None else np.asarray(x)[at_idle] for x in idle['bones'][b['name']])
        if m and SHIELD: # samples already
            s, q, t = (np.tile(d, (n, 1)) if x is None else x for x, d in zip(m, rest[i])); t = t * UNIT if m[2] is not None else t; q = q.copy()
            for k in range(1, n):
                if q[k] @ q[k - 1] < 0: q[k] = -q[k]
            out.append((s, q, t)); continue
        if not m: out.append((np.tile(s0, (n, 1)), np.tile(q0, (n, 1)), np.tile(t0, (n, 1)))); continue
        tr = m['tracks']; ev = lambda k, d: np.array(gfmotion.evaluate_timeline(tr[k], frames, d))
        s = np.stack([ev(k, b['scale'][k]) for k in range(3)], 1); t = np.stack([ev(6 + k, b['translation'][k]) for k in range(3)], 1) * UNIT
        if not any(tr[3:6]): q = np.tile(q0, (n, 1))
        else:
            r = np.stack([ev(3 + k, 0.0 if m['is_axis_angle'] else b['rotation'][k]) for k in range(3)], 1)
            if m['is_axis_angle']:
                a = np.linalg.norm(r, axis=1, keepdims=True); q = np.c_[r * np.sinc(a / np.pi), np.cos(a)]
            else: q = np.array([quat(euler(x)) for x in r])
        for k in range(1, n):
            if q[k] @ q[k - 1] < 0: q[k] = -q[k]
        out.append((s, q, t))
    return out
NOCLIP = '%d_%d' % (tag, pair_no) in open(HERE + '/noclip.txt').read().split() # only these: many others are meant to be partly in the ground
def boxes_of(sm, count):
    boxes = []
    for k in range(count):
        M = np.stack([w @ inv for w, inv in zip(pose([(s[k], q[k], t[k]) for s, q, t in sm]), inverse)])
        p = np.einsum('vb,bij,vj->vi', W, M[:, :3], homogeneous)
        if NOCLIP and (tiny := np.linalg.norm(M[:, :3, 0], axis=1) < .02).any() and (seen := W[:, tiny].sum(1) < .5).any(): p = p[seen] # hidden parts are dots somewhere, also under the ground
        boxes.append(np.r_[p.min(0), p.max(0)])
    return np.array(boxes)
def on_the_spot(sm, boxes):
    """Some run away from their place, Wooloo rolls: here the game itself moves them, so that a loop has to end where it began"""
    a, b = boxes[0], boxes[-1]; way = ((b[:3] + b[3:]) - (a[:3] + a[3:])) / 2 * (1, 0, 1); size = max(a[3] - a[0], a[5] - a[2]); far = np.abs(way).max() / size
    if far < .08: return sm, boxes, far
    n = len(boxes); shift = np.linspace(0, 1, n)[:, None] * way; print('  stays in its place now: it went %.2f of its length' % far)
    return [(s, q, t - shift if parent[i] < 0 else t) for i, (s, q, t) in enumerate(sm)], boxes - np.c_[shift, shift], far
RUNS = {l.split()[0]: l.split()[1] for l in open(HERE + '/runs.txt') if l.strip() and l[0] != '#'}
RISE = {l.split()[0]: float(l.split()[2]) for l in open(HERE + '/runs.txt') if len(l.split()) == 3 and l[0] != '#'}
def middle(sm, count):
    y = []
    for k in range(0, count, max(1, count // 12)):
        M = np.stack([w @ inv for w, inv in zip(pose([(s[k], q[k], t[k]) for s, q, t in sm]), inverse)]); y.append(np.einsum('vb,bj,vj->v', W, M[:, 1], homogeneous).mean())
    return float(np.mean(y))
def off_the_ground(sm, boxes):
    """Those that float or fly run around zero in the newer games, which lift them by themselves: here half of them would be in the ground"""
    idle, _ = motion('wait'); size = sample(idle); size = boxes_of(size, 1)[0]; size = size + HOVER * np.array([0, 1, 0, 0, 1, 0]); tall = size[4] - min(size[1], 0); lowest = boxes[:, 1].min()
    way = RUNS.get('%d_%d' % (tag, pair_no))
    if way == 'stay': return sm, boxes
    if way == 'near': up = np.array([0, RISE.get('%d_%d' % (tag, pair_no), .12) * tall - lowest, 0]); return [(s, q, t + up if parent[i] < 0 else t) for i, (s, q, t) in enumerate(sm)], boxes + np.r_[up, up] # a flyer that waits on the ground
    if way == 'level': # its body as high as while it waits
        rest_sm = sample(idle); n = idle['frames'] + 1; up = middle(rest_sm, n) + HOVER - middle(sm, len(boxes)) - (boxes[0, 1] - boxes_of(sm, 1)[0, 1]); up = np.array([0, max(up, .01 * tall - lowest), 0]); return [(s, q, t + up if parent[i] < 0 else t) for i, (s, q, t) in enumerate(sm)], boxes + np.r_[up, up]
    if not (SHIELD and AIR_RUN) and (number == 88 or lowest > -.08 * tall or lowest > size[1] - .08 * tall): return sm, boxes # Grimer's mud
    lift = max(size[1], (.12 if SHIELD and AIR_RUN else .03) * tall) - lowest; print('  flies: lifted by %.2f of its height' % (lift / tall)); up = np.array([0, lift, 0])
    return [(s, q, t + up if parent[i] < 0 else t) for i, (s, q, t) in enumerate(sm)], boxes + np.r_[up, up]
HOVER = 0.0; HANGING = os.path.exists(HERE + '/HANGING') # off since 2026-12-27 by the user's wish: it also lifted those whose idle motion stands on its feet (Murkrow), all have to be looked at one by one; `touch HANGING` turns it on
STANDS = {'402_0', '402_1', '487_0', '150_0', '386_0', '386_1', '386_2', '386_3', '644_0', '1307_0', '741_0', '1308_0', '1309_0', '1310_0'} # Kricketune, Giratina, Mewtwo, Deoxys, Zekrom, Decidueye of Hisui and Oricorio stand on the ground, whatever the settings of Violet and Z-A say
if HANGING and SHIELD and not (os.path.exists(HERE + '/MEASURE')): # those that hang in the air: the games of the Switch lift them by a height of their own settings, their motions stay on the ground
    import fb; from hovers import height as hover_height
    metres = hover_height(sh) if (ZA or GEN9) and '%d_%d' % (tag, pair_no) not in STANDS else 0; HOVER = metres * 100 * UNIT
    if not metres and '%d_%d' % (tag, pair_no) in (kept := json.load(open(HERE + '/hover.json'))): idle_boxes = boxes_of(sample(motion('wait')[0]), motion('wait')[0]['frames'] + 1); idle_box = np.r_[idle_boxes.min(0)[:3], idle_boxes.max(0)[3:]]; HOVER = kept['%d_%d' % (tag, pair_no)] * (idle_box[4] - idle_box[1])
    if HOVER: print('hangs in the air: %.2f, by %s' % (HOVER, 'its settings' if metres else 'the motions of Ultra Sun'))
MORE = {l.split()[0]: float(l.split()[2]) * 100 * UNIT for l in open(HERE + '/lifts.txt') if len(l.split()) > 2 and l[0] != '#'}.get('%d_%d' % (tag, pair_no), 0)
LIFT = {l.split()[0]: float(l.split()[1]) for l in open(HERE + '/lifts.txt') if l.strip() and l[0] != '#'}.get('%d_%d' % (tag, pair_no), 0)
if MORE and not LIFT: HOVER = MORE # claws in the ground
elif LIFT or SHIELD and AIR: # the height of the game's own settings, at least so high that nothing touches the ground while it waits
    air_box = boxes_of(sample(motion('wait')[0]), motion('wait')[0]['frames'] + 1); HOVER = max(min((hover_height(sh) if (ZA or GEN9) and not 0 < LIFT < .1 else 0) * 100 * UNIT, 2 * (air_box[:, 4] - air_box[:, 1]).mean() if LIFT else 1e9), min(.08, LIFT or 1) * (air_box[:, 4].max() - air_box[:, 1].min()) - air_box[:, 1].min(), min(LIFT * (air_box[:, 4] - air_box[:, 1]).mean(), 100 * UNIT) - np.median(air_box[:, 1]) if LIFT else 0) + MORE; print('flies: %.2f above the ground' % HOVER)
def in_the_air(sm, boxes, faints):
    n = len(boxes); fell = faints; up = np.full(n, HOVER)
    if (LIFT or SHIELD and AIR) and faints: up = HOVER + (-boxes[-1][1] - HOVER) * np.clip((np.arange(n) / max(n - 1, 1) - .15) / .4, 0, 1) ** 2; faints = False # what it falls ends on the ground
    if faints and boxes[-1][1] > -.5 * HOVER: up = HOVER * (1 - np.clip((np.arange(n) / max(n - 1, 1) - .15) / .4, 0, 1) ** 2) # it falls to the ground
    if not fell and NOCLIP: # an attack that dives through the ground is lifted for as long as it would, softly
        deep = np.maximum(0, (.01 if low_wait > 0 or HOVER else 0) * np.median(boxes[:, 4] - boxes[:, 1]) - boxes[:, 1] - up)
        if deep.max() > 0: wide = np.array([deep[max(0, i - 6):i + 7].max() for i in range(n)]); k = np.hanning(9)[1:-1]; soft = np.convolve(np.pad(wide, 3, 'edge'), k / k.sum(), 'valid'); up = up + np.maximum(soft, deep); print('  lifted by up to %.1f where it would go through the ground' % deep.max())
    y = np.c_[np.zeros(n), up, np.zeros(n)]; return [(s, q, t + y if parent[i] < 0 else t) for i, (s, q, t) in enumerate(sm)], boxes + np.c_[y, y]
if os.path.exists(HERE + '/MEASURE'):
    for kind in ('run', 'wait'):
        mo, key = motion(kind); sm = sample(mo); n = mo['frames'] + 1; ends = [(s[[0, -1]], q[[0, -1]], t[[0, -1]]) for s, q, t in sm]; print('WAY', number, kind, key, '%.3f' % on_the_spot(ends, boxes_of(ends, 2))[2])
    sys.exit()
wait_box = boxes_of(sample(motion('wait')[0]), motion('wait')[0]['frames'] + 1); low_wait = wait_box[:, 1].min() - .02 * (wait_box[:, 4].max() - wait_box[:, 1].min())
if NOCLIP and not HOVER and np.median(wait_box[:, 1]) < 0: HOVER = -np.median(wait_box[:, 1]); print('stands %.2f higher' % HOVER)
animations, box_keys, sampled = [], [], {}
for a in old['anims']:
    kind = a['name'].split('|')[-1]
    if kind.startswith('tx_'): animations.append((a, None, None)); box_keys.append(None); continue
    mo, key = motion(kind)
    if key not in sampled:
        sm = sample(mo); boxes = boxes_of(sm, mo['frames'] + 1)
        if HOVER: sm, boxes = in_the_air(sm, boxes, key == (4, 17))
        elif NOCLIP and key != (4, 17) and key != (6, 3): sm, boxes = in_the_air(sm, boxes, False) # its motions are in the air already
        if key == (6, 3): sm, boxes, _ = on_the_spot(sm, boxes); sm, boxes = off_the_ground(sm, boxes)
        if key == (6, 3) and NOCLIP and not HOVER: sm, boxes = in_the_air(sm, boxes, False)
        sampled[key] = (sm, boxes)
    animations.append((a, mo, key)); box_keys.append(sampled[key][1])
    print(f"  {kind:10} <- bank {key[0]} motion {key[1]}, {mo['frames']} frames, height {sampled[key][1][:,4].max():.1f}, lowest {sampled[key][1][:,1].min():.1f} to {sampled[key][1][:,1].max():.1f}")
wait_box = next(b for b, a in zip(box_keys, animations) if a[1])
low, high = wait_box.min(0)[:3], wait_box.max(0)[3:]
# Violet and Z-A close the eyes with bones, in a motion of its own: {bone: (as it waits, shut)}, for the game's own winking
LIDS = {}; eye = None
if SHIELD and (ZA or GEN9) and (eye := next(filter(None, (sh.p.motion(d + '8000_eye01') for d in '021')), None)): # 2 and 1: of those that fly and swim
    waits = sample(motion('wait')[0]); shut = sample(eye); turn = lambda a, b: 2 * np.arccos(np.clip(abs((a * b).sum(-1)) / np.linalg.norm(a, axis=-1) / np.linalg.norm(b, axis=-1), 0, 1))
    lids = '(?i)eyelid' if any('yelid' in b['name'] for b in bones) else '(?i)eye(brow|ball)' # Drampa, Melmetal and Mega Rayquaza have others
    far = {i: turn(q, q[0]) + 4 * np.abs(s - s[0]).max(1) + np.abs(t - t[0]).max(1) / max(1e-6, .02 * high[1]) for i, (s, q, t) in enumerate(shut) if re.search(lids, bones[i]['name'])}
    if far and sum(far.values()).max() > .05:
        at_shut = int(sum(far.values()).argmax())
        for i, f in far.items():
            if f[at_shut] > .01: a, b = ([x[min(k, len(x) - 1)] for x in m] for m, k in ((waits[i], 0), (shut[i], at_shut))); b[1] = b[1] * (1 if a[1] @ b[1] >= 0 else -1); LIDS[i] = (a, b)
        print('  winks with', len(LIDS), 'bones')

have = {a['name'].split('|')[-1] for a, *_ in animations}
if number > 493 and (LIDS or (any(sh.sheet(n, eye) is not None or len(getattr(sh, 'lids', {}).get(n, ())) > 1 for n in materials) if GEN9 or ZA else any('Eye' in n for n in materials))): # the stand-in may not wink: behind the others, newmons.py enters their numbers in the table
    for x in ('tx_wink', 'tx_sleep', 'tx_wakeup'):
        if x not in have: animations.append((dict(old['anims'][0], name=x), None, None)); box_keys.append(None); print('  adds', x)
changing = None
if not SHIELD and not ZA and slot.get('shiny_constants'):
    import tevnp
    try: changing = tevnp.Painter(slot, gf)
    except Exception as e: print('  shiny constants left out:', e)
def build(shiny):
    f = File(); f.room(0x40); f.add(b'\0' * 32); shift = {(a, k): np.array(by) for a, k, by in slot.get('shiny_constants') or ()} if shiny else {}
    # textures
    tex = sh.pictures(shiny) if SHIELD else {t['name']: np.frombuffer(bytes(t['rgba']), np.uint8).reshape(t['height'], t['width'], 4).copy() for t in map(gftexture.read_gftexture, slot['shiny_tex_pc' if shiny else 'normal_tex_pc']) if t}
    if number == 805 and not SHIELD: # Stakataka: the light in the gaps is a picture of its own
        e, l, k = (tex['pm0884_00_%s.tga' % x] for x in ('Eye1', 'EyeInc', 'EyeIncMask')); h, w = l.shape[:2]; fit = lambda x: x[(np.arange(h) * x.shape[0] // h)[:, None], np.arange(w) * x.shape[1] // w].astype(float); c = fit(e); m = fit(k)[..., :1] / 255; c[..., :3] = c[..., :3] * (1 - m) + np.clip(fit(l)[..., :3] * 1.35, 0, 255) * m; tex['pm0884_00_Eye1.tga'] = c.round().astype(np.uint8)
    if number == 584 and not SHIELD: e = tex['pm0584_00_Eye1.tga']; h, w = (x // 2 for x in e.shape[:2]); e[h + h // 2:, w:] = e[h + h // 2:, :w] # its attack passes the unused red square
    if tag == 92 and not SHIELD: tex.update({'gas %d' % k: gas.picture(k) for k in range(len(gas.LAYERS))})
    tex.setdefault('', np.full((8, 8, 4), (215, 215, 215, 110), np.uint8)) # smoke without a picture
    if SATURATION != 1: # the 3DS adds colour in its shaders
        for n in {m['tex_coords'][0]['name'] for k, m in materials.items() if not k.startswith('Fire') and m['tex_coords']}:
            if n in tex: c = tex[n][..., :3].astype(float); y = c @ (.299, .587, .114); tex[n][..., :3] = np.clip(GAIN * (y[..., None] + (c - y[..., None]) * SATURATION), 0, 255).round()
    painted = {}
    for n, s in iris.items(): # painted into the picture of the eye that lies under it, so that a closed eye hides it. The iris's third picture holds where the eye is open
        units = materials[n]['tex_coords']; hole = units[2]['name'] if len(units) > 2 and units[2]['name'] in tex and tex[units[2]['name']][..., 3].min() < 128 else None
        under = next((o['name'] for _, o in subs if 'Eye' in o['name'] and hole and hole in [t['name'] for t in materials[o['name']]['tex_coords'][1:]]), None) \
            or next((o['name'] for _, o in subs if 'Eye' in o['name'] and np.linalg.norm(np.array(o['positions'])[:, None, :3] - np.array(s['positions'])[None, :, :3], axis=2).min(0).max() < 1), None)
        if not under and n not in own or units[0]['name'] not in tex: print('iris without an eye', n); continue
        under = n[4:] if n in own else under; sheet = materials[under]['tex_coords'][0]['name']; i = tex[units[0]['name']]
        if sheet not in painted: e = tex[sheet]; painted[sheet] = [np.repeat(np.repeat(e, 2, 0), 2, 1).astype(float), np.zeros((e.shape[0] * 2, e.shape[1] * 2), bool)]
        big, done = painted[sheet]; done = painted.setdefault('own ' + sheet, [big, done.copy()])[1] if n in own else done; H, WW = big.shape[:2]; X, Y = np.meshgrid((np.arange(WW) + .5) / WW, 1 - (np.arange(H) + .5) / H)
        sc, tr = cell(under, idle, 0); si, ti = cell(n, idle, 0); uv0 = np.array(s['uv0'])[:, :2]; lo, hi = uv0.min(0) - .004, uv0.max(0) + .004
        def read(t, u, v): # a picture at texture coordinates, between its points
            x = (u % 1) * t.shape[1] - .5; y = (1 - v % 1) * t.shape[0] - .5; x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int); fx, fy = (x - x0)[..., None], (y - y0)[..., None]
            g = lambda a, b: t[np.clip(b, 0, t.shape[0] - 1), a % t.shape[1]].astype(float)
            return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy
        for du, dv in [(a, b) for a in (0, -.5) for b in (0, .25, .5, .75)]: # the faces of the sheet; the opening moves with them, the iris stays
            for flip in ((1, -1) if materials[under]['tex_coords'][0]['wrap_u'] == 3 else (1,)):
                period = 2 if materials[under]['tex_coords'][0]['wrap_u'] == 3 else 1
                u = flip * X / sc[0] + tr[0] + du; v = Y / sc[1] + tr[1] + dv; pu, pv = abs(period / sc[0]), abs(1 / sc[1])
                u = u - np.floor((u - lo[0]) / pu) * pu; v = v - np.floor((v - lo[1]) / pv) * pv; here = (u <= hi[0]) & (v <= hi[1]) & ~done
                if not here.any(): continue
                u, v = u[here], v[here]; c = read(i, si[0] * (u - ti[0]), si[1] * (v - ti[1])); a = c[:, 3] / 255
                if hole: t = units[2]; a = a * read(tex[hole], t['scale'][0] * (u - t['translation'][0] - du), t['scale'][1] * (v - t['translation'][1] - dv))[:, 3] / 255
                else: a = a * np.clip((big[here][:, :3].min(1) - 150) / 60, 0, 1)
                if hole and units[1]['name'] in tex and tex[units[1]['name']][..., 3].min() < 128: a = np.minimum(a, a * 0 + read(tex[units[1]['name']], si[0] * (u - ti[0]), si[1] * (v - ti[1]))[:, 3] / 255)
                big[here, :3] = big[here, :3] * (1 - a[:, None]) + c[:, :3] * a[:, None]; done |= here
    for sheet, (big, _) in [p for p in painted.items() if not p[0].startswith('own ')]: tex[sheet] = big.round().astype(np.uint8)
    look = dict(materials)
    if changing and changing.change:
        for n in changing.change:
            if n not in tris or n in baked or 'FireSten' in n or n in ball or not materials[n]['tex_coords'] or materials[n]['tex_coords'][0]['name'] not in tex: continue
            old = tex[materials[n]['tex_coords'][0]['name']]; new = changing.colour(n, old, shiny)
            if new is not None: tex['stages ' + n] = new; look[n] = dict(materials[n], tex_coords=[dict(materials[n]['tex_coords'][0], name='stages ' + n)] + materials[n]['tex_coords'][1:])
    GXWRAP = {0: 0, 1: 0, 2: 1, 3: 2}; made, mats = {}, {}
    for n in tris:
        if n in baked:
            shape, body, flick, glow = flame(n, tex, shift); col, v = baked[n]; parts = 'flame ' + ' '.join(t['name'] for t in materials[n]['tex_coords'][:2]); tex[parts] = shape; tex['body ' + n] = body
            m = dict(look[n], blend_enabled=True, tex_coords=[dict(name=parts, wrap_u=2, wrap_v=2)])
        elif n in ball:
            t = tex[look[n]['tex_coords'][0]['name']][..., :3]; q = where_ball[n]; k = t[((1 - q[:, 1] % 1) * t.shape[0]).astype(int) % t.shape[0], (q[:, 0] % 1 * t.shape[1]).astype(int) % t.shape[1]].astype(float); k = k[k.sum(1) >= np.median(k.sum(1))].mean(0)
            e = tex[ball[n]].copy(); e[..., :3] = np.clip((e[..., :3].mean(2, keepdims=True).astype(float) - 95) * 8, 12, 236) if number in (46, 347) else e[..., :3]; e[..., :3] = e[..., :3] * k / 255; e[..., 3] = 255; m = dict(look[n], tex_coords=[dict(name='ball ' + n, wrap_u=0, wrap_v=0)]); tex['ball ' + n] = e
        elif number == 378 and n.startswith('BodyC'): # Regice's eyes glow by themselves
            m = look[n]; tc = dict(m['tex_coords'][0]); e = tex[tc['name']].copy(); k = tex[m['tex_coords'][1]['name']][..., :1] / 255.; e[..., :3] = e[..., :3] * (1 - k) + np.array((255, 214, 50)) * k; tc['name'] = 'glow ' + n; tex[tc['name']] = e; m = dict(m, tex_coords=[tc])
        elif n in spotted: m = look[n]; tc = dict(m['tex_coords'][0], wrap_u=0, wrap_v=0); e = spots.picture(tex[tc['name']], tex[m['tex_coords'][1]['name']]); tc['name'] = 'spot ' + n; m = dict(m, tex_coords=[tc]); tex[tc['name']] = e
        elif n in adds: # light that is added: its brightness becomes the cover
            m = look[n]; tc = dict(m['tex_coords'][0]); e = tex[tc['name']].astype(float); a = e[..., :3].max(2); e[..., :3] *= 255 / np.maximum(a, 1)[..., None]; e[..., 3] = a * .85; tc['name'] = 'add ' + n; m = dict(m, tex_coords=[tc]); tex[tc['name']] = e.clip(0, 255).astype(np.uint8)
        elif n in wings:
            m = look[n]; tc = dict(m['tex_coords'][0]); e = tex[tc['name']].copy(); k = tex.get(m['tex_coords'][1]['name'])
            if m['blend_enabled'] and k is not None and m['tex_coords'][1]['name'] != 'DummyTex.tga' and n in wings: y = (np.arange(e.shape[0]) * k.shape[0] // e.shape[0])[:, None]; x = np.arange(e.shape[1]) * k.shape[1] // e.shape[1]; e[..., 3] = (e[..., 3] / 255. * k[y, x, 3] / 255. * k[y, x, :3].mean(-1)).clip(60, 255)
            tc['name'] = 'wing ' + n; m = dict(m, tex_coords=[tc]); tex[tc['name']] = e
        elif n in shell: m = look[n]; tc = dict(m['tex_coords'][0]); e = tex[tc['name']].copy(); e[..., 3] = 80; tc['name'] = 'shell ' + n; m = dict(m, tex_coords=[tc]); tex[tc['name']] = e
        elif n in late: m = look[n]; tc = dict(m['tex_coords'][0]); e = tex[tc['name']].copy(); e[..., 3] = 255; tc['name'] = 'late ' + n; m = dict(m, tex_coords=[tc]); tex[tc['name']] = e
        else: m = look[n]
        tc = m['tex_coords'][0]; key = (tc['name'], tc['wrap_u'], tc['wrap_v'], bool(m['blend_enabled']))
        if key not in made: made[key] = texture(f, tex[tc['name']], GXWRAP[tc['wrap_u']], GXWRAP[tc['wrap_v']], key[3])
        uv = f.add(bytes.fromhex('01040005') + struct.pack('>5f', *(spots.step(n) if n in spotted else (0, 0)), 0, 1, 1)); stage = f.add(bytes.fromhex('0000ffff00000000')); keys = 0
        if 'Eye' in n:
            sc, tr = cell(n, idle, 0); L = []
            grid = 1 if not (GEN9 or ZA) or len(getattr(sh, 'lids', {}).get(n, ())) > 1 else np.array(sc)
            def moves(length, times, cells):
                d = np.array([(-sc[0] * (c[0] - tr[0]), sc[1] * (c[1] - tr[1])) for c in cells])
                return [(20, 1, 0, 0, track(f, times, d[:, :1], length, 0, 1, True)), (20, 2, 0, 0, track(f, times, d[:, 1:], length, 0, 1, True))]
            lids = getattr(sh, 'lids', {}).get(n, ()) if SHIELD else ()
            SHUT, HALF = (tr, tr) if GEN9 or ZA else (tr + (0, .5), tr + (0, .25)) # from 891 on the lids are bones
            if len(lids) > 1: # but for those whose lids are pictures: the positions with the lids closest together
                gap = np.maximum(0, lids[:, 5]) + np.maximum(0, -lids[:, 10]); shut = int(gap.argmin()); half = int(np.abs(gap - (gap[0] + gap[shut]) / 2).argmin()); SHUT, HALF = (tr + (0, shut), tr + (0, half)) if gap[shut] < .06 and gap[shut] < gap[0] - .03 else (tr, tr)
            sheet = sh.sheet(n, eye) if GEN9 or ZA else None
            if sheet is not None: # drawings beside and below each other: the blink of the source game says which are half and shut
                new = [x for i, x in enumerate(map(tuple, np.round(sheet * 4) / 4)) if x != tuple(np.round(sheet[0] * 4) / 4)]; new = list(dict.fromkeys(new)); there = lambda x: np.array((-x[0] / sc[0], x[1] / sc[1]))
                if new: HALF, SHUT = there(new[0]), there(new[-1])
                if new and np.abs(SHUT - tr).max() < .01: HALF = SHUT # it waits with its eyes shut
                print('  eyes of', n, 'half and shut at', new[:1] + new[-1:])
            for k, (a, mo, _) in enumerate(animations):
                kind = a['name'].split('|')[-1]
                if mo:
                    c = [cell(n, mo, x)[1] for x in range(mo['frames'] + 1)]; keep = [0] + [x for x in range(1, len(c)) if np.abs(c[x] - c[x - 1]).max() > .1]
                    snap = lambda v: tr + np.round((v - tr) * (2, 4) * grid) / (2, 4) / grid
                    L.append((k, mo['frames'] / FPS, moves(mo['frames'] / FPS, [x / FPS for x in keep], [snap(c[x]) for x in keep])))
                elif kind == 'tx_wink': L.append((k, .2, moves(.2, [0, .05, .15], [HALF, SHUT, tr])))
                elif kind == 'tx_sleep': L.append((k, .2, moves(.2, [0, .1], [HALF, SHUT])))
                else: L.append((k, .2, moves(.2, [0, .1], [HALF, tr])))
            if len(lids) > 1: print('  lids of', n, len(lids), 'gap', gap.round(2), 'shut', shut, 'half', half, [(k, animations[k][0]['name'].split('|')[-1], len(animations[k][1]['places']) if animations[k][1] else None, len(L[j][2])) for j, (k, _, _) in enumerate(L)])
            keys = keyframes(f, L)
        more = b''
        if n in baked: # picture 1: the colours along the flame; picture 2: the flicker
            g = body.tobytes(); made[g] = made.get(g) or texture(f, body, 0, 0, True); pictures = [made[key], made[g]]; places = [uv, f.add(bytes.fromhex('01050005') + struct.pack('>5f', 0, 0, 0, 1, 1))]; stages = ['0000ffff01010000', '0202ffff00000000']
            if flick is not None:
                g = flick.tobytes(); made[g] = made.get(g) or texture(f, flick, 1, 1, False); pictures.append(made[g]); sc = materials[col]['tex_coords'][0]['scale']; size = sc
                places.append(f.add(bytes.fromhex('01050005') + struct.pack('>5f', 0, 0, 0, *size))); stages.append('0204ffff02020c00'); more = bytes(int(x * 255) for x in glow) + b'\xff'
            uv, stage = places[0], f.add(bytes.fromhex(stages[0])); L = []; w = speed(col, 0) if col else None
            for no, (a, mo, _) in enumerate(animations): # whole numbers of repeats, so that nothing jumps when the animation starts again
                if not mo: continue
                length = mo['frames'] / FPS; go = lambda slot_no, comp, per_s: (20, comp, slot_no, 0, track(f, [0, length], [0, (round(per_s * length) or math.copysign(1, per_s)) if per_s else 0], length, 0, 1))
                ch = [go(0, 1, -v[0]), go(0, 2, v[1])]
                if flick is not None: w = w or (.3, .75); ch += [go(2, 1, -w[0]), go(2, 2, w[1])]
                L.append((no, length, ch))
            keys = keyframes(f, L)
        b = f.room(0x8C); f.put(b, 'I', f.name(name + '_' + n)); f.put(b + 0x18, 'I', made[key]); f.put(b + 0x2C, 'I', uv); f.put(b + 0x40, 'I', stage)
        f.d[b + 0x54:b + 0x68] = bytes.fromhex('0000000000000101' '01e90000808080ffccccccff'); f.d[b + 0x60:b + 0x68] = b'\xff' * 8 if n in baked or n in adds else b'\xc0\xc0\xc0\xff\xff\xff\xff\xff' if n in wings else f.d[b + 0x60:b + 0x68]; f.put(b + 0x68, 'f', 0.015)
        f.d[b + 0x6C:b + 0x7C] = bytes.fromhex('ff00ff00000000ffff00ff00000000ff'); f.put(b + 0x7C, 'f', 50.0); f.d[b + 0x80:b + 0x84] = b'\xff' * 4; f.put(b + 0x84, 'I', keys); mats[n] = b
        if n in baked:
            f.put(b + 0x18, '%dI' % len(pictures), *pictures); f.put(b + 0x2C, '%dI' % len(places), *places); f.put(b + 0x40, '%dI' % len(stages), *[stage] + [f.add(bytes.fromhex(x)) for x in stages[1:]])
            if not smoky(col) and 'ghos' not in shader[n]: f.d[b + 0x55:b + 0x58] = bytes(int(x) for x in body[16:56, 0, :3].mean(0).clip(1, 255)) # the light it gives, for ray tracing
            f.d[b + 4:b + 4 + len(more)] = more; f.d[b + 0x58:b + 0x60] = bytes((bool(more), 0, len(pictures), len(places), len(stages), 0xCB, 0, 0)); f.d[b + 0x64:b + 0x68] = b'\xb8\xb8\xb8\xff'; f.d[b + 0x6E:b + 0x74] = b'\x01\x01\x40\x40\x40\xff' if smoky(col_of(n)) else b'\x01\x01\xa8\xa8\xa8\xff'
        elif 'Fire' in shader[n]:
            e = tex[tc['name']].reshape(-1, 4)[:, :3].astype(float); e = e[e.max(1) >= np.quantile(e.max(1), .6)].mean(0); f.d[b + 0x55:b + 0x58] = bytes(int(x) for x in e.clip(1, 255))
            f.d[b + 0x5D] = 0xCB; f.d[b + 0x64:b + 0x68] = b'\x70\x70\x70\xff'; f.d[b + 0x6E:b + 0x74] = b'\x00\x00\xb0\xb0\xb0\xff' # glows as well
    glass = f.add(bytes.fromhex('0104050001010100030007000000000200000000' '0000000000000000')); solid = f.add(bytes.fromhex('0104050001010101030007000000000200000000' '0000000000000000'))
    # the model
    va = f.add(np.c_[P, N].astype('>f4').tobytes(), 32); ua = f.add(np.array(uvs).astype('>f4').tobytes(), 32); assert len(uvs) < 65536 and len(P) < 65536
    half = lambda rows: f.add(b''.join(struct.pack('>%dH' % len(r), *r) for r in rows)) if rows else 0
    j = lambda b: ids[b]
    w = f.pack('H2xIH2xIIH2xI', len(singles), half([(c, j(b)) for c, b in singles]), len(pairs), half([(c, j(a), j(b)) for c, a, b in pairs]), half([(x,) for x in pair_w]), len(extra), half([(i, j(a), j(b) if b != 0xFFFF else b, x, y) for i, a, b, x, y in extra]))
    boxes = b''.join(struct.pack('>HBBI', len(b if b is not None else wait_box), 30, 0, f.add((b if b is not None else wait_box).astype('>f4').tobytes())) for b in box_keys)
    box = f.pack('6fH2xI', *low, *high, len(box_keys), f.add(boxes)); nxt = 0
    backwards = sorted(tris, key=lambda n: (materials[n]['blend_enabled'] or n in baked, materials[n]['render_layer'], materials[n]['render_priority']), reverse=True); drawn = backwards[::-1]
    for n in backwards:
        dl = bytearray(); T = tris[n]; count = 0
        for k in range(0, len(T), 20000):
            part = T[k:k + 20000]; dl += struct.pack('>BH', 0x90, 3 * len(part)); count += 1
            dl += np.array([[place[a], place[a], x, x, place[b], place[b], y, y, place[c], place[c], z, z] if n in baked else [place[a], place[a], x, place[b], place[b], y, place[c], place[c], z] for a, b, c, x, y, z in part], '>u2').tobytes()
        dl += bytes(-len(dl) % 32); lists = b''.join(bytes(x) for x in ((9, 1, 4, 0, 3, 24, 0, 0), (10, 0, 4, 0, 3, 24, 0, 0), (13, 1, 4, 0, 3, 8, 0, 0)) + ((14, 1, 4, 0, 3, 8, 0, 0),) * (n in baked)) + bytes((255, 0, 0, 0, 0, 0, 0, 0)) * (20 - (n in baked)) + bytes(4)
        blend = materials[n]['blend_enabled'] or n in baked
        nxt = f.pack('IIIH2xIIIII', 0 if blend else 1, (solid if materials[n]['depth_write'] and n not in baked else glass) if blend else 0, mats[n], count, f.add(lists), f.add(bytes(dl), 32), len(dl), nxt, 0)
    second = f.add(np.array([along.get(i, (0, 0)) for i in range(len(uvs))]).astype('>f4').tobytes(), 32) if baked else 0
    uvl = f.pack('IH2x' * (1 + bool(baked)), *(ua, len(uvs), second, len(uvs))[:2 + 2 * bool(baked)]); model = f.pack('4H7I', 2560, len(P), 0, 1 + bool(baked), va, w, 0, uvl, nxt, box, 0)
    # nodes
    nodes = {}; kids = {}
    def add(index, p, kind, label, t=None, r=None, s=None, anim=0, size=0.0, more=b''):
        v = lambda x: f.pack('3f', *x) if x is not None else 0
        tt, rr, ss = v(t), v(r), v(s); o = f.pack('IIHHIIIIfIIII', kind, f.name(label), index, 0x18, tt, rr, ss, 0, size, anim, 0, 0, 0) ; f.d += more
        nodes[index] = o; kids.setdefault(p, []).append(index)
    # the camera's distance: its own for a Pokemon the game has, else what the game's 493 have on average for the size
    top = high[1]; width, length = high[0] - low[0], high[2] - low[2]; RADIUS = dict(ct_all=min(45, max(6, .06 * top + .328 * length + .095 * width + 3.6)), ct_bust=max(1.5, .141 * length + .053 * width + 1.68))
    same = number == stand_in and not own_form; before = next((n['_1c'] for l, n in special.items() if l == 'ct_all' and n['_1c']), 6); ratio = 1.0 if same else RADIUS['ct_all'] / before
    add(0, None, 0, name); add(ORIGIN, 0, 0, 'origin'); add(CENTER, ORIGIN, 0, 'center')
    for i, b in enumerate(bones):
        L = []; sized = any(np.abs(sampled[key][0][i][0] - rest[i][0]).max() > .002 for _, mo, key in animations if mo) # the game keeps the size of the motion before where one says nothing
        for k, (a, mo, key) in enumerate(animations):
            if not mo:
                if i in LIDS: # shut and open again, stays shut, opens
                    when, way = {'tx_wink': ((0, .06, .12, .2), (0, 1, 1, 0)), 'tx_sleep': ((0, .1, .2), (0, 1, 1)), 'tx_wakeup': ((0, .1, .2), (1, 0, 0))}[a['name'].split('|')[-1].replace('weakup', 'wakeup')]
                    L.append((k, .2, [(kind, 0, 0, form, track(f, when, np.array([LIDS[i][w][part] for w in way]), .2, 0, words)) for kind, form, part, words in ((0, 0, 2, 3), (1, 2, 1, 4), (2, 0, 0, 3))]))
                continue
            s, q, t = sampled[key][0][i]; times = np.arange(len(s)) / FPS; length = mo['frames'] / FPS; ch = []
            for kind, v, tol, r0 in ((0, t, .004, rest[i][2]), (2, s, .002, rest[i][0])):
                if np.abs(v - r0).max() > tol or kind == 0 or sized: ch.append((kind, 0, 0, 0, track(f, times, v, length, tol, 3)))
            ch.insert(1, (1, 0, 0, 2, track(f, times, q, length, .0008, 4))); L.append((k, length, ch))
        s, q, t = rest[i]; m = inverse[i]
        add(ids[i], ids[parent[i]] if parent[i] >= 0 else CENTER, 2, b['name'], t, to_euler(matrix(q)), s, keyframes(f, L), 0.0, struct.pack('>I3fI12fI', 8 if compensate[i] else 0, 0, 0, 0, 0, *m[:3].ravel(), 0))
    def first(*c): return next((at[n] for n in c if n in at), 0)
    hand, foot = (lambda s: first(s + 'FingerA1', s + 'Hand', s + 'ForeArm')), (lambda s: first(s + 'ToeB1', s + 'ToeA1', s + 'Toe', s + 'Foot'))
    head, chest, hip = first('Head', 'Neck', 'Spine2', 'Waist'), first('Spine2', 'Spine1', 'Waist'), first('Hips', 'Waist')
    eyes = np.array([p for _, s in subs if 'Eye' in s['name'] for p in s['positions']]) * UNIT; side = lambda k: (eyes[eyes[:, 0] * k > 0].mean(0) if len(eyes) and (eyes[:, 0] * k > 0).any() else None)
    skull = P[W[:, head] > .5]; crown = np.array([bind[head][0, 3], skull[:, 1].max(), bind[head][2, 3]]) if len(skull) else bind[head][:3, 3]
    where = {'ef_mouth': (first('Jaw2', 'Jaw1', 'Jaw', 'Head'), None), 'ef_leye': (head, side(1)), 'ef_reye': (head, side(-1)), 'ef_head': (head, crown), 'ct_bust_move': (chest, None), 'ef_damage': (chest, np.array([0, bind[chest][1, 3], P[W[:, chest] > .3][:, 2].max() if (W[:, chest] > .3).any() else 0])),
             'ef_lhand': (hand('L'), None), 'ef_rhand': (hand('R'), None), 'ef_lffoot': (foot('L'), None), 'ef_rffoot': (foot('R'), None), 'ef_lrfoot': (first('LFoot'), None), 'ef_rrfoot': (first('RFoot'), None), 'ef_o': (hip, None), 'ct_all_move': (hip, None)}
    middle = (low + high) / 2
    for label, n in special.items():
        size = n['_1c'] if same or not n['_1c'] else RADIUS.get(label.replace('_move', ''), n['_1c'] * ratio)
        if label in where:
            b, p = where[label]; p = bind[b][:3, 3] if p is None else p; local = inverse[b] @ affine(np.eye(3), p); add(n['index'], ids[b], 0, label, local[:3, 3], to_euler(local[:3, :3]), None, 0, size)
        elif label == 'ct_bust': add(n['index'], 0, 0, label, n['t'] if same and n['t'] else (0, max(bind[head][1, 3], top * .5), bind[head][2, 3] * .7), size=size)
        elif label == 'ct_all': add(n['index'], 0, 0, label, n['t'] if same and n['t'] else (0, (max(low[1], 0) + top) / 2, 0), size=size)
        elif n['t'] and label in ('direct_set', 'ef_hadou'): add(n['index'], 0, 0, label, [x * ratio for x in n['t']])
        else: add(n['index'], ids[chest], 0, label)
    add(skin_node['index'], 0, 3, 'skin', more=struct.pack('>3I', model, 0, 0))
    if hull: # a box on the waist for what asks for the body's volume
        a, b = low, high; c = np.array([(x, y, z) for x in (a[0]*.4, b[0]*.4) for y in (a[1], b[1]) for z in (a[2]*.4, b[2]*.4)]); q = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
        nn = [(-1,0,0), (1,0,0), (0,-1,0), (0,1,0), (0,0,-1), (0,0,1)]; fl = b''.join(struct.pack('>HBBI', i, 0, 4, f.pack('4H', *x)) for i, x in enumerate(q))
        va2, na2, fa = f.add(c.astype('>f4').tobytes()), f.pack('18f', *sum(nn, ())), f.add(fl); one = f.pack('HH', 8, ids[hip])
        add(hull['index'], 0, 6, 'skin_col', more=struct.pack('>3H2x4I', 2, 8, 6, va2, na2, fa, 0) + struct.pack('>H2xIH2xIIH2xI', 1, one, 0, 0, 0, 0, 0) + struct.pack('>3I', 0, box, 0))
    for i in spare: add(i, 0, 0, 'unused%d' % i)
    missing = [i for i in range(total) if i not in nodes]; assert not missing, missing
    for p, c in kids.items():
        if p is not None: f.put(nodes[p] + 0x24, 'I', nodes[c[0]])
        for a, b in zip(c, c[1:]): f.put(nodes[a] + 0x28, 'I', nodes[b])
    # animations and the lists at the start
    eye_ids = [i for i, n in enumerate(drawn) if 'Eye' in n]; fire_ids = [i for i, n in enumerate(drawn) if n in baked]; rows = b'' # numbers of the meshes in the order of the file, which is that of drawing
    for a, mo, key in animations:
        if mo:
            L = mo['frames'] / FPS; marks = (0.0, L) if key[0] != 4 or key[1] not in (8, 9, 12) else (round(L * .45, 3), round(L * .7, 3)); loop = a['b'][0]
        else: L = .2; marks = (0.0, L); loop = 0
        ids_now = eye_ids + fire_ids if mo else eye_ids; lst = half([(x,) for x in ids_now]) if ids_now else 0
        moved = [ids[i] for i in sorted(LIDS)] if not mo else [] # only these bones, the others go on
        rows += struct.pack('>I3fIIHHIIHH4BI', f.name(a['name'].split('|')[-1]), *marks, L, half([(x,) for x in moved]), lst, len(moved), len(ids_now) if lst else 0, 0, 0, 0, 0, loop, 1 if mo or moved else 0, 1, 0, 0)
    obj = f.pack('I4H4I', f.name(name), 0, total, len(animations), 0, f.add(rows), nodes[0], 0, 0)
    L = lambda v: f.pack('%dI' % len(v), *v) if v else 0
    f.d[:8] = bytes.fromhex('0100000400000000'); tl = sorted(set(made.values()))
    f.put(8, '4I4HIII', L([obj]), L(tl), L([glass, solid]), L(list(mats.values())), 1, len(tl), 2, len(mats), 0, 0, 0); f.align(32); return bytes(f.d)

files = [build(False), build(True)]
print(f"{name}: {len(bones)} bones, {len(P)} vertices, {sum(map(len, tris.values()))} triangles, {len(tris)} materials, {len(files[0])/1e6:.2f} MB, height {high[1]:.1f}")
# where the face is while waiting, for its icon: the animation, the centre, the size, and where it looks
wait_no, wait_key = next(((i, x[2]) for i, x in enumerate(animations) if x[1] and x[0]['name'].split('|')[-1] == 'wait'), next((i, x[2]) for i, x in enumerate(animations) if x[1]))
M = np.stack([w @ inv for w, inv in zip(pose([(S[min(2, len(S) - 1)], q[min(2, len(q) - 1)], t[min(2, len(t) - 1)]) for S, q, t in sampled[wait_key][0]]), inverse)]); placed = np.einsum('vb,bij,vj->vi', W, M[:, :3], homogeneous)
hb = next((at[n] for n in ('Head', 'Neck') if n in at), -1); skull = placed[W[:, hb] > .5] if hb >= 0 else placed; skull = skull if len(skull) > 50 else placed
eye_at = [np.array([p[:3] for p in s['positions']]) * UNIT for _, s in subs if 'Eye' in s['name']]
centre = M[hb][:3, :3] @ np.vstack(eye_at).mean(0) + M[hb][:3, 3] if eye_at else skull.mean(0); face = np.linalg.norm(skull - centre, axis=1); look = M[hb][:3, 2] if hb >= 0 else np.array([0, 0, 1.0]); look = look / np.linalg.norm(look)
print('FACE', json.dumps([wait_no, *centre.tolist(), float(np.quantile(face, .7)), *look.tolist()]))
print('SIZE', json.dumps(dict(new=[*low.tolist(), *high.tolist()], old=[[*a['model']['box']['min'], *a['model']['box']['max']] for a in old['nodes'] if a['type'] == 3 and a['model'] and a['model']['box']])))
os.makedirs(OUT + '/parts', exist_ok=True)
for k, d in zip('ns', files): open(OUT + '/parts/%d_%d%s.sdr' % (tag, pair_no, k), 'wb').write(d)
