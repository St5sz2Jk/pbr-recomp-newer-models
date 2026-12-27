"""Writes Battle Revolution's model files (.sdr) and archives (.fsys). Layout: gs/GSsceneData.hpp of the decomp."""
import struct
import numpy as np

class File:
    """A big-endian file whose parts refer to each other by offset; 0 = nothing."""
    def __init__(self): self.d = bytearray(); self.names = {}
    def align(self, n): self.d += bytes(-len(self.d) % n)
    def room(self, size, align=4): self.align(align); o = len(self.d); self.d += bytes(size); return o
    def add(self, data, align=4): self.align(align); o = len(self.d); self.d += data; return o
    def pack(self, fmt, *v, align=4): return self.add(struct.pack('>' + fmt, *v), align)
    def put(self, at, fmt, *v): struct.pack_into('>' + fmt, self.d, at, *v)
    def name(self, s):
        if s not in self.names: self.names[s] = self.add(s.encode('latin1') + b'\0', 1)
        return self.names[s]

# --- animation tracks ---
def reduce(times, values, tolerance, distance=None):
    """Keys that give the samples back within the tolerance when they are joined by straight lines."""
    n = len(values)
    if n == 1 or np.abs(values - values[0]).max() <= tolerance: return [0]
    keep, stack = {0, n - 1}, [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2: continue
        t = ((times[a + 1:b] - times[a]) / (times[b] - times[a]))[:, None]
        e = np.abs(values[a] * (1 - t) + values[b] * t - values[a + 1:b]).max(1)
        k = int(e.argmax())
        if e[k] > tolerance: keep.add(a + 1 + k); stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return sorted(keep)
LINEAR, STEP = 1, 0
def track(f, times, values, length, tolerance, words, step=False):
    """GSanimTrackData with float values, 'words' per value"""
    values = np.asarray(values, float).reshape(len(times), -1); times = np.asarray(times, float)
    keys = list(range(len(times))) if step else reduce(times, values, tolerance)
    v = f.add(values[keys].astype('>f4').tobytes())
    rows = [(LINEAR if not step else STEP, i, 0, 0, times[k]) for i, k in enumerate(keys)]
    if len(keys) == 1: rows = [(STEP, 0, 0, 0, 0.0), (STEP, 0, 0, 0, length)]
    elif times[keys[-1]] < length: rows.append((STEP, len(keys) - 1, 0, 0, length))
    k = f.add(b''.join(struct.pack('>4Hf', *r) for r in rows))
    return f.pack('IIH2xfIHHf4f', v, 0, len(keys), length, k, len(rows), 0, -1.0, 0, 0, 0, 0)
def keyframes(f, animations):
    """GSkeyframeData list: [(animation, length, [(channel, component, slot, type, track)])]"""
    nxt = 0
    for number, length, channels in reversed(animations):
        c = f.add(b''.join(struct.pack('>4BHBBII', 1, ch, comp, slot, 0, kind, 0, t, 0) for ch, comp, slot, kind, t in channels)) if channels else 0
        nxt = f.pack('HHIfI', number, len(channels), c, length, nxt)
    return nxt

# --- textures ---
def cmpr(rgba):
    """GX_TF_CMPR; equal blocks once, end colours from both ends of the block's main direction"""
    h, w = rgba.shape[:2]; every = rgba[..., :3].reshape(h // 4, 4, w // 4, 4, 3).swapaxes(1, 2).reshape(-1, 48)
    b, where = np.unique(every, axis=0, return_inverse=True); b = b.reshape(-1, 16, 3).astype(np.float32); n = np.arange(len(b))
    to565 = lambda c: (np.clip((c[..., 0] * 31 + 127) // 255, 0, 31).astype(int) << 11 | np.clip((c[..., 1] * 63 + 127) // 255, 0, 63).astype(int) << 5 | np.clip((c[..., 2] * 31 + 127) // 255, 0, 31).astype(int))
    back = lambda v: np.stack([(v >> 11) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31], -1).astype(np.float32)
    d = b - b.mean(1, keepdims=True); axis = np.linalg.eigh(np.einsum('nki,nkj->nij', d, d))[1][..., 2]; order = np.einsum('nki,ni->nk', d, axis).argsort(1); q = to565(b)
    best = np.full(len(b), np.inf, np.float32); out = np.zeros((len(b), 2), int); idx = np.zeros((len(b), 16), int)
    for lo_, hi_ in ((0, 15), (1, 15), (0, 14), (1, 14), (2, 14), (1, 13), (2, 13), (0, 12), (3, 15), (4, 11), (0, 8), (7, 15), (0, 0), (8, 8)):
        x, y = q[n, order[:, lo_]], q[n, order[:, hi_]]; hi, lo = np.maximum(x, y), np.minimum(x, y); c0, c1 = back(hi), back(lo)
        pal = np.stack([c0, c1, (5 * c0 + 3 * c1) // 8, (3 * c0 + 5 * c1) // 8], 1); e = ((b[:, :, None] - pal[:, None]) ** 2).sum(-1); k = e.argmin(2); s = e.min(2).sum(1); m = s < best
        best[m] = s[m]; out[m] = np.stack([hi, lo], 1)[m]; idx[m] = k[m]
    idx[out[:, 0] == out[:, 1]] = 0
    bits = (idx.reshape(-1, 4, 4) << np.array([6, 4, 2, 0])).sum(2).astype(np.uint8)
    blocks = np.concatenate([np.stack([out[:, 0] >> 8, out[:, 0] & 255, out[:, 1] >> 8, out[:, 1] & 255], 1).astype(np.uint8), bits], 1)[where.reshape(-1)]
    g = blocks.reshape(h // 4, w // 4, 8); return g.reshape(h // 8, 2, w // 8, 2, 8).swapaxes(1, 2).tobytes()
def rgba8(rgba):
    h, w = rgba.shape[:2]; b = rgba.reshape(h // 4, 4, w // 4, 4, 4).swapaxes(1, 2).reshape(-1, 16, 4)
    return np.concatenate([b[..., [3, 0]].reshape(-1, 32), b[..., [1, 2]].reshape(-1, 32)], 1).tobytes()
def texture(f, rgba, wrap_s, wrap_t, alpha):
    h, w = rgba.shape[:2]; data = rgba8(rgba) if alpha else cmpr(rgba)
    t = f.room(0xA0, 32); p = f.add(data, 32)
    f.put(t, 'HHBBBB7I', w, h, 32, 1, 0, 0, 0x45 if alpha else 0xB0, 0, wrap_s, wrap_t, 1, 1, 2)
    f.put(t + 0x28, 'I', p - t); f.put(t + 0x4C, 'I', len(data)); return t

# --- archive ---
def lzss(data):
    """The game's LZSS (window 4096, length 3 to 18); looks at the last places where the same three bytes stood"""
    n = len(data); out = bytearray(); last = {}; i = 0
    while i < n:
        flags = 0; group = bytearray()
        for bit in range(8):
            if i >= n: break
            best = 0; key = data[i:i + 3]
            if len(key) == 3:
                for p in reversed(last.get(key, ())):
                    if i - p > 4078: break
                    l = 3; top = min(18, n - i)
                    while l < top and data[p + l] == data[i + l]: l += 1
                    if l > best: best, where = l, p
                    if l == top: break
            if best >= 3: r = (where + 4078) & 4095; group += bytes((r & 255, r >> 4 & 0xF0 | best - 3))
            else: flags |= 1 << bit; group.append(data[i]); best = 1
            for k in range(i, i + best):
                q = last.setdefault(data[k:k + 3], [])
                q.append(k)
                if len(q) > 12: del q[0]
            i += best
        out.append(flags); out += group
    return b'LZSS' + struct.pack('>III', n, len(out) + 16, 0) + bytes(out)
def replace_in_fsys(original, sdr_by_index):
    """The archive with other files in it, unpacked, with the numbers of the original"""
    U = lambda o: struct.unpack_from('>I', original, o)[0]
    n, table = U(0xC), U(U(0x18)); first = min(U(U(table + 4 * i) + 4) for i in range(n))
    out = bytearray(original[:first]); same = {}
    for i in range(n):
        e = U(table + 4 * i); data = sdr_by_index[i]
        if data not in same: out += bytes(-len(out) % 32); p = lzss(data); same[data] = (len(out), len(p)); out += p
        struct.pack_into('>II', out, e + 4, same[data][0], len(data)); struct.pack_into('>I', out, e + 0x14, same[data][1])
    end = original.rstrip(b'\0')[-4:]; out += bytes(-len(out) % 32); out += bytes(28) + b'FSYS'
    struct.pack_into('>I', out, 0x20, len(out)); return bytes(out)
