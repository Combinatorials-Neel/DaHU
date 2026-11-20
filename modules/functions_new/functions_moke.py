from .functions_shared import *
from .classes_base import *

def moke_extract_position_from_txt_filepath(txt_file_path: str | Path) -> tuple [int | None, float | None, float | None]:
    """
    Extracts 'scan_number', 'x' and 'y' from a moke text file path like 'p"N"_x"X"_y"Y"_type'
    Args:
        txt_file_path (str | Path): path towards the .txt file to be checked

    Returns:
        tuple: (n, x, y) if the filename matches the structure.
        tuple: (None, None, None) if the filename doesn't match the structure.
    """
    txt_file_path = convert_to_path(txt_file_path)
    file_name = txt_file_path.stem

    pattern = r"p(\d+)_x(-?\d+(?:\.\d+)?)_y(-?\d+(?:\.\d+)?)"
    match = re.search(pattern, file_name)

    if not match:
        print(f"Filename '{file_name}' does not match the expected structure 'pN_xX_yY_type'")
        return None, None, None

    n, x, y = match.groups()
    return int(n), float(x), float(y)


def moke_group_measurement_filepaths(dir_path: str | Path) -> dict:
    """
    Generates a dictionary of lists of moke measurement files sorted by measurement p-number

    Args:
        dir_path (str | Path): Folder path containing the measurements to be parsed

    Returns:
        dict: Structure = {p-number:[file_path_1.txt, file_path_2.txt, ...], ...}

    """
    dir_path = convert_to_path(dir_path)

    grouped_dict = defaultdict(list)
    pattern = r"^p(\d+)" # Extract p_number from measurement name
    for file_path in safe_rglob(dir_path, pattern='p*.txt'):
        file_name = file_path.name
        match = re.search(pattern, str(file_name))
        if match:
            p_number = match.group(1)
            file_path = dir_path / file_name
            grouped_dict[p_number].append(file_path) # Dictionary with measurements grouped by p_number

    return grouped_dict

def moke_validate_measurement(dir_path: str | Path) -> list[HTFile]:
    """ Scan a directory and validate that the files are a valid MOKE measurement based off of these conditions:

    MOKE measurements have 1 info.txt file and n sets of 3 'pN_xX_yY_type.txt' files
    Types are "magnetization", "pulse" and "sum"
    (x,y) tuples of position must be able to be extracted from the filename, as well as the n scan number

    Args:
        dir_path (str | Path): Path to the directory containing the raw .txt files

    Returns:
        list: list of HTFiles items
    """
    valid_files = []  # list of valid files to export
    n_files = 0 # number of sets of 3 .txt files found
    info_check = False

    dir_path = convert_to_path(dir_path)

    for filepath in safe_rglob(dir_path, "info.txt"):
        if filepath.name == "info.txt":
            if not info_check:
                info_check = True
            else:
                raise Exception(f"Multiple info.txt files found in {dir_path}. Double check measurement")
        if not info_check:
            raise Exception(f"Couldn't locate info.txt in {dir_path}")

    grouped_measurements = moke_group_measurement_filepaths(dir_path)
    for index in grouped_measurements.keys():
        n_files += len(grouped_measurements[index])
        # Entries must have 3 files
        if len(grouped_measurements[index]) == 3:
            n, x, y = moke_extract_position_from_txt_filepath(grouped_measurements[index][0])
            if all(v is not None for v in (x, y, n)):
                validated = HTFile(
                    file_path=grouped_measurements[index],
                    is_additional=False,
                    x_pos=format_position_value(x),
                    y_pos=format_position_value(y),
                    index=n,
                )
                valid_files.append(validated)
            else:
                print("error", grouped_measurements[index])
        else:
            print("error", grouped_measurements[index])

    if len(valid_files) > 0:
        print(f"Validated {len(valid_files)*3} / {n_files} .txt files in {dir_path}")

    elif len(valid_files) == 0:
        print(f"No valid .txt files found in {dir_path}")

    elif n_files == 0:
        raise FileNotFoundError(f"Couldn't find a valid .txt file at {dir_path}. Check console for more details")

    return valid_files


def moke_make_field_array(pulse_array):
    """

    Args:
        pulse_array:

    Returns:

    """
    pulse_array = pulse_array.copy()

    # Clean up noise in the signal (two specific values of noise)
    pulse_array[(np.abs(pulse_array) >= 0.0016666) & (np.abs(pulse_array) <= 0.0016668)] = 0
    pulse_array[(np.abs(pulse_array) >= 0.0045) & (np.abs(pulse_array) <= 0.0055)] = 0

    # Set NaN where the pulse is 0 to isolate the moments where the pulse actually happens
    pulse_array[pulse_array == 0] = np.nan
    isnan = np.isnan(pulse_array)

    # cumulative sum treating NaNs as 0
    field_array = np.cumsum(np.where(isnan, 0, pulse_array))

    # put NaNs back where they originally were
    field_array[isnan] = np.nan

    return field_array