from pathlib import Path
import re
import numpy as np
import h5py
import pandas as pd
from typing import Optional, Dict, Any, Tuple, Union, Iterable
import itertools as iter
from collections import defaultdict
import mammos_entity as me
import mammos_units as mu
import sys


def convert_to_path(input_path: str | Path):
    """Attempt to convert an object to a pathlib.Path

    Args:
        input_path (str or pathlib.Path): path to be converted

    Returns:
        pathlib.Path: Converted path

    Raises:
        TypeError: If input cannot be converted, catch and raise error
    """
    if isinstance(input_path, Path):
        return input_path
    try:
        return Path(input_path)
    except TypeError:
        raise TypeError(f"Couldn't convert {input_path} to pathlib.Path")


def safe_rglob(dir_path: str | Path, pattern: str="*"):
    """Run rglob over a directory, while filtering out hidden files

    Args:
        directory (str | Path): Explicit path of folder to be parsed
        pattern (str, optional): rglob pattern. Defaults to "*".

    Returns:
        list: filtered list of all files which fit the pattern
    """
    dir_path = convert_to_path(dir_path)

    if dir_path.is_file():
        return [dir_path]
    else:
        return [
            f
            for f in dir_path.rglob(pattern)
            if f.is_file() and not f.name.startswith(".") and not f.name.startswith("._")
        ]


def detect_measurement_from_files(dir_path: str | Path):
    """Run through a dir and identify which files are present. Then check against a given dictionary to assign a measurement type, and count number of / to get nesting level.
    Identification is done by checking which file extension is majority in the given dir_path. As different measurements have different extensions, this should allow to accurately determine which measurement is present

    Args:
        dir_path (str | Path): Explicit path of folder to be parsed

    Returns:
        dict: {"type":measurement_type, "nesting":nesting_number}
    """

    extension_dict = {
        "XRD": ["ras"],
        "MOKE": ["log"],
        "EDX": ["spx"],
        "PROFIL": ["asc2d"],
        "ESRF": ["h5"],
        "SEM": ["png"],
        "XRD results": ["lst"],
        "Annealing": ["HIS"],
        "Magnetron": ["prp"],
        "SQUID": ["dat"],
        "Picture": ["jpg, jpeg"],
        "HT hdf5": ["hdf5"],
    }

    dir_path = convert_to_path(dir_path)
    counting_dict = {}
    for filename in safe_rglob(dir_path):
        if filename.suffix in counting_dict.keys():
            counting_dict[filename.suffix] += 1
        else:
            counting_dict[filename.suffix] = 1

    for measurement_type, extension in extension_dict.items():
        filename = Path("temporary")
        if filename.suffix in extension:  # Check extensions for correspondence to the dictionary spec
            nesting_number = str(filename).count("/") # Count the number of / to get nesting level
            return {"type":measurement_type, "nesting":nesting_number}

    return None


def safe_create_new_subgroup(group, new_subgroup_name):
    """
        If subgroup doesn't exist, create a new subgroup. Returns subgroup.
        Useful to avoid group already exists errors

        Parameters:
            group (h5py.Group) : The parent group
            new_subgroup_name(str) : The name of the new subgroup

        Returns:
            h5py.Group: The new subgroup
    """
    if new_subgroup_name not in group:
        new_subgroup = group.create_group(new_subgroup_name)
    else:
        new_subgroup = group[new_subgroup_name]
    return new_subgroup


def create_incremental_group(hdf5_file: h5py.Group, base_name: str) -> h5py.Group:
    """
    Creates a group with a base name and auto-incrementing index if it already exists.

    Parameters:
    - hdf5_file (h5py.File): An open h5py File object
    - base_name (str): The base name for the group

    Returns:
        h5py.Group: Created subgroup
    """
    index = 1
    group_name = f"{base_name}_{index}"
    while group_name in hdf5_file:
        index += 1
        group_name = f"{base_name}_{index}"
    return hdf5_file.create_group(group_name)


def format_position_value(position_value, decimals=2):
    """
    Format a position value following a predetermined set of rules:
    - positions are floats
    - positions have 2 decimals
    - 0 is a positive number

        Args:
            position_value (int | float): Value to be formated

        Returns:
            position_value
    """
    position_value = float(position_value)
    position_value = np.round(position_value, decimals)
    if position_value == 0:
        position_value  = np.abs(0)
    return position_value


