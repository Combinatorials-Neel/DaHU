from .classes_base import *
from .functions_moke import *

MOKE_WRITER_VERSION = 0.99

#----------------------------------------------------------------------------------------------------------------------
class MokeExperiment(HTExperiment):
    def __init__(self, data_path: str | Path, positions_dict=None, additional_dict=None):
        super().__init__(data_path, positions_dict, additional_dict)

        self.attributes = {
            "HT_type": "moke",
            "moke_writer": MOKE_WRITER_VERSION,
            "instrument": "SMOKE"
        }

    @classmethod
    def from_raw(cls, raw_path: str | Path):
        additional_dict = {}
        positions_dict = {}

        valid_files = moke_validate_measurement(raw_path)
        for file in valid_files:
            if file.is_additional:
                additional_dict[f"{file.index}"] = MokePosition(raw_path,
                                                                is_additional=file.is_additional,
                                                                position_path=file.file_path,
                                                                position=(file.x_pos, file.y_pos),
                                                                index=file.index,
                                                                )
            else:
                positions_dict[f"({file.x_pos}, {file.y_pos})"] = MokePosition(raw_path,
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
class MokePosition(HTPosition):
    UNIT_MAP = {
    }

    def __init__(self,
                 data_path: str | Path,
                 is_additional: bool,
                 position_path: str | Path | list[str | Path],
                 position: tuple[float, float],
                 index: float | int | str
                 ):
        super().__init__(data_path, is_additional, position_path, position, index)

        self.attributes = {
            "ignored": False
        }

        for file in self.position_path:
            if 'magnetization' in file.name:
                self.mag_path = file
            if 'pulse' in file.name:
                self.pulse_path = file
            if 'sum' in file.name:
                self.sum_path = file


    # ------------------------------------------------------------------

    def _read_header_from_file(self) -> dict:
        info_file_path = self.data_path / f"info.txt"
        header_dict = {"x_pos": self.x_pos, "y_pos": self.y_pos, "index": self.index}

        with open(info_file_path, 'r') as file:
            lines = file.readlines()

        header_dict["Dataset name"] = lines[0].strip().replace("#", "")
        header_dict["Date"] = lines[1].strip().replace("#", "")
        for line in lines[2:]:
            key, value = line.strip().split("=")
            header_dict[key] = value

        return header_dict

    def _read_data_from_file(self):
        measurement_dict = defaultdict(dict)

        # Read magnetization trace
        mag = pd.read_table(self.mag_path)
        mag = mag.iloc[:, :-1]
        mag_data = mag.values

        # Read pulse trace
        pul = pd.read_table(self.pulse_path)
        pul = pul.iloc[:, :-1]
        pul_data = pul.values

        # Read sum trace
        sum = pd.read_table(self.sum_path)
        sum = sum.iloc[:, :-1]
        sum_data = sum.values

        # Iterate over all moke shots
        for i in range(mag.shape[1]):
            mag_slice = mag_data[:,i]
            pul_slice = pul_data[:,i]
            sum_slice = sum_data[:,i]

            # Integrate pulse trace gives a field trace (non-calibrated, units are V)
            field_slice = moke_make_field_array(pul_slice)

            # Normalize magnetization trace by sum trace to remove the contribution of reflectivity to the signal
            kerr_slice = mag_slice / sum_slice

            measurement_dict[f"shot_{i+1}"] = {
            "diff": mag_slice * mu.V,
            "pulse": pul_slice * mu.V,
            "sum": sum_slice * mu.V,
            # "field": field_slice * mu.V,
            # "moke": kerr_slice * mu.degree,
        }

        # Integrate pulse trace gives a field trace (non-calibrated, units are V)
        mag_mean = np.mean(mag_data, axis=1)
        pul_mean = np.mean(pul_data, axis=1)
        sum_mean = np.mean(sum_data, axis=1)

        field_mean = moke_make_field_array(pul_mean)

        # Normalize magnetization trace by sum trace to remove the contribution of reflectivity to the signal
        kerr_mean = mag_mean / sum_mean

        # Generate a time array
        time_step = 0.05  # Time step in microseconds
        time_data = np.array([j * time_step for j in range(len(mag_mean))])

        return {
            "diff": mag_mean * mu.V,
            "pulse": pul_mean * mu.V,
            "sum": sum_mean * mu.V,
            "time": time_data * mu.us,
            # "field": me.Entity(ontology_label="MokeAppliedField", value=field_mean * mu.V),
            # "moke": me.Entity(ontology_label="MokeKerrSignal", value=kerr_mean * mu.degree),
            **measurement_dict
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


    # ------------------------------------------------------------------
