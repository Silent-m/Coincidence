"""Where the project keeps its files.

Program files stay at the top of the project folder; data and results live in
subfolders (data/..., results/...). A bare file name given to a script is looked
for in the current folder, then in its subfolder, then at the top of the project,
so old commands and files left at the top still work. New results go into their
subfolder, which is made when needed. Standard library only.
"""

import os

HERE = os.path.dirname(os.path.abspath(__file__))

FOLDERS = {
    # data
    "amsr2": "data/amsr2",
    "amsr3": "data/amsr3",
    "amsr2_subsets": "data/amsr2_subsets",
    "amsr3_subsets": "data/amsr3_subsets",
    "gmi_subsets": "data/gmi_subsets",
    "modis": "data/modis",
    "viirs": "data/viirs",
    "gmi": "data/gmi",
    "era5": "data/era5",
    "himawari": "data/himawari",
    "meteosat": "data/meteosat",
    "avhrr": "data/avhrr",
    "ascat": "data/ascat",
    "jra3q": "data/jra3q",
    "shoreline": "data/shoreline",
    # results
    "pairs": "results/pairs",
    "icesat2": "results/icesat2",
    "bathy": "results/bathy",
    "maps": "results/maps",
    "profiles": "results/profiles",
    "ir_passes": "results/ir_passes",
    "gmi_passes": "results/gmi_passes",
}


def folder(kind):
    """Full path of the subfolder for this kind of file."""
    return os.path.join(HERE, *FOLDERS[kind].split("/"))


def find(name, *kinds):
    """Path of an input file. A name with a folder in it is used as given. A bare name is
    looked for in the current folder, then in the subfolders of `kinds`, then at the top of
    the project. If it is nowhere, the name comes back unchanged (the script then says so)."""
    if not name or name.lower() == "none" or os.path.dirname(name) or os.path.exists(name):
        return name
    for place in [folder(k) for k in kinds] + [HERE]:
        p = os.path.join(place, name)
        if os.path.exists(p):
            return p
    return name


def new(name, kind):
    """Path for a new result. A bare name goes into the subfolder of `kind` (made if
    missing); a name with a folder in it is used as given. The caller still makes sure
    that no existing file is replaced (_2, _3 ...)."""
    if os.path.dirname(name):
        return name
    os.makedirs(folder(kind), exist_ok=True)
    return os.path.join(folder(kind), name)


def kept(name, kind):
    """Full path of a file that is kept and updated (the ICESat-2 cache): where it is
    already (current folder, subfolder or top), else in the subfolder."""
    p = find(name, kind)
    return os.path.abspath(p) if os.path.exists(p) else os.path.join(folder(kind), name)
