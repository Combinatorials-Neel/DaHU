from .classes_base import *
from .functions_esrf import *

ESRF_WRITER_VERSION = 0.99

#----------------------------------------------------------------------------------------------------------------------
class ESRFExperiment(HTExperiment):
    def __init__(self, data_path: str | Path, positions_dict=None, additional_dict=None):
        super().__init__(data_path, positions_dict, additional_dict)

        self.attributes = {
            "HT_type": "xrd_wafer",
            "esrf_writer": ESRF_WRITER_VERSION,
            "instrument": "BM02 ESRF"
        }


    @classmethod
    def from_raw(cls, raw_path: str | Path):
        additional_dict = {}
        positions_dict = {}

        valid_files = esrf_validate_measurement(raw_path)
        for file in valid_files:
            if file.is_additional:
                additional_dict[f"{file.index}"] = ESRFPosition(raw_path,
                                                                is_additional=file.is_additional,
                                                                position_path=file.file_path,
                                                                position=(file.x_pos, file.y_pos),
                                                                index=file.index,
                                                                )
            else:
                positions_dict[f"({file.x_pos}, {file.y_pos})"] = ESRFPosition(raw_path,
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
class ESRFPosition(HTPosition):
    UNIT_MAP = {
    }

    def __init__(self,
                 data_path: str | Path,
                 is_additional: bool,
                 position_path: str | Path | list[str | Path],
                 position: tuple[float, float],
                 index: float | int | str,
                 ):

        super().__init__(data_path, is_additional, position_path, position, index)

        self.attributes = {
            "ignored": False
        }

        self.cdte_path = None

        for file in self.position_path:
            if "CdTe" in file.name:
                self.cdte_path = file
            if "RAW_DATA" in str(file) and "CdTe" not in str(file):
                self.raw_h5_path = file
            elif "PROCESSED_DATA" in str(file):
                self.processed_h5_path = file

    # ------------------------------------------------------------------

    def _read_header_from_file(self) -> dict:
        header_dict = defaultdict(dict)

        header_dict["x_pos"] = self.x_pos
        header_dict["y_pos"] = self.y_pos
        header_dict["index"] = self.index

        with h5py.File(self.raw_h5_path, "r") as file:

            instrument_group = file[f"{self.index}/instrument"]
            header_dict = read_hdf5_to_dict(instrument_group)
            # Clean up image duplicates if existing
            try:
                del header_dict["CdTe"]["data"]
                del header_dict["CdTe"]["image"]
            except KeyError:
                pass

        with h5py.File(self.processed_h5_path, "r") as file:
            integrated_header_group = file[f"{self.index}/CdTe_integrate/configuration"]
            header_dict["integrated"] = read_hdf5_to_dict(integrated_header_group)

        return header_dict

    def _read_data_from_file(self):
        integrated_dict = {}
        roi_dict = defaultdict(dict)

        if not self.is_additional:
            # Parse integrated group. Skip for additional measurements (integrated doesn't make sense for alignment scans)
            with h5py.File(self.processed_h5_path, "r") as file:
                position_group = file[f"{self.index}"]
                integrated_group = position_group["CdTe_integrate/integrated"]

                # Read q and fix units as 1/nm
                q_group = integrated_group["q"]
                q_list = q_group[()]
                if q_group.attrs["units"] == "A^-1":
                    q_list = q_list * 10
                elif q_group.attrs["units"] == "nm^-1":
                    pass
                else:
                    raise ValueError(f"Unrecognized units for q group in {self.index}: {q_group.attrs['units']}")

                # Reshape intensity dataset (1, 3000) -> (3000,)
                intensity_list = integrated_group["intensity"][()].squeeze()

                # Read energy from file and calculate tth
                energy = position_group["instrument/energy/data"][()][0]
                tth_list = xrd_q_tth(q_list, energy)

                # De-normalize by the sum of counts on the image to get counts
                total_counts = np.sum(position_group["measurement/CdTe"][()])
                counts_list = intensity_list * total_counts

            integrated_dict = {
                "q": q_list / mu.nm,
                "tth": tth_list * mu.deg,
                "intensity": intensity_list * mu.dimensionless_unscaled,
                "counts": counts_list * mu.dimensionless_unscaled
            }

        # Parse ROI and Fluo data. Fluo data is skipped for alignment scans
        with h5py.File(self.raw_h5_path, "r") as file:
            position_group = file[f"{self.index}"]
            measurement_group = position_group["measurement"]

            for name, group in measurement_group.items():
                if not self.is_additional:
                    if "falconx" in name:
                        roi_dict["falconx"][name] = group[()].squeeze()
                if "CdTe_" in name:
                    roi_name = name.split("_")[1]
                    roi_dict[f"CdTe_{roi_name}"][name] = group[()].squeeze()

        return {**integrated_dict, **roi_dict}

    def _read_image_from_file(self):
        if self.cdte_path:
            with h5py.File(self.cdte_path, "r") as file:
                image_array = file["entry_0000/measurement/data"][()].squeeze()
            return image_array
        return None


    def load(self):
        if self.source_mode == "hdf5":
            raise NotImplemented
        elif self.source_mode == "raw":
            self.instrument = self._read_header_from_file()
            self.measurement = self._read_data_from_file()
            self.image = self._read_image_from_file()
            self.loaded = True
            return self
        else:
            raise ValueError(f"Unknown source mode: {self.source_mode}")