#!/usr/bin/env python3
"""make.py GAME.3ds PBR_RECOMP: makes the mod "Current Pokemon, newer models" from your own copies of the two games.

  GAME.3ds     Pokemon Ultra Sun, decrypted
  PBR_RECOMP   the folder of pbr-recomp, with your disc unpacked in disc/files
Options: --jobs N (default: one for each two processors), --only 25,133 (these Pokemon and nothing else)"""
import shutil, argparse, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'out'); MOD = 'Current Pokemon, newer models'
SPINDA = 327 # its spots are drawn by the game, so it keeps the model of the disc

def models(n): # how many the disc has of it: forms, or a male and a female one
    two = {int(x) for x in open(os.path.join(HERE, 'two.txt')).read().split()}
    return {201: 28, 493: 18, 351: 4, 386: 4, 412: 3, 413: 3}.get(n, 2 if n in two else 1)

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('game'); a.add_argument('port'); a.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) // 2)); a.add_argument('--only', default='')
    a = a.parse_args(); disc = os.path.join(os.path.abspath(a.port), 'disc', 'files'); game = os.path.abspath(a.game)
    try: import numpy, PIL # noqa
    except ImportError as e: sys.exit('%s: install the Python packages numpy and pillow' % e)
    if not os.path.exists(os.path.join(disc, 'pkx_025.fsys')): sys.exit('no unpacked disc in %s, see the README of pbr-recomp' % disc)
    if not os.path.isfile(game): sys.exit('there is no file %s' % game)
    sys.path.insert(0, os.path.join(HERE, 'readers')); import rom3ds
    try: rom3ds.Rom3DS(game).read_pokemon_slot(25)
    except Exception as e: sys.exit('cannot read %s (%s). It has to be a decrypted .3ds file of Pokemon Ultra Sun.' % (game, e))
    numbers = [int(x) for x in a.only.split(',') if x] or [n for n in range(1, 494) if n != SPINDA]
    if any(not 1 <= n <= 493 or n == SPINDA for n in numbers): sys.exit('only numbers from 1 to 493, and not 327 (Spinda)')
    files = os.path.join(os.path.abspath(a.port), 'mods', MOD, 'files')
    for d in (os.path.join(OUT, 'parts'), os.path.join(OUT, 'log'), files): os.makedirs(d, exist_ok=True)
    env = dict(os.environ, PBR_DISC=disc, PBR_OUT=OUT, OPENBLAS_NUM_THREADS='1', PYTHONIOENCODING='utf-8'); failed = []; done = [0]; start = time.time()

    def run(log, script, *args):
        with open(os.path.join(OUT, 'log', log), 'w', encoding='utf-8') as f:
            return subprocess.run([sys.executable, os.path.join(HERE, script), os.path.join(HERE, 'readers'), game, *map(str, args)], stdout=f, stderr=f, env=env).returncode == 0
    def convert(job):
        n, k = job; p = os.path.join(OUT, 'parts', '%d_%d' % (n, k))
        for x in 'ns':
            if os.path.exists(p + x + '.sdr'): os.remove(p + x + '.sdr')
        if not run('%d_%d.txt' % job, 'convert.py', n, n, 'p%d' % n, k): failed.append('%d_%d' % job)
        done[0] += 1; print('\r%d of %d models' % (done[0], len(jobs)), end='', flush=True)
    def pack(n):
        if not run('pack%d.txt' % n, 'pack.py', n): failed.append('pack%d' % n); return
        to = os.path.join(files, 'pkx_%03d.fsys' % n); shutil.move(os.path.join(OUT, 'pkx_%03d.fsys' % n), to + '.new'); os.replace(to + '.new', to) # replaced, not written in place; the port may be on another drive
    jobs = [(n, k) for n in numbers for k in range(models(n))]
    with ThreadPoolExecutor(a.jobs) as pool: list(pool.map(convert, jobs)); list(pool.map(pack, numbers))
    with open(os.path.join(HERE, 'mod.ini'), encoding='utf-8') as f, open(os.path.join(files, '..', 'mod.ini'), 'w', encoding='utf-8') as t: t.write(f.read())
    print('\n%d Pokemon in %s, %d seconds' % (len(numbers) - sum(x.startswith('pack') for x in failed), os.path.dirname(files), time.time() - start))
    if failed: sys.exit('These failed and keep their old model, the reason is in out/log: ' + ' '.join(sorted(failed)))
if __name__ == '__main__': main()
