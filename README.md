# Newer models for pbr-recomp

A mod for [pbr-recomp](https://github.com/St5sz2Jk/pbr-recomp), the PC port of Pokémon Battle Revolution. The Pokémon of the game (#1 to #493) get the models and motions of Pokémon Ultra Sun, with their shiny colours, forms and female versions.

**There are no models here, and there never will be.** This is the program that makes the mod on your computer, from your own copies of both games.

## What you need
- [pbr-recomp](https://github.com/St5sz2Jk/pbr-recomp), up to date and built, with your disc unpacked in its folder `disc`
- Your own copy of **Pokémon Ultra Sun** as a decrypted `.3ds` file
- Python 3.10 or newer with `numpy` and `pillow` (Arch: `sudo pacman -S --needed python-numpy python-pillow`, elsewhere: `pip install numpy pillow`)
- About 1.5 GB of free space

## Getting the .3ds file
Dump the game from your own console. On a 3DS with custom firmware, [GodMode9](https://github.com/d0k3/GodMode9) does it:
1. Put in the cartridge, start GodMode9, open `[C:] GAMECART` and choose the `.3ds` file (the one with `trim` in its name works too).
2. Choose `NCSD image options`, then `Decrypt file`. The result is in `0:/gm9/out` on the SD card.
3. Copy it to your computer.

A digital copy is installed as `.cia`; only `.3ds` files work here. Please do not ask for files of the game, or for places to find them.

## Make the mod
```
git clone https://github.com/St5sz2Jk/pbr-recomp-newer-models
cd pbr-recomp-newer-models
python3 make.py "path/to/Ultra Sun.3ds" path/to/pbr-recomp
```
It takes about four minutes on a fast processor, longer on others, and puts the mod into `mods/Current Pokemon, newer models` of pbr-recomp. Then start the game, press F1, switch the mod on in the page Mods, and start the game again. Switch it off in the same place to have the old models back; your save and your disc are never changed.

`--only 25,133` makes just those Pokémon, `--jobs 4` uses fewer processors. If a Pokémon fails, it keeps its old model, and the reason is in `out/log`.

**Do not share the finished mod.** It contains data of the games.

## Known limits
- Spinda needs pbr-recomp from 31 December 2026 or later, which moves its spots to where its personality says. Older versions show them in the wrong places.
- Each new model takes over the timing and the effect points of the old one, so a few motions do not fit perfectly.
- Only Ultra Sun was tested. Ultra Moon has the same layout and may work.
- Tested on Linux. The program is plain Python and should run elsewhere too.

## How it works
`make.py` runs `convert.py` for each model: it reads the model, textures and motions of the 3DS game, fits them to the bones and motions that Battle Revolution expects, and writes a model in its own format (`sdr.py`, `sdrwrite.py`). `pack.py` puts them into a copy of the archive from your disc. `tune.json` holds the size and colour corrections.

## Credits
The files in `readers`, which read the 3DS game, are from [orre-launcher](https://github.com/chasem-dev/orre-launcher) by Chase Myers (MIT license, see `readers/LICENSE`). The layout of the models comes from [pbr-decomp](https://github.com/pbr-ret/pbr-decomp). Everything else is [CC0](LICENSE).

Not affiliated with Nintendo, Creatures, GAME FREAK, Genius Sonority or The Pokémon Company. Much of the code was written with the help of AI.
