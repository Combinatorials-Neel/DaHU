from .functions_shared import *
from .classes_base import HTFile


def profil_split_value_unit(entry):
    """
    Some profilometry header entries are str type formatted as "[value] [unit]"
    This functions takes the full header entry as an input and gives out a value, unit tuple, with value as a float and unit as a str.
    """
    value = float(entry.split(" ")[0])
    unit = str(entry.split(" ")[1])
    unit_symbol = unit_to_symbol(unit)

    # Some units are in inches, convert to metric
    if unit_symbol == "in":
        value = value * 2.54
        unit_symbol = "cm"

    return value, unit_symbol


def profil_extract_index_from_asc2d(asc2d_file_path: str | Path) -> tuple [int | None, int | None]:
    """
    Extracts 'x' and 'y' from a .asc2d file header.
    Check for existence of the TargetName line and extract.
    Expected format is TargetName,5,5,(x,y)

    Args:
        asc2d_file_path (str | Path): path towards the .asc2d file to be checked

    Returns:
        tuple: (x, y) if the header matches the structure.
        tuple: (None, None) if the header doesn't match the structure.
    """

    with (open(asc2d_file_path) as asc2d_file):
        for line in iter.islice(asc2d_file, 15):
            if "TargetName" in line:
                match = re.search(r"\((\d+),(\d+)\)", line)
                if not match:
                    print(f"Couldn't extract position from TargetName line in {asc2d_file_path}. Found line: {line}")
                    return None, None

                y, x = match.groups() # Header tuple has format (y, x)
                return int(x), int(y)

        return None, None



def profil_validate_measurement(dir_path: str | Path) -> list[HTFile]:
    """ Scan a directory and validate that the files are a valid PROFIL measurement based off of these conditions:

    Profil measurements have n Name.asc2d files
    Every Name_(x,y).asc2d file must have a TargetName entry for position extraction

    Args:
        dir_path: Path to the directory containing the raw .asc2d files

    Returns:
        list: list of HTFiles items
    """
    valid_files = []  # list of valid files to export
    n_files = 0  # number of .asc2d files found

    dir_path = convert_to_path(dir_path)

    for filepath in safe_rglob(dir_path, "*.asc2d"):
        # Count all files with extension .asc2d
        n_files += 1
        # Check that file has a TargetName entry
        x_idx, y_idx = profil_extract_index_from_asc2d(filepath)
        if x_idx and y_idx:
            x, y = profil_calculate_wafer_positions(x_idx, y_idx)

            validated = HTFile(
                file_path=filepath,
                is_additional=False,
                x_pos=format_position_value(x),
                y_pos=format_position_value(y),
                index=x_idx,
                index_2=y_idx,
            )
            valid_files.append(validated)



    if len(valid_files) > 0:
        print(f"Validated {len(valid_files)} / {n_files} .asc2d files in {dir_path}")

    elif len(valid_files) == 0:
        print(f"No valid .asc2d files found in {dir_path}, check that files have TargetName in the header")

    elif n_files == 0:
        raise FileNotFoundError(f"Couldn't find any .asc2d files at {dir_path}. Check console for more details")

    return valid_files


def profil_calculate_wafer_positions(x_idx: int, y_idx: int,
                                  ) -> tuple[float, float]:
    """

    Args:
        x_idx: Index of measurement on the x-axis
        y_idx: Index of measurement on the y-axis

    Returns:
        tuple [float, float]: Calculated positions of x and y corresponding to the input

    """
    step_x = 5
    step_y = 5

    x_pos = (x_idx - 10) * step_x
    y_pos = (10 - y_idx) * step_y

    return format_position_value(x_pos), format_position_value(y_pos)



