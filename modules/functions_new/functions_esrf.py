from .functions_shared import *
from .functions_smartlab import xrd_q_tth
from .classes_base import *

def esrf_check_if_alignment(hdf5_group) -> tuple[bool, str|None]:
    """
    Check if a given hdf5 group is an alignment scan or not
    An alignment scan is usually defined by the use of an ascan or fscan function, along a predefined set of axes
    Args:
        hdf5_group: hdf5 group to check. Must come from a NX file from ESRF/BM02

    Returns:
        bool: True if an alignment scan or False otherwise
        str: Type of the alignment scan
    """
    title = str(hdf5_group["title"][()])

    alignment_functions = ["ascan", "fscan"]
    alignment_axes = ["kth", "th", "ome", "tsz", "h2tx", "h2ty", "h2tz"]

    for function in alignment_functions:
        if function in title:
            for ax in alignment_axes:
                if ax in title:
                    return True, ax

    return False, None


def esrf_check_if_measurement(hdf5_group) -> bool:
    """
    Check if a given hdf5 group is a measurement shot
    Measurements are done through the ct function
    Args:
        hdf5_group: hdf5 group to check. Must come from a NX file from ESRF/BM02

    Returns:
        bool: True if a measurement shot or False otherwise
    """
    title = str(hdf5_group["title"][()])

    if "ct" in title:
        return True

    return False

def return_virtual_source_path(hdf5_group):
    """
    Return the source path of a virtual HDF5 dataset

    Args:
        hdf5_group: dataset_group

    Returns:

    """

    if not hdf5_group.is_virtual:
        raise TypeError("Given dataset needs to be a virtual dataset")

    # Get the dataset creation property list (DCPL)
    dcpl = hdf5_group.id.get_create_plist()

    # Get number of virtual mappings
    num_sources = dcpl.get_virtual_count()

    # Loop through all source mappings
    for i in range(num_sources):
        src_file = dcpl.get_virtual_filename(i)  # Source file (can be '.' if same file)

        src_file_path = Path(
            src_file.decode() if isinstance(src_file, bytes) else src_file
        )

        return src_file_path

def esrf_find_root_dirs(dir_path: str | Path) -> tuple[Path | None, Path | None]:
    """
    Scan a directory to find "RAW_DATA" and "PROCESSED_DATA" directories, which serve as a starting point for ESRF parsing

    Args:
        dir_path: directory to be scanned

    Returns:
        Path: path to the "RAW_DATA" directory
        Path: path to the "PROCESSED_DATA" directory

    """
    if dir_path.is_dir() and (dir_path / "PROCESSED_DATA").is_dir() and (dir_path / "RAW_DATA").is_dir():
        raw_dir_path = dir_path / "RAW_DATA"
        processed_dir_path = dir_path / "PROCESSED_DATA"
        return raw_dir_path, processed_dir_path
    for path in safe_rglob():
        if path.is_dir() and (path / "PROCESSED_DATA").is_dir() and (path / "RAW_DATA").is_dir():
            raw_dir_path = path / "RAW_DATA"
            processed_dir_path = path / "PROCESSED_DATA"
            return raw_dir_path, processed_dir_path

    return None, None

def esrf_find_h5_files(dir_path: str | Path) -> tuple[Path | None, Path | None]:
    """
    Scan a directory to find the .h5 files of an ESRF measurement for parsing

    Args:
        dir_path: directory to be scanned

    Returns:
        Path: path to the "RAW_DATA" .h5 file
        Path: path to the "PROCESSED_DATA" .h5 file

    """
    raw_dir_path, processed_dir_path = esrf_find_root_dirs(dir_path)

    if raw_dir_path and processed_dir_path:
        # Check that PROCESSED_DATA has a single .h5 file
        processed_glob = safe_rglob(processed_dir_path, pattern="*.h5")
        if len(processed_glob) == 1:
            processed_check = True
            processed_h5_path = processed_glob[0]
        elif len(processed_glob) > 1:
            raise FileNotFoundError(f"Found more than 1 .h5 file in {processed_dir_path}")
        else:
            raise FileNotFoundError(f"Couldn't find a .h5 file in {processed_dir_path}")

        # Check that RAW_DATA has a corresponding .h5 file
        raw_glob = safe_rglob(raw_dir_path, pattern=processed_h5_path.name)
        if len(raw_glob) == 1:
            raw_check = True
            raw_h5_path = raw_glob[0]
        else:
            raise FileNotFoundError(f"Couldn't find {processed_h5_path.name} in {raw_dir_path}.")

        if raw_check and processed_check:
            return (raw_h5_path, processed_h5_path)

    return None, None



def esrf_validate_measurement(dir_path: str | Path) -> list[HTFile]:
    """ Scan a directory and validate that the files are a valid esrf measurement based off of these conditions:

    ESRF measurements have 2 sub dirs: "PROCESSED_DATA" and "RAW_DATA"
    "PROCESSED DATA" has a single .h5 file
    "RAW DATA" has a .h5 file with the same name as the processed file
    and n sub dirs with the .h5 containing the image

    Args:
        dir_path (str | Path): Path to the directory containing the raw .txt files

    Returns:
        list: list of HTFiles items
    """
    valid_files = []  # list of valid files to export

    dir_path = convert_to_path(dir_path)

    # Check that PROCESSED_DATA and RAW_DATA exist
    raw_h5_path, processed_h5_path = esrf_find_h5_files(dir_path)

    with h5py.File(raw_h5_path, "r") as raw_file:
        for name, group in raw_file.items():
            # Check that the scan completed successfully
            end_reason = group["end_reason"][()].decode()

            if end_reason != "SUCCESS":
                print(f"{name} has end reason {end_reason}, skipping")
                continue

            # Check if group corresponds to an alignment scan
            is_measurement = esrf_check_if_measurement(group)
            is_alignment, alignment_type = esrf_check_if_alignment(group)

            x = group["instrument/positioners/xsamp"][()]
            y = group["instrument/positioners/ysamp"][()]
            index = name

            # For measurement type, ensure that the path to the image .h5 is working
            if is_measurement:
                cdte_group = group["measurement"].get("CdTe")
                cdte_path = raw_h5_path.parent / return_virtual_source_path(cdte_group)
            elif is_alignment:
                cdte_path = ""

            if all(v is not None for v in (x, y, index)):
                validated = HTFile(
                    file_path=[raw_h5_path, processed_h5_path, cdte_path],
                    is_additional=is_alignment,
                    x_pos=x,
                    y_pos=y,
                    index=index,
                )
                valid_files.append(validated)

    if len(valid_files) > 0:
        print(f"Validated {len(valid_files)} ESRF entries in {dir_path}")

    elif len(valid_files) == 0:
        print(f"No valid files found in {dir_path}")


    return valid_files