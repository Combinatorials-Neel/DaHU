from .classes_base import *
from .functions_smartlab import *
import fabio

SMARTLAB_WRITER_VERSION = 0.99

#----------------------------------------------------------------------------------------------------------------------
class SmartlabExperiment(HTExperiment):
    def __init__(self, data_path: str | Path, positions_dict=None, additional_dict=None):
        super().__init__(data_path, positions_dict, additional_dict)

        self.attributes = {
            "HT_type": "xrd_wafer",
            "smartlab_writer": 0.9,
            "instrument": "Rigaku Smartlab"
        }

    @classmethod
    def from_raw(cls, raw_path: str | Path):
        additional_dict = {}
        positions_dict = {}

        valid_files = smartlab_validate_measurement(raw_path)
        for file in valid_files:
            if file.is_additional:
                additional_dict[f"{file.index}"] = SmartlabPosition(raw_path,
                                                                is_additional=file.is_additional,
                                                                position_path=file.file_path,
                                                                position=(file.x_pos, file.y_pos),
                                                                index=file.index,
                                                                )
            else:
                positions_dict[f"({file.x_pos}, {file.y_pos})"] = SmartlabPosition(raw_path,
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
class SmartlabPosition(HTPosition):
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
            if ".ras" in file.name:
                self.ras_path = file
            elif ".img" in file.name:
                self.img_path = file

    # ------------------------------------------------------------------

    def _read_header_from_file(self) -> dict:
        header_dict = defaultdict(dict)

        header_dict["x_pos"] = self.x_pos
        header_dict["y_pos"] = self.y_pos
        header_dict["index"] = self.index

        with open(self.ras_path, "r", encoding="iso-8859-1") as file:
            lines = file.readlines()

        parse_ignore = [
            "*RAS_DATA_START",
            "*RAS_HEADER_START",
            "*RAS_HEADER_END",
            "*RAS_INT_START",
            "*RAS_INT_END",
            "*RAS_DATA_END",
            "*FILE_USERGROUP",
            "*FILE_PART_ID",
            "*FILE_OPERATOR",
            "*FILE_MEMO",
            "*FILE_MD5"
        ]

        for line in lines:
            # Header lines start with ("*")
            if line.startswith("*"):
                # Some lines don't have a value, skip those
                try:
                    key, value = line.strip().split(" ", 1)
                except ValueError:
                    continue

                if not value:
                    continue
                # *DISP tagged lines are only used for plots in the Smartlab software
                if key.startswith("*DISP"):
                    continue

                elif key.startswith("*FILE"):
                    key.replace("*FILE", "")
                    header_dict["FILE"][key] = str(value).strip()

                elif key.startswith("*HW"):
                    key.replace("*HW", "")
                    header_dict["HW"][key] = str(value).strip()

                elif key.startswith("*MEAS"):
                    if "INTERNAL" in key:
                        continue
                    else:
                        key.replace("*MEAS", "")
                        header_dict["MEAS"][key] = str(value).strip()

        header_dict["IMAGE"], _ = self._read_image_from_file()

        return header_dict

    def _read_data_from_file(self):
        angle_list = []
        counts_list = []

        with open(self.ras_path, "r", encoding="iso-8859-1") as file:
            lines = file.readlines()

        for line in lines:
            if not line.startswith("*"):
                angle, counts, _ = line.split(" ")
                angle_list.append(float(angle))
                counts_list.append(float(counts))

        # Compute q_list from tth and energy
        q_list = xrd_tth_q(angle_list, energy=8.04) #Cu_ka radiation energy

        # Normalize counts to get intensity
        summed = np.sum(counts_list)
        intensity_list = [i / summed for i in counts_list]

        return {
            "q": q_list / mu.nm,
            "tth": angle_list * mu.deg,
            "intensity": intensity_list * mu.dimensionless_unscaled,
            "counts": counts_list * mu.dimensionless_unscaled,
        }

    def _read_image_from_file(self):
        """
        Read the image from the .img file saved in self.img_path

        Returns:
            img_header: Dict containing the image header
            img_data: np.ndarray of the image
        """
        with open(self.img_path, "rb") as f:
            img = fabio.open(f)
            img_header = img.header
            img_data = img.data

        return img_header, img_data


    def load(self):
        if self.source_mode == "hdf5":
            raise NotImplemented
        elif self.source_mode == "raw":
            self.instrument = self._read_header_from_file()
            self.measurement = self._read_data_from_file()
            _, self.image = self._read_image_from_file()
            self.loaded = True
            return self
        else:
            raise ValueError(f"Unknown source mode: {self.source_mode}")