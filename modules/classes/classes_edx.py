from .classes_base import *
from .functions_edx import *
import xmltodict as xml

EDX_WRITER_VERSION = 0.99

#----------------------------------------------------------------------------------------------------------------------
class EdxExperiment(HTExperiment):
    def __init__(self, data_path: str | Path, positions_dict=None, additional_dict=None):
        super().__init__(data_path, positions_dict, additional_dict)

        self.attributes = {
            "HT_type": "edx",
            "edx_writer": EDX_WRITER_VERSION,
            "instrument": "Bruker Quantax Xflash-7"
        }

    @classmethod
    def from_raw(cls, raw_path: str | Path):
        additional_dict = {}
        positions_dict = {}

        valid_files = edx_validate_measurement(raw_path)
        for file in valid_files:
            if file.is_additional:
                additional_dict[f"{file.index}"] = EdxPosition(raw_path,
                                                               is_additional=file.is_additional,
                                                               position_path=file.file_path,
                                                               position=(file.x_pos, file.y_pos),
                                                               index=file.index
                                                               )
            else:
                positions_dict[f"({file.x_pos}, {file.y_pos})"] = EdxPosition(raw_path,
                                                                              is_additional=file.is_additional,
                                                                              position_path=file.file_path,
                                                                              position=(file.x_pos, file.y_pos),
                                                                              index=file.index
                                                                              )

        return cls(raw_path, positions_dict, additional_dict)

    @classmethod
    def from_hdf5(cls, hdf5_path: str | Path, dataset_name = None):
        additional_dict = {}
        positions_dict = {}

        with h5py.File(hdf5_path, "r") as hdf5_file:
            if dataset_name is None:
                dataset_name = get_hdf5_datasets(hdf5_file, dataset_type="edx")[0]

            edx_group = hdf5_file[dataset_name]
            for name, group in edx_group["additional_scans"].items():
                additional_dict[name] = EdxPosition(hdf5_path,
                                                   is_additional=False,
                                                   position_path=group,
                                                   position=(group["instrument/x_pos"][()], group["instrument/y_pos"][()]),
                                                   index=group["instrument/index"][()]
                                                   )

            for name, group in edx_group["positions"].items():
                positions_dict[name] = EdxPosition(hdf5_path,
                                                   is_additional=False,
                                                   position_path=group,
                                                   position=(group["instrument/x_pos"][()], group["instrument/y_pos"][()]),
                                                   index=group["instrument/index"][()]
                                                   )

        return cls(hdf5_path, positions_dict, additional_dict)


    def read_results_dataframe(self):
        raise NotImplemented




#----------------------------------------------------------------------------------------------------------------------
class EdxPosition(HTPosition):
    UNIT_MAP = {
        "RealTime": mu.microsecond,
        "LifeTime": mu.microsecond,
        "PrimaryEnergy": mu.keV,
        "AccelerationVoltage": mu.kV,
        "BeamCurrent": mu.nA,
        "WorkingDistance": mu.mm,
        "ElevationAngle": mu.degree,
        "DetectorTemperature": mu.deg_C,
        "CalibAbs": mu.keV,
        "CalibLin": mu.keV,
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

    # ------------------------------------------------------------------
    def _read_header_from_file(self):
        header_dict = {"x_pos": self.x_pos, "y_pos": self.y_pos, "index": self.index}

        xml_dict = xml.parse(open(self.position_path).read())
        header = xml_dict["TRTSpectrum"]["ClassInstance"]["TRTHeaderedClass"]["ClassInstance"] # General header
        header.append(xml_dict["TRTSpectrum"]["ClassInstance"]["ClassInstance"][0]) # Spectrum header

        for entry in header:
            name = entry.pop("@Type").replace("TRT", "")
            header_dict[name] = entry

        return header_dict


    def _read_measurement_from_file(self):
        xml_dict = xml.parse(open(self.position_path).read())

        header = xml_dict["TRTSpectrum"]["ClassInstance"]["ClassInstance"][0]
        calib_abs = float(header["CalibAbs"])
        calib_lin = float(header["CalibLin"])

        counts = np.array([int(x) for x in xml_dict["TRTSpectrum"]["ClassInstance"]["Channels"].split(",")])
        channels = np.arange(len(counts))
        energy = (channels * calib_lin) +  calib_abs

        return {
            "Energy": me.Entity("EdxEnergy", energy * mu.keV),
            "Counts": me.Entity("EdxCounts", counts * mu.dimensionless_unscaled),
        }


    def _read_results_from_file(self):
        results_dict = {}

        xml_dict = xml.parse(open(self.position_path).read())
        results = xml_dict["TRTSpectrum"]["ClassInstance"]["ClassInstance"][1]["Result"]

        for entry in results:
            if "AtomPercent" in entry.keys():
                entry["AtomPercent"] = me.Entity(
                        "LocalAtomPercent", float(entry["AtomPercent"]) * 100 * mu.percent
                    )
            if "MassPercent" in entry.keys():
                entry["MassPercent"] = me.Entity(
                    "LocalMassPercent", float(entry["MassPercent"]) * 100 * mu.percent
                )

            number = int(entry["Atom"])
            element = get_element_info(number)
            results_dict[f"Element {element["symbol"]}"] = entry


        return results_dict


    def load(self):
        if self.source_mode == "hdf5":
            self._read_from_hdf5()
            return self
        elif self.source_mode == "raw":
            self.instrument = self._read_header_from_file()
            self.measurement = self._read_measurement_from_file()
            self.results = self._read_results_from_file()
            self.loaded = True
            return self
        else:
            raise ValueError(f"Unknown source mode: {self.source_mode}")
