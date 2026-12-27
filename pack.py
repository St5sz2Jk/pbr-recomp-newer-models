"""pack.py READERS ROM STAND_IN: the archive of the stand-in with the converted models; what has none stays as it was"""
import sys, os; sys.dont_write_bytecode = True; sys.path[:0] = [sys.argv[1]]
import unfsys, sdrwrite
HERE, DISC, OUT = os.path.dirname(os.path.abspath(__file__)), os.environ['PBR_DISC'], os.environ['PBR_OUT']
n = int(sys.argv[3]); path = DISC + '/pkx_%03d.fsys' % n; files, k = [], 0
for fid, _, data in unfsys.entries(path):
    if fid >> 8 & 255 == 4:
        p = OUT + '/parts/%d_%d%s.sdr' % (n, k // 2, 'ns'[k % 2]); k += 1
        if os.path.exists(p): data = open(p, 'rb').read()
        else: print('kept', hex(fid))
    files.append(data)
path_out = OUT + '/pkx_%03d.fsys' % n; open(path_out + '.new', 'wb').write(sdrwrite.replace_in_fsys(open(path, 'rb').read(), files)); os.replace(path_out + '.new', path_out); print('packed', len(files)) # a new file: the installed mods are links to the old one
