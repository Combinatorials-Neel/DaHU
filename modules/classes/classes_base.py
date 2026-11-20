"""
Define a base class to load hdf5 "ht_experiment" groups

"""
import h5py

from .functions_shared import *
from abc import ABC, abstractmethod


class HTExperiment(ABC):
    def __init__(self, data_path, positions_dict=None, additional_dict=None):
        self.data_path = convert_to_path(data_path)

        if data_path.suffix == ".hdf5":
            self.source_mode = "hdf5"
        else:
            self.source_mode = "raw"

        self.additional = additional_dict
        self.positions = positions_dict

        # Initialized attributes group, must be overridden in subclasses
        self.attributes = {}


    def _detect_data_path(self):
        """
        Function to detect whether data source is a compatible h5py.Group or raw files.

        :return:
        """
        # If data_path is a h5py.Group, check versioning and type
        if isinstance(self.data_path, h5py.Group):
            return True

        # If data_path is not a h5py.Group, make sure that it can be parsed as a Path and check type
        if not isinstance(self.data_path, h5py.Group):
            try:
                self.data_path = Path(self.data_path)
            except TypeError:
                raise TypeError("Couldn't parse data_path as a Path object. "
                                "data_path must be either an h5py.Group "
                                "or a parsable system path (pathlib.Path or str).")

        else:
            raise TypeError("Unsupported data_path type."
                            "data_path must be either an h5py.Group "
                            "or a parsable system path (pathlib.Path or str).")

    def get_position(self, position:tuple):
        """
        Return the HTPosition item corresponding to a given position
        If position doesn't exist, return the closest position with a warning

        :param position:
        :return:
        """
        return_htposition = None

        if str(position) in self.positions.keys():
            return_htposition = self.positions[str(position)]
        else:
            # Implement double checking in case of wrong indexing in dictionary
            pass

        if return_htposition is None:
            raise KeyError(f"Position {position} not found")

        return return_htposition

    def write_to_hdf5_group(self, hdf5_group: h5py.Group, group_name:str=""):
        experiment_group = hdf5_group.create_group(name=group_name)
        write_dict_to_hdf5_attrs(self.attributes, experiment_group)

        additional_scans_group = experiment_group.create_group(name="additional_scans")
        positions_group = experiment_group.create_group(name="positions")

        for index, htposition in self.additional.items():
            position_group = create_incremental_group(additional_scans_group, f"alignment")

            print(f"Writing additional scan {index}")
            htposition.write_to_hdf5_group(position_group)

        for position, htposition in self.positions.items():
            position_group = positions_group.create_group(str(position))

            print(f"Writing position {position}")
            htposition.write_to_hdf5_group(position_group)






#----------------------------------------------------------------------------------------------------------------------
class HTPosition(ABC):
    def __init__(self,
                 data_path: str | Path,
                 is_additional: bool,
                 position_path: str | Path | list[str | Path] | h5py.Group,
                 position: tuple[float, float],
                 index: float | int | str
                ):

        self.data_path = convert_to_path(data_path)

        self._set_source_mode(position_path)

        self.x_pos, self.y_pos = position
        self.index = str(index)

        self.loaded=False
        # Initialize subgroups as None
        self.instrument = None
        self.measurement = None
        self.results = None
        self.image = None

        # Tag used to assign measurement as additional scan or not
        self.is_additional = is_additional

        # Initialized attributes group, must be overridden in subclasses
        self.attributes = {}

            
    def _set_source_mode(self, position_path):
        if isinstance(position_path, h5py.Group):
            self.source_mode = "hdf5"
            self.position_path = position_path.name
        elif isinstance(position_path, (str, Path, list)):
            self.source_mode = "raw"
            if not isinstance(position_path, list):
                self.position_path = convert_to_path(position_path)
            else:
                self.position_path = [convert_to_path(x) for x in position_path]
        else:
            raise TypeError("Unsupported input for position_path of HTPosition class."
                            f" Object of type {type(self.position_path)} was passed"
                            " Supported inputs are h5py.Group of ht_type 'scan' or Path objects")

    @abstractmethod
    def load(self) -> None:
        """
        Subclass must override this. Called by self.write_to_hdf5.
        """

    def unload(self) -> None:
        """
        Unload all data from the class and set self.loaded to False

        Returns:
            None

        """
        self.instrument = None
        self.measurement = None
        self.results = None
        self.image = None

        self.loaded = False

    def write_to_hdf5_group(self, hdf5_group: h5py.Group):
        """

        Args:
            hdf5_group (h5py.Group):

        Returns:

        """
        if not self.loaded:
            self.load()

        write_dict_to_hdf5_attrs(self.attributes, hdf5_group)

        if self.instrument is not None:
            instrument_group = safe_create_new_subgroup(hdf5_group, new_subgroup_name="instrument")
            write_dict_to_hdf5_group(self.instrument, instrument_group)
        if self.measurement is not None:
            measurement_group = safe_create_new_subgroup(hdf5_group, new_subgroup_name="measurement")
            write_dict_to_hdf5_group(self.measurement, measurement_group)
            if self.image is not None:
                measurement_group.create_dataset(name="image", data=self.image)
        if self.results is not None:
            results_group = safe_create_new_subgroup(hdf5_group, new_subgroup_name="results")
            write_dict_to_hdf5_group(self.results, results_group)


        self.unload()

    def _read_from_hdf5(self):
        if self.source_mode != "hdf5":
            raise ValueError("Source mode must be 'hdf5'")

        if "additional_scans" in self.position_path:
            self.is_additional = True

        with h5py.File(self.data_path, "r") as hdf5_file:
            position_group = hdf5_file[self.position_path]
            self.instrument = read_hdf5_to_dict(position_group["instrument"])
            self.measurement = read_hdf5_to_dict(position_group["measurement"])
            self.results = read_hdf5_to_dict(position_group["results"])

        if "image" in self.measurement.keys():
            self.image = self.measurement.pop("image")

        self.loaded = True







#----------------------------------------------------------------------------------------------------------------------
class HTFile:
    def __init__(self,
                 file_path: str | Path | list[str | Path],
                 is_additional : bool,
                 x_pos: float,
                 y_pos: float,
                 index: int,
                 index_2: int | None = None,
                 ):

        if not isinstance(file_path, list):
            self.file_path = convert_to_path(file_path)
        else:
            self.file_path = [convert_to_path(x) for x in file_path]

        self.is_additional = is_additional
        self.x_pos = format_position_value(x_pos)
        self.y_pos = format_position_value(y_pos)
        if index_2 is not None:
            self.index = (index, index_2)
        else:
            self.index = index


#----------------------------------------------------------------------------------------------------------------------
class HTProcess(ABC):
    def __init__(self,
                 file_path: str | Path | list[str | Path],
                 ):

        if not isinstance(file_path, list):
            self.file_path = convert_to_path(file_path)
        else:
            self.file_path = [convert_to_path(x) for x in file_path]

        # Initialized attributes group, must be overridden in subclasses
        self.attributes = {}