def write_dict_to_hdf5_group(data: dict, hdf5_group: h5py.Group, debug:bool=False) -> None:
    """

         Args:
             hdf5_group (h5py.Group): h5py group to serve as the root to write the dictionary
             data (dict): Dictionary to be written
             debug (bool): Print debug messages to console

         Returns:
             None
     """

    for key, value in data.items():
        if isinstance(value, dict):
            # Create a group and recurse
            if debug:
                print(f"{key} identified as dictionary, recursing...")
            subgroup = hdf5_group.create_group(key)
            write_dict_to_hdf5_group(value, subgroup, debug=debug)
        else:
            if isinstance(value, me.Entity):
                if debug:
                    print(f"{key} identified as entity")
                node = hdf5_group.create_dataset(key, data=value.value, dtype=float)
                node.attrs["unit"] = value.unit.to_string()
                node.attrs["ontology"] = value.ontology_label
                node.attrs["iri"] = value.ontology_iri

            elif isinstance(value, mu.Quantity):
                if debug:
                    print(f"{key} identified as quantity")
                node = hdf5_group.create_dataset(key, data=value.value, dtype=float)
                node.attrs["unit"] = value.unit.to_string()

            #mu.Quantity is subclass of np.ndarray, so the negative check is needed
            elif not isinstance(value, mu.Quantity) and isinstance(value, (int, float, np.ndarray, list, tuple)):
                if debug:
                    print(f"{key} identified as supported type (int, float, ndarray, list, tuple)")
                hdf5_group.create_dataset(key, data=value)
            else:
                # Fallback: store as string representation
                if debug:
                    print(f"{key} identified as unsupported type, writing as utf-8 string")
                hdf5_group.create_dataset(key, data=str(value), dtype=h5py.string_dtype("utf-8"))


def write_dict_to_hdf5_attrs(data: dict, hdf5_group: h5py.Group, debug:bool=False) -> None:
    """

    Args:
        data:
        hdf5_group:
        debug:

    Returns:

    """

    for key, value in data.items():
        hdf5_group.attrs[key] = value


def read_hdf5_to_dict(hdf5_group: h5py.Group) -> dict:
    """
    Recursively converts a h5py.Group into a nested dictionary.

    Args:
        hdf5_group: group to be read

    Returns:
        dict: dict of the hdf5 group
    """
    nested_dict = {}

    for key, item in hdf5_group.items():
        if isinstance(item, h5py.Dataset):
            nested_dict[key] = read_dataset_as_entity(item)
        elif isinstance(item, h5py.Group):
            nested_dict[key] = read_hdf5_to_dict(item)

    return nested_dict


def unit_to_symbol(unit: str) -> str:
    """Convert a fully spelled-out unit (case-insensitive) to its symbol.
    Raises ValueError for unknown units."""

    unit_symbols = {
        # Length
        "nanometer": "nm", "micrometer": "µm", "millimeter": "mm",
        "centimeter": "cm", "decimeter": "dm", "meter": "m",
        "inch": "in", "inches": "in",
        # Mass
        "milligram": "mg", "centigram": "cg", "gram": "g",
        "kilogram": "kg",
        # Time
        "millisecond": "ms", "second": "s", "minute": "min",
        "hour": "h", "hours": "h",
        # Angles
        "degree": "deg", "degrees": "deg", "radians": "rad",
    }

    key = unit.strip().lower()
    if key not in unit_symbols:
        raise ValueError(f"Unknown unit: {unit!r}")
    return unit_symbols[key]


def hdf5_squeeze_dataset(hdf5_file: h5py.Group, dataset_group: h5py.Group):
    """
    Squeeze a dataset in a hdf5 file. Attributes are maintained

    Args:
        hdf5_file: root group of the hdf5 file
        dataset_group: group to be squeezed

    Returns:
        None
    """
    attrs_dict = dict(dataset_group.attrs)
    data = np.squeeze(dataset_group[()])
    group_path = dataset_group.name

    del hdf5_file[dataset_group.name]
    new_dataset_group = hdf5_file.create_dataset(group_path, data=data)
    for name, value in attrs_dict.items():
        new_dataset_group.attrs["name"] = value


