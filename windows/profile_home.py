"""Which launcher profile a data folder belongs to.

The profile used to be read from the folder's name alone. RecompLauncher picks the folder itself
(RECOMPLAUNCHER_DATA), with any name, so the official package started from it was taken for the old
folder-only profile: wrong saves folder and no ISO reader."""
import os
from pathlib import Path
import sys

ROOT = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))
GRAPHICS = 'DisgaeaD2Recomp-Graphics-Preview'   # official releases (the name is historical; players' saves live there)
STANDALONE = 'DisgaeaD2Recomp-Standalone'
FOLDER_PREVIEW = 'DisgaeaD2Recomp'              # test package, published by mistake as 1.0.64 to 1.0.68


def profile_kind(home):
    external = os.environ.get('RECOMPLAUNCHER_DATA')
    if external and Path(home) == Path(external) and (ROOT / 'vendor/graphics.json').is_file():
        return GRAPHICS
    return Path(home).name


def is_standalone(home):
    return profile_kind(home) in (STANDALONE, GRAPHICS)
