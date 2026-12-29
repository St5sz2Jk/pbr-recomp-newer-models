"""gas.py: the gas around Gastly. Ultra Sun draws it as one ball; here thin layers around the body, each with more holes than the last, that trail upwards.
Every layer is a mesh with coordinates (u around, v upwards) and a picture that repeats and climbs."""
import numpy as np
LAYERS = [(.86, .05, .70, .30), (.97, .22, .56, .40), (1.10, .52, .46, .42), (1.25, .92, .38, .38)] # radius, how far the top trails, share that is covered, cover
def noise(seed, size=32):
    """clouds that repeat in both directions, longer upwards than wide"""
    r = np.random.default_rng(seed); y, x = np.mgrid[:size, :size] / size; a = np.zeros((size, size))
    for i in range(0, 8):
        for j in range(-4, 5):
            if i or j: a += r.normal() / (1 + (i / 1.6) ** 2 + (j / 1.1) ** 2) ** .8 * np.cos(2 * np.pi * (i * x + j * y + r.random()))
    return a
def picture(k):
    a = noise(92 + k); edge = np.quantile(a, 1 - LAYERS[k][2]); p = np.clip(.5 + (a - edge) / (np.ptp(a) * .45), 0, 1) * 255
    return np.dstack([p, p, p, np.full_like(p, 255)]).round().astype(np.uint8)
def cover(k, H):
    """along the way up, H from 0 to 1"""
    top = np.clip((1 - H) / (.4 if k == 0 else .5), 0, 1); low = np.clip(H / .25, 0, 1) if k else 1; return LAYERS[k][3] * top * (.35 + .65 * low if k else 1)
def layers(core, around=24, rows=12):
    """core: the ball of Ultra Sun -> meshes"""
    P = np.array([p[:3] for p in core['positions']], float); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; R = (hi - lo) / 2; out = []
    for k, (size, trail, _, _) in enumerate(LAYERS):
        i, j = np.meshgrid(np.arange(around + 1), np.arange(rows + 1)); a, b = i.ravel() / around * 2 * np.pi, j.ravel() / rows * np.pi; way = np.c_[np.sin(b) * np.sin(a), -np.cos(b), np.sin(b) * np.cos(a)]
        h = (way[:, 1] + 1) / 2; q = c + way * R * size * np.c_[1 - .30 * trail * h ** 2, np.ones(len(h)), 1 - .30 * trail * h ** 2]; q[:, 1] += R[1] * trail * h ** 2; q[:, 2] -= R[2] * .35 * trail * h ** 2
        near = ((q[:, None] - P[None]) ** 2).sum(2).argmin(1); w = around + 1; tri = []
        for y in range(rows):
            for x in range(around): o = y * w + x; tri += [(o, o + 1, o + w + 1), (o, o + w + 1, o + w)]
        out.append(dict(core, name='FireGeomL%d' % k, positions=[tuple(x) for x in q], normals=[tuple(x) for x in way], uv0=[(u / around, v / rows) for u, v in zip(i.ravel(), j.ravel())], weights=[core['weights'][n] for n in near], triangles=tri, gas=k))
    return out
