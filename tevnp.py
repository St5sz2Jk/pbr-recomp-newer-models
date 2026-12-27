"""tevnp.py: the colour stages of the 3DS (tev.py of the readers) for whole pictures: what a material's constant colours make of its textures"""
import numpy as np, tev, gftexture
def run(prog, t0, t1, t2):
    one = np.ones_like(t0); sources = {0: one * (1, 1, 1, .5), 1: one, 2: one * 0, 3: t0, 4: t1, 5: t2}; stages, updates, buf = prog; prev = one * 0; buffer = one * np.array(buf)
    get = lambda s, k: prev if s == 15 else buffer if s == 13 else one * np.array(k) if s == 14 else sources.get(s, prev)
    pick = {2: 3, 3: 3, 4: 0, 5: 0, 8: 1, 9: 1, 12: 2, 13: 2}; apick = (3, 3, 0, 0, 1, 1, 2, 2)
    def rgb(x, o): y = x[..., :3] if o < 2 else np.repeat(x[..., pick.get(o, 0):pick.get(o, 0) + 1], 3, -1); return 1 - y if o & 1 else y
    def alpha(x, o): y = x[..., apick[o & 7]]; return 1 - y if o & 1 else y
    def mix(mode, a, b, c):
        return {0: lambda: a, 1: lambda: a * b, 2: lambda: a + b, 3: lambda: a + b - .5, 4: lambda: a * c + b * (1 - c), 5: lambda: a - b, 8: lambda: a * b + c, 9: lambda: np.minimum(a + b, 1) * c}.get(mode, lambda: a)()
    for i, (src, op, cmb, k, sc) in enumerate(stages):
        c = [rgb(get(src >> 4 * j & 15, k), op >> 4 * j & 15) for j in range(3)]; a = [alpha(get(src >> 16 + 4 * j & 15, k), op >> 12 + 4 * j & 15) for j in range(3)]
        out = np.empty_like(prev); mode = cmb & 15
        if mode in (6, 7): out[..., :3] = (4 * ((c[0] - .5) * (c[1] - .5)).sum(-1))[..., None]
        else: out[..., :3] = mix(mode, *c)
        out[..., 3] = mix(cmb >> 16 & 15, *a); out[..., :3] *= 1 << min(2, sc & 3); out[..., 3] *= 1 << min(2, sc >> 16 & 3); out = out.clip(0, 1)
        old = buffer
        if i < 4: buffer = np.concatenate([out[..., :3] if updates >> 8 + i & 1 else old[..., :3], out[..., 3:] if updates >> 12 + i & 1 else old[..., 3:]], -1)
        prev = out
    return prev
class Painter:
    step = 1
    def __init__(s, slot, gf):
        s.gf = {m['name']: m for m in gf['materials']}; s.shaders = tev.shaders(slot['model_pc'][1:]); s.change = {}
        for a, k, d in slot.get('shiny_constants') or (): s.change.setdefault(a, {})[k] = d
        read = lambda l: {t['name']: np.frombuffer(bytes(t['rgba']), 'u1').reshape(t['height'], t['width'], 4) / 255 for t in map(gftexture.read_gftexture, l) if t}
        s.normal, s.shiny = read(slot['normal_tex_pc']), read(slot['shiny_tex_pc'])
    def program(s, name, shiny):
        m = dict(s.gf[name]); regs = s.shaders.get(m['fsh'])
        if regs is None: return None
        if shiny: m['constants'] = [tuple(np.clip(np.array(c) + s.change.get(name, {}).get(k, (0, 0, 0, 0)), 0, 1)) for k, c in enumerate(m['constants'])]
        return tev.program(regs, m)
    def needs(s, name): return tev.depends(s.program(name, False))[0]
    def layers(s, name, tex): # the other pictures as the first one lies: by their own scale and place
        tc = s.gf[name]['tex_coords']; first = tex.get(tc[0]['name']); out = [first]; h, w = first.shape[:2]; y, x = np.mgrid[:h, :w]; u0, v0 = (x + .5) / w, 1 - (y + .5) / h
        place = lambda t: (np.array(t.get('scale', (1, 1))), np.array(t.get('translation', (0, 0)))[:2]); s0, t0 = place(tc[0])
        for t in tc[1:3]:
            e = tex.get(t['name'])
            if e is None: out.append(np.ones_like(first)); continue
            s1, t1 = place(t); u = (u0 / (s0[0] or 1) + t0[0] - t1[0]) * s1[0]; v = (v0 / (s0[1] or 1) + t0[1] - t1[1]) * s1[1]
            out.append(e[((1 - v % 1) * e.shape[0]).astype(int) % e.shape[0], (u % 1 * e.shape[1]).astype(int) % e.shape[1]])
        return out + [np.ones_like(first)] * (3 - len(out))
    def paint(s, name):
        """the plain shiny picture, and what the stages make of it with the normal and with the shiny constants"""
        if name not in s.gf or not s.gf[name]['tex_coords'] or s.program(name, False) is None: return None
        if s.gf[name]['tex_coords'][0]['name'] not in s.shiny: return None
        l = s.layers(name, s.shiny); l = [x[::s.step, ::s.step] for x in l]; return l[0], run(s.program(name, False), *l), run(s.program(name, True), *l)
    def colour(s, name, picture, shiny):
        """the picture this material should have: what its constants change for shinies; and all of what the stages make of it where the plain picture has another hue (glowing signs, ice, jelly)"""
        if name not in s.gf or max(max(map(abs, d[:3])) for d in s.change[name].values()) < .02: return None
        first = s.gf[name]['tex_coords'][0]['name']; p = s.program(name, False)
        if p is None or first not in s.normal or first not in s.shiny: return None
        flat = lambda x: x[..., :3].reshape(-1, 3).mean(0) + .02
        l = s.layers(name, s.normal); a = run(p, *l); plain, made = flat(l[0]), flat(a); reflect = any(t.get('mapping', 0) for t in s.gf[name]['tex_coords'][1:3])
        whole = np.abs(made / made.max() - plain / plain.max()).max() > .17 and made.max() > .6 * plain.max() and not reflect and 'Eye' not in name and 'Mouth' not in name and not any(x in s.gf[name]['fsh'] for x in ('tattu', 'pururill', 'uniran')) # (those mask with the colours of the corners)
        if not whole and not shiny: return None
        tex = s.shiny if shiny else s.normal; l = s.layers(name, tex); b = run(s.program(name, shiny), *l); h, w = b.shape[:2]; out = picture.astype(float)
        fit = lambda x: x[np.arange(out.shape[0])[:, None] * h // out.shape[0], np.arange(out.shape[1]) * w // out.shape[1]] if x.ndim == 3 else x
        if whole: out[..., :3] = fit(b[..., :3]) * 255
        else:
            a = run(p, *l); up, down = (flat(b), flat(a)) if reflect else (b[..., :3] + .06, a[..., :3] + .06); change = (up / down).clip(.3, 3)
            hue = lambda x: x / x.max(); target, before, after = hue(flat(b)), hue(flat(l[0])), hue(flat(l[0][..., :3] * change if not reflect else l[0][..., :3] * change[None, None]))
            if np.abs(after - target).sum() > np.abs(before - target).sum() + .02: return None # the shiny picture has it already
            out[..., :3] *= fit(change)
        print('  %s: %s %s' % ('shiny' if shiny else 'normal', name, 'as the 3DS makes it' if whole else 'shifted')); return out.clip(0, 255).round().astype(np.uint8)
