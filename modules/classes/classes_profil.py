from .classes_base import *
from .functions_profil import *

PROFIL_WRITER_VERSION = 0.99

#----------------------------------------------------------------------------------------------------------------------
class ProfilExperiment(HTExperiment):
    def __init__(self, data_path: str | Path, positions_dict=None, additional_dict=None):
        super().__init__(data_path, positions_dict, additional_dict)

        self.attributes = {
            "HT_type": "profil",
            "profil_writer": PROFIL_WRITER_VERSION,
            "instrument": "Bruker Dektak XT"
        }

    @classmethod
    def from_raw(cls, raw_path: str | Path):
        additional_dict = {}
        positions_dict = {}

        valid_files = profil_validate_measurement(raw_path)
        for file in valid_files:
            if file.is_additional:
                additional_dict[f"{file.index}"] = ProfilPosition(raw_path,
                                                                is_additional=file.is_additional,
                                                                position_path=file.file_path,
                                                                position=(file.x_pos, file.y_pos),
                                                                index=file.index,
                                                                )
            else:
                positions_dict[f"({file.x_pos}, {file.y_pos})"] = ProfilPosition(raw_path,
                                                                               is_additional=file.is_additional,
                                                                               position_path=file.file_path,
                                                                               position=(file.x_pos, file.y_pos),
                                                                               index=file.index,
                                                                               )

        return cls(raw_path, positions_dict, additional_dict)

    @classmethod
    def from_hdf5(cls, hdf5_group: h5py.Group):
        raise NotImplemented


    def to_hdf5(self, hdf5_path: str | Path, dataset_name: str):
        raise NotImplemented


#----------------------------------------------------------------------------------------------------------------------
class ProfilPosition(HTPosition):
    UNIT_MAP = {
        "DataScale_um": mu.um,
        "ScanRes_um": mu.um
    }

    def __init__(self,
                 data_path: str | Path,
                 is_additional: bool,
                 position_path: str | Path,
                 position: tuple[float, float],
                 index: float | int | str
                 ):
        super().__init__(data_path, is_additional, position_path, position, index)

        self.attributes = {
            "ignored": False
        }


    def _read_header_from_file(self):
        header_dict = {}

        header_dict["x_pos"] = self.x_pos
        header_dict["y_pos"] = self.y_pos
        header_dict["index"] = self.index

        keys_with_units = ["DataScale", "EstimatedMeasure", "ScanDuration", "ScanLength", "ScanResolution", "ScanSpeed",
                           "StylusForce", "StylusScanRange", "Theta Axis", "X Axis", "Y Axis"]

        with open(self.position_path, "r") as file:
            lines = file.readlines()

        for line in lines[4:45]:
            split = line.strip().split(",")
            # Entries have format "Name, 5, 5, Value"
            key, value = split[0], split[-1]
            if key == "TargetName":
                # Specific format here: "TargetName,5,5,(a,b)"
                value = f"({split[-2].strip('(')},{split[-1].strip(')')})"
            if key in keys_with_units:
                value, unit = profil_split_value_unit(value)
                value = value * mu.Unit(unit)
            header_dict[key] = value

        # Remove unnecessary entries (duplicates, useless, etc.)
        del header_dict["FullFilename"]

        return header_dict

    def _read_data_from_file(self, header_length=46):
        asc2d_dataframe = pd.read_csv(self.position_path, skiprows=header_length)

        return {
            "Distance": asc2d_dataframe["y(um)"].values * mu.um,
            "Profile": asc2d_dataframe[" z(raw/unitless)"].values * mu.dimensionless_unscaled
        }


    def load(self):
        if self.source_mode == "hdf5":
            raise NotImplemented
        elif self.source_mode == "raw":
            self.instrument = self._read_header_from_file()
            self.measurement = self._read_data_from_file()
            self.loaded = True
            return self
        else:
            raise ValueError(f"Unknown source mode: {self.source_mode}")


