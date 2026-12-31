"""Spinda's four spots, that lie where its personality says. The newer model has a layer for each, with a round outline that is moved over it.
The places are counted here as Battle Revolution does: in steps of the personality (0 to 15, 8 = the middle) over the same parts of the head.
A layer's texture coordinates are distances over the round face, from the spot's middle (A, B), or straight over the ear (C, D); the material keeps how far one step goes, and the
game (80036F88.cpp, GSmaterial::moveTexture) moves the outline by that."""
import numpy as np
# spot of the game: middle (x or, on the face, degrees around the head; height), one step (on the face in degrees), and the size of the outline's picture in the same measure
LAYERS = {'CPatch': (0, (-3.0, 9.45), (.212, .207), (2.7, 2.4)), 'DPatch': (1, (3.0, 9.45), (.212, .207), (2.7, 2.4)),
          'APatch': (2, (-30., 6.2), (6.4, 4.4), (66., 59.)), 'BPatch': (3, (33., 6.2), (6.4, 4.4), (66., 59.))}
def where(name, p):
    """texture coordinates (downwards) of a point of the model, for a spot in the middle"""
    no, mid, _, size = LAYERS[name]
    if no < 2: return (.5 + (p[0] - mid[0]) / size[0], .5 - (p[1] - mid[1]) / size[1])
    a = np.radians(mid[0]); d = np.array(p[:3]) - (0, mid[1], 0); d = d / np.linalg.norm(d); far = np.arccos(np.clip(d @ (np.sin(a), 0, np.cos(a)), -1, 1)); k = np.degrees(far / max(np.sin(far), 1e-4))
    return (.5 + k * (d @ (np.cos(a), 0, -np.sin(a))) / size[0], .5 - k * d[1] / size[1])
def step(name):
    """what a step to the right and one down add to the texture coordinates"""
    _, _, one, size = LAYERS[name]; return -one[0] / size[0], -one[1] / size[1]
def picture(colour, outline):
    """the spot's colour with the outline as its cover; the edge is empty, for it goes on outside"""
    h, w = outline.shape[:2]; o = np.zeros((h, w, 4), np.uint8); o[..., :3] = colour.reshape(-1, colour.shape[-1])[:, :3].mean(0).round(); o[..., 3] = outline[..., 0]
    o[0, :, 3] = o[-1, :, 3] = o[:, 0, 3] = o[:, -1, 3] = 0; return o