def read_dataset_as_entity(hdf5_group : h5py.Dataset) -> me.Entity | mu.Quantity | float | str:
    if isinstance(hdf5_group, h5py.Dataset):
        value = decode_if_bytes(hdf5_group[()])
        unit = ""
        # If an ontology label is present, read the dataset as an entity
        if "ontology_label" in hdf5_group.attrs:
            return me.Entity(hdf5_group.attrs["ontology_label"], value=value)
        elif "unit" in hdf5_group.attrs or "units" in hdf5_group.attrs:
            # If units are present, read the dataset as a quantity
            if "units" in hdf5_group.attrs:
                unit = str(hdf5_group.attrs["units"])
            if "unit" in hdf5_group.attrs:
                unit = str(hdf5_group.attrs["unit"])

            try:
                unit = mu.Unit(unit)
                return value * unit
            except ValueError:
                try:
                    unit = mu.Unit(unit_to_symbol(unit))
                    return value * unit
                except ValueError:
                    pass


        # If unit cannot be found or parsed, return the dataset as is
        else:
            return value
    else:
        raise ValueError("hdf5_group must be a h5py.Dataset")

def get_size(obj, seen=None):
    """Recursively finds size of objects"""
    size = sys.getsizeof(obj)
    if seen is None:
        seen = set()
    obj_id = id(obj)
    if obj_id in seen:
        return 0
    # Important mark as seen *before* entering recursion to gracefully handle
    # self-referential objects
    seen.add(obj_id)
    if isinstance(obj, dict):
        size += sum([get_size(v, seen) for v in obj.values()])
        size += sum([get_size(k, seen) for k in obj.keys()])
    elif hasattr(obj, '__dict__'):
        size += get_size(obj.__dict__, seen)
    elif hasattr(obj, '__iter__') and not isinstance(obj, (str, bytes, bytearray)):
        size += sum([get_size(i, seen) for i in obj])
    return size

def decode_if_bytes(x, encoding="utf-8"):
    """
    Decode a byte string into an integer.
    If the input is not bytes, it is returned unchanged.
    Args:
        x:
        encoding:

    Returns:

    """
    return x.decode(encoding) if isinstance(x, (bytes, bytearray)) else x


def flatten_dict(d, parent_key="", sep="."):
    """

    Args:
        d:
        parent_key:
        sep:

    Returns:

    """
    items = {}
    if isinstance(d, dict):
        entries = d.items()
    elif isinstance(d, list):
        entries = enumerate(d)
    else:
        return {parent_key: d}

    for k, v in entries:
        key = f"{parent_key}{sep}{k}" if parent_key else str(k)
        if isinstance(v, (dict, list)) and v:
            items.update(flatten_dict(v, key, sep))
        elif v is not None:
            items[key] = v
    return items

def get_hdf5_datasets(hdf5_file:h5py.Group, dataset_type:str):
    if dataset_type == "all":
        return list(hdf5_file.keys())

    else:
        dataset_list = []
        for dataset, dataset_group in hdf5_file.items():
            if "HT_type" in dataset_group.attrs:
                if dataset_type in dataset_group.attrs["HT_type"]:
                    dataset_list.append(dataset)

        return dataset_list


