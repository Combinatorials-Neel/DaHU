from .functions_shared import *
from .classes_base import HTFile
def xrd_q_tth(q_list: list, energy: float) -> list[float]:
    """
    Transform q to tth values for a given energy

    Args:
        q_list: list of q values (1/nm)
        energy: energy of the beam (keV)

    Returns:
        list: list of tth values (degrees)

    """
    constant = 1.2363 # hc/e in keV.nm
    wavelength = constant / energy # in nm
    to_theta = lambda q: np.arcsin(q * wavelength / (4 * np.pi))  # in rad
    to_degree = lambda t: t * 180 / np.pi

    tth_list = [
        2 * to_degree(to_theta(q)) for q in q_list
    ]

    return tth_list

def xrd_tth_q(tth_list: list, energy: float) -> list[float]:
    """
    Transform tth to q values for a given energy

    Args:
        tth_list: list of tth values (degrees)
        energy: energy of the beam (keV)

    Returns:
        list: list of tth values (1/nm)

    """
    constant = 1.2363  # hc/e in keV.nm
    wavelength = constant / energy  # in nm
    to_rad = lambda t: t * np.pi / 180
    to_q = lambda t: (4*np.pi)/wavelength * np.sin(t/2)

    q_list = [to_q(to_rad(tth)) for tth in tth_list]

    return q_list

def smartlab_get_scan_numbers(file_name: str) -> int | None:
    """
    Returns the scan index from a given file

    Args:
        file_name:

    Returns:

    """
    pattern = r"_(\d+)(?:_\d+)?\."  # Regular expression to match with all different filename structures (img and ras/lst)
    match = re.search(pattern, file_name)
    if match:
        return int(match.group(1))
    else:
        print(f"Filename '{file_name}' does not match the expected structure 'name_scannumber.extension'")
        return None


def smartlab_group_measurement_filepaths(dir_path: str | Path, authorized_extensions:list | None=None) -> dict:
    """
    Scan a directory and group smartlab measurement files by indexes

    Args:
        dir_path: path to the directory to be scanned
        authorized_extensions: file extensions to be considered when parsing

    Returns:
        dict: dict of grouped measurement file paths, structured as {"n: [.ras, .img, .lst], "n+1": [], ...}

    """
    if authorized_extensions is None:
        authorized_extensions = [".ras", ".lst", ".img"]

    grouped_dictionary = defaultdict(list)
    files = [f for f in safe_rglob(dir_path) if f.suffix.lower() in authorized_extensions]
    for filename in files:
        scan_numbers = smartlab_get_scan_numbers(filename.name)
        grouped_dictionary[scan_numbers].append(filename)

    return grouped_dictionary

def smartlab_read_positions_from_ras(file_path: str | Path) -> tuple[float|None, float|None]:
    x, y = None, None
    with open(file_path, "r", encoding="iso-8859-1") as file:
        lines = file.readlines()

    for line in lines:
        if "MEAS_COND_AXIS_POSITION-6" in line:
            xline = line.strip().split(" ", 1)
            x = float(xline[1].strip('"'))
        if "MEAS_COND_AXIS_POSITION-7" in line:
            yline = line.strip().split(" ", 1)
            y = float(yline[1].strip('"'))

    if None not in (x, y):
        return format_position_value(x), format_position_value(y)
    else:
        print(f"Couldn't read positions from {file_path}")
        return None, None

def smartlab_validate_measurement(dir_path: str | Path) -> list[HTFile]:
    """ Scan a directory and validate that the files are a valid smartlab measurement based off of these conditions:

    Smartlab measurements have n sets of 2 files "name_xxxyyy.ras/img"
    x, y positions must be extracted from the .ras file header, and index xxxyyy must be extracted from the filename

    Args:
        dir_path (str | Path): Path to the directory containing the raw .txt files

    Returns:
        list: list of HTFiles items
    """
    valid_files = []  # list of valid files to export
    n_files = 0 # number of sets of 3 .txt files found
    necessary_files = [".ras", ".img"] #add lst for results parsing

    dir_path = convert_to_path(dir_path)

    grouped_measurements = smartlab_group_measurement_filepaths(dir_path, authorized_extensions=necessary_files)
    print(grouped_measurements)
    for index in grouped_measurements.keys():
        n_files += len(grouped_measurements[index])
        if len(grouped_measurements[index]) == len(necessary_files):
            x, y = smartlab_read_positions_from_ras(grouped_measurements[index][0])
            if all(v is not None for v in (x, y, index)):
                validated=HTFile(
                    file_path=grouped_measurements[index],
                    is_additional=False,
                    x_pos=x,
                    y_pos=y,
                    index=index
                )
                valid_files.append(validated)
            else:
                print(f"Error reading positions / index, n={index}, x={x}, y={y}")
        else:
            print(f"Index {index} seems incomplete, only {len(grouped_measurements[index])} files found")

    if len(valid_files) > 0:
        print(f"Validated {len(valid_files)*len(necessary_files)} / {n_files} .ras .img files in {dir_path}")

    elif len(valid_files) == 0:
        print(f"No valid files found in {dir_path}")

    elif n_files == 0:
        raise FileNotFoundError(f"No valid files found in {dir_path}")

    return valid_files
