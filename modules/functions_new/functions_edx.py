from .functions_shared import *
from .classes_base import HTFile
import xml.etree.ElementTree as et


def edx_check_for_quantification_results(spx_file_path: str | Path):
    """For a given .spx file, check for the existence of a "Results" group.

    Args:
        spx_file_path (str | Path): path towards the .spx file to be checked

    Returns:
        bool: True if the "Results" group exists, False otherwise
    """
    spx_file_path = convert_to_path(spx_file_path)

    try:
        # Parse the .spx file
        tree = et.parse(spx_file_path)
        root = tree.getroot()

        # Iterate through all ClassInstance elements
        for class_instance in root.findall('.//ClassInstance'):
            if class_instance.get('Name') == "Results":
                return True
        print(f"No quantifications results found in {spx_file_path}")
        return False
    except et.ParseError as e:
        print(f"Error parsing .spx file: {e}")
        return False
    except FileNotFoundError:
        print(f"File not found: {spx_file_path}")
        return False


def edx_extract_index_from_spx_filepath(spx_file_path: str | Path) -> tuple [int | None, int | None]:
    """
    Extracts 'x' and 'y' from an edx file path like 'Spectrum_(x, y).spx'.

    Args:
        spx_file_path (str | Path): path towards the .spx file to be checked

    Returns:
        tuple: (x, y) if the filename matches the structure.
        tuple: (None, None) if the filename doesn't match the structure.
    """

    file_path = convert_to_path(spx_file_path)
    file_name = file_path.name

    pattern = r'^Spectrum_\((\d+),\s*(\d+)\)\.spx$'
    match = re.fullmatch(pattern, file_name)

    if not match:
        print(f"Filename '{file_name}' does not match the expected structure 'Spectrum_(x, y).spx'.")
        return None, None

    x, y = match.groups()
    return int(x), int(y)


def edx_validate_measurement(dir_path: str | Path) -> list[HTFile]:
    """ Scan a directory and validate that the files are a valid EDX measurement based off of these conditions:

    EDX measurements have 1 Profile.rtj2 file and n Spectrum_(x,y).spx files
    (x,y) tuples of position must be able to be extracted from the filename
    Every Spectrum_(x,y).spx file must have quantification information

    Args:
        dir_path: Path to the directory containing the raw .spx files

    Returns:
        list: list of HTFiles items
    """
    valid_files = []  # list of valid files to export
    buffer_dict = {} # dict to buffer validated files before calculating positions
    n_spx = 0  # number of .spx files found
    rtj2_check = False # Check for presence of Profile.rtj2 file
    spx_check = False # Check for presence of any spx files

    dir_path = convert_to_path(dir_path)

    for filepath in safe_rglob(dir_path):
        if filepath.name == "Profile.rtj2":  # Check for a unique Profile.rtj2 file
            if not rtj2_check:
                # valid_files.append(filepath)
                rtj2_check = True
            else:
                print(f"Multiple Profile.rtj2 files found in {dir_path}")

        elif filepath.suffix == ".spx":
            n_spx += 1
            spx_check = True
            # Check that positions can be extracted from the filename
            x_idx, y_idx =  edx_extract_index_from_spx_filepath(filepath)
            if x_idx and y_idx:
                # Check that quantification results are present in the file
                if edx_check_for_quantification_results(filepath):
                    # Assign validated files to buffer
                    buffer_dict[f"{x_idx},{y_idx}"] = filepath

    x_idx_max, y_idx_max = edx_find_max_idx(buffer_dict)
    for key, filepath in buffer_dict.items():
        x_idx, y_idx = key.split(",")
        x_idx = int(x_idx)
        y_idx = int(y_idx)
        x, y = edx_calculate_wafer_positions(x_idx, y_idx, x_idx_max, y_idx_max)

        validated = HTFile(
            file_path=filepath,
            is_additional=False,
            x_pos=x,
            y_pos=y,
            index=x_idx,
            index_2=y_idx,
        )
        valid_files.append(validated)


    if rtj2_check and n_spx > 0:
        print(f"Validated {len(valid_files)} / {n_spx}.spx files in {dir_path}")

    elif n_spx == 0 and spx_check:
        print(
            f"Found {n_spx} .spx files in {dir_path} that couldn't be validated. Check presence of quantification results and name structure")

    elif not rtj2_check:
        print(f"Couldn't locate Profile.rtj2 in {dir_path}")

    else:
        print(f"Couldn't validate EDX measurement in {dir_path}")

    if not valid_files:
        raise FileNotFoundError(f"Couldn't find a valid .spx file at {dir_path}. Check console for more details")

    return valid_files


def edx_find_max_idx(file_input: list| dict) -> tuple[int, int]:
    """
    Find maximum indexes in x and y of the valid files in the class

    Args:
        file_input: list of paths to .spx files or dict from edx_validate_measurement

    Returns:
        tuple [int, int]: maximum values found for each index as tuple (x,y)
    """
    max_x = int(0)
    max_y = int(0)

    if isinstance(file_input, list):
        for file_name in file_input:
            scan_numbers = edx_extract_index_from_spx_filepath(file_name)
            if scan_numbers[0] > max_x:
                max_x = scan_numbers[0]
            if scan_numbers[1] > max_y:
                max_y = scan_numbers[1]

    elif isinstance(file_input, dict):
        try:
            for index in file_input.keys():
                x_idx, y_idx = index.split(",")
                x_idx = int(x_idx)
                y_idx = int(y_idx)

                if x_idx > max_x:
                    max_x = x_idx
                if y_idx > max_y:
                    max_y = y_idx
        except ValueError:
            raise ValueError("Error while parsing dict. Ensure that the passed dict is from the edx_validate_measurement function")

    else:
        raise TypeError("Unsupported input. Must be either list or dict from edx_validate_measurement")

    return int(max_x), int(max_y)


def edx_calculate_wafer_positions(x_idx: int, y_idx: int,
                                  max_x_idx: int,
                                  max_y_idx: int,
                                  x_range: tuple[float | int, float | int]=(-40, 40),
                                  y_range: tuple[float | int, float | int]=(-40, 40)
                                  ) -> tuple[float, float]:
    """

    Args:
        x_idx: Index of measurement on the x-axis
        y_idx: Index of measurement on the y-axis
        max_x_idx: Maximum of x_idx for the considered scan
        max_y_idx: Maximum of y_idx for the considered scan
        x_range: Range of measurement on the x-axis (mm)
        y_range: Range of measurement on the y-axis (mm)

    Returns:
        tuple [float, float]: Calculated positions of x and y corresponding to the input

    """
    if not isinstance(x_idx, int) or not isinstance(y_idx, int):
        raise ValueError("x_idx and y_idx must be integers")

    step_x = (np.abs(x_range[0]) + np.abs(x_range[1])) / (max_x_idx - 1)
    step_y = (np.abs(y_range[0]) + np.abs(y_range[1])) / (max_y_idx - 1)

    x_pos = -((x_idx - 1) * step_x + x_range[0])
    y_pos = (y_idx - 1) * step_y + y_range[0]

    return format_position_value(x_pos), format_position_value(y_pos)