def get_element_info(atomic_number:int) -> dict:
    elements = {
        1: {"symbol": "H", "name": "Hydrogen", "mass": 1.008},
        2: {"symbol": "He", "name": "Helium", "mass": 4.0026},
        3: {"symbol": "Li", "name": "Lithium", "mass": 6.94},
        4: {"symbol": "Be", "name": "Beryllium", "mass": 9.0122},
        5: {"symbol": "B", "name": "Boron", "mass": 10.81},
        6: {"symbol": "C", "name": "Carbon", "mass": 12.011},
        7: {"symbol": "N", "name": "Nitrogen", "mass": 14.007},
        8: {"symbol": "O", "name": "Oxygen", "mass": 15.999},
        9: {"symbol": "F", "name": "Fluorine", "mass": 18.998},
        10: {"symbol": "Ne", "name": "Neon", "mass": 20.180},
        11: {"symbol": "Na", "name": "Sodium", "mass": 22.990},
        12: {"symbol": "Mg", "name": "Magnesium", "mass": 24.305},
        13: {"symbol": "Al", "name": "Aluminium", "mass": 26.982},
        14: {"symbol": "Si", "name": "Silicon", "mass": 28.085},
        15: {"symbol": "P", "name": "Phosphorus", "mass": 30.974},
        16: {"symbol": "S", "name": "Sulfur", "mass": 32.06},
        17: {"symbol": "Cl", "name": "Chlorine", "mass": 35.45},
        18: {"symbol": "Ar", "name": "Argon", "mass": 39.948},
        19: {"symbol": "K", "name": "Potassium", "mass": 39.098},
        20: {"symbol": "Ca", "name": "Calcium", "mass": 40.078},
        21: {"symbol": "Sc", "name": "Scandium", "mass": 44.956},
        22: {"symbol": "Ti", "name": "Titanium", "mass": 47.867},
        23: {"symbol": "V", "name": "Vanadium", "mass": 50.942},
        24: {"symbol": "Cr", "name": "Chromium", "mass": 51.996},
        25: {"symbol": "Mn", "name": "Manganese", "mass": 54.938},
        26: {"symbol": "Fe", "name": "Iron", "mass": 55.845},
        27: {"symbol": "Co", "name": "Cobalt", "mass": 58.933},
        28: {"symbol": "Ni", "name": "Nickel", "mass": 58.693},
        29: {"symbol": "Cu", "name": "Copper", "mass": 63.546},
        30: {"symbol": "Zn", "name": "Zinc", "mass": 65.38},
        31: {"symbol": "Ga", "name": "Gallium", "mass": 69.723},
        32: {"symbol": "Ge", "name": "Germanium", "mass": 72.630},
        33: {"symbol": "As", "name": "Arsenic", "mass": 74.922},
        34: {"symbol": "Se", "name": "Selenium", "mass": 78.971},
        35: {"symbol": "Br", "name": "Bromine", "mass": 79.904},
        36: {"symbol": "Kr", "name": "Krypton", "mass": 83.798},
        37: {"symbol": "Rb", "name": "Rubidium", "mass": 85.468},
        38: {"symbol": "Sr", "name": "Strontium", "mass": 87.62},
        39: {"symbol": "Y", "name": "Yttrium", "mass": 88.906},
        40: {"symbol": "Zr", "name": "Zirconium", "mass": 91.224},
        41: {"symbol": "Nb", "name": "Niobium", "mass": 92.906},
        42: {"symbol": "Mo", "name": "Molybdenum", "mass": 95.95},
        43: {"symbol": "Tc", "name": "Technetium", "mass": 98},
        44: {"symbol": "Ru", "name": "Ruthenium", "mass": 101.07},
        45: {"symbol": "Rh", "name": "Rhodium", "mass": 102.91},
        46: {"symbol": "Pd", "name": "Palladium", "mass": 106.42},
        47: {"symbol": "Ag", "name": "Silver", "mass": 107.87},
        48: {"symbol": "Cd", "name": "Cadmium", "mass": 112.41},
        49: {"symbol": "In", "name": "Indium", "mass": 114.82},
        50: {"symbol": "Sn", "name": "Tin", "mass": 118.71},
        51: {"symbol": "Sb", "name": "Antimony", "mass": 121.76},
        52: {"symbol": "Te", "name": "Tellurium", "mass": 127.60},
        53: {"symbol": "I", "name": "Iodine", "mass": 126.90},
        54: {"symbol": "Xe", "name": "Xenon", "mass": 131.29},
        55: {"symbol": "Cs", "name": "Caesium", "mass": 132.91},
        56: {"symbol": "Ba", "name": "Barium", "mass": 137.33},
        57: {"symbol": "La", "name": "Lanthanum", "mass": 138.91},
        58: {"symbol": "Ce", "name": "Cerium", "mass": 140.12},
        59: {"symbol": "Pr", "name": "Praseodymium", "mass": 140.91},
        60: {"symbol": "Nd", "name": "Neodymium", "mass": 144.24},
        61: {"symbol": "Pm", "name": "Promethium", "mass": 145},
        62: {"symbol": "Sm", "name": "Samarium", "mass": 150.36},
        63: {"symbol": "Eu", "name": "Europium", "mass": 151.96},
        64: {"symbol": "Gd", "name": "Gadolinium", "mass": 157.25},
        65: {"symbol": "Tb", "name": "Terbium", "mass": 158.93},
        66: {"symbol": "Dy", "name": "Dysprosium", "mass": 162.50},
        67: {"symbol": "Ho", "name": "Holmium", "mass": 164.93},
        68: {"symbol": "Er", "name": "Erbium", "mass": 167.26},
        69: {"symbol": "Tm", "name": "Thulium", "mass": 168.93},
        70: {"symbol": "Yb", "name": "Ytterbium", "mass": 173.05},
        71: {"symbol": "Lu", "name": "Lutetium", "mass": 174.97},
        72: {"symbol": "Hf", "name": "Hafnium", "mass": 178.49},
        73: {"symbol": "Ta", "name": "Tantalum", "mass": 180.95},
        74: {"symbol": "W", "name": "Tungsten", "mass": 183.84},
        75: {"symbol": "Re", "name": "Rhenium", "mass": 186.21},
        76: {"symbol": "Os", "name": "Osmium", "mass": 190.23},
        77: {"symbol": "Ir", "name": "Iridium", "mass": 192.22},
        78: {"symbol": "Pt", "name": "Platinum", "mass": 195.08},
        79: {"symbol": "Au", "name": "Gold", "mass": 196.97},
        80: {"symbol": "Hg", "name": "Mercury", "mass": 200.59},
        81: {"symbol": "Tl", "name": "Thallium", "mass": 204.38},
        82: {"symbol": "Pb", "name": "Lead", "mass": 207.2},
        83: {"symbol": "Bi", "name": "Bismuth", "mass": 208.98},
        84: {"symbol": "Po", "name": "Polonium", "mass": 209},
        85: {"symbol": "At", "name": "Astatine", "mass": 210},
        86: {"symbol": "Rn", "name": "Radon", "mass": 222},
        87: {"symbol": "Fr", "name": "Francium", "mass": 223},
        88: {"symbol": "Ra", "name": "Radium", "mass": 226},
        89: {"symbol": "Ac", "name": "Actinium", "mass": 227},
        90: {"symbol": "Th", "name": "Thorium", "mass": 232.04},
        91: {"symbol": "Pa", "name": "Protactinium", "mass": 231.04},
        92: {"symbol": "U", "name": "Uranium", "mass": 238.03},
        93: {"symbol": "Np", "name": "Neptunium", "mass": 237},
        94: {"symbol": "Pu", "name": "Plutonium", "mass": 244},
        95: {"symbol": "Am", "name": "Americium", "mass": 243},
        96: {"symbol": "Cm", "name": "Curium", "mass": 247},
        97: {"symbol": "Bk", "name": "Berkelium", "mass": 247},
        98: {"symbol": "Cf", "name": "Californium", "mass": 251},
        99: {"symbol": "Es", "name": "Einsteinium", "mass": 252},
        100: {"symbol": "Fm", "name": "Fermium", "mass": 257},
        101: {"symbol": "Md", "name": "Mendelevium", "mass": 258},
        102: {"symbol": "No", "name": "Nobelium", "mass": 259},
        103: {"symbol": "Lr", "name": "Lawrencium", "mass": 266},
        104: {"symbol": "Rf", "name": "Rutherfordium", "mass": 267},
        105: {"symbol": "Db", "name": "Dubnium", "mass": 268},
        106: {"symbol": "Sg", "name": "Seaborgium", "mass": 269},
        107: {"symbol": "Bh", "name": "Bohrium", "mass": 270},
        108: {"symbol": "Hs", "name": "Hassium", "mass": 277},
        109: {"symbol": "Mt", "name": "Meitnerium", "mass": 278},
        110: {"symbol": "Ds", "name": "Darmstadtium", "mass": 281},
        111: {"symbol": "Rg", "name": "Roentgenium", "mass": 282},
        112: {"symbol": "Cn", "name": "Copernicium", "mass": 285},
        113: {"symbol": "Nh", "name": "Nihonium", "mass": 286},
        114: {"symbol": "Fl", "name": "Flerovium", "mass": 289},
        115: {"symbol": "Mc", "name": "Moscovium", "mass": 290},
        116: {"symbol": "Lv", "name": "Livermorium", "mass": 293},
        117: {"symbol": "Ts", "name": "Tennessine", "mass": 294},
        118: {"symbol": "Og", "name": "Oganesson", "mass": 294},
    }

    return elements[atomic_number]


