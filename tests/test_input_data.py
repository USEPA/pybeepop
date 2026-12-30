"""Tests for rejecting malformed input and reporting the settings in use."""

import pytest

from pybeepop import PyBeePop
from pybeepop.beepop.beepop import BeePop
from pybeepop.exceptions import BeepopParameterError, BeepopRuntimeError

GOOD_ROW = "04/01/2023,20,10,15,2,0,12"


def with_field(index, value):
    fields = GOOD_ROW.split(",")
    fields[index] = value
    return ",".join(fields)


# Weather values


@pytest.mark.parametrize("value", ["", " ", "nan", "inf", "-inf", "missing"])
@pytest.mark.parametrize("field", range(1, 6))
def test_weather_file_rejects_missing_values(tmp_path, field, value):
    weather = tmp_path / "weather.csv"
    weather.write_text(with_field(field, value))
    model = PyBeePop()

    with pytest.raises(BeepopRuntimeError, match="Bad Weather String Format: 04/01/2023"):
        model.load_weather(weather)

    assert model.engine.model.session.get_weather().get_total_events() == 0


@pytest.mark.parametrize("delimiter", [",", "\t"])
def test_weather_strings_reject_blank_field(delimiter):
    engine = BeePop()
    row = with_field(2, "").replace(",", delimiter)
    assert not engine.set_weather_s(row)
    assert not engine.set_weather_v([row])


@pytest.mark.parametrize(
    "row",
    [
        "04/01/2023,20,10,15,2,0,12",
        "04/01/2023,20,10,15,2,0",
        "04/01/2023,20,10,15,2,0,",
        "04/01/2023,  20.0,  10.0 , 15.0,   2, 0,  12",
        "04/01/2023\t20\t10\t15\t2\t0\t12",
        "04/01/2023  20 10   15 2 0 12",
        " 04/01/2023 20,10,15,2,0,12 \n",
    ],
    ids=["comma", "no-daylight", "blank-daylight", "padded", "tab", "space", "mixed"],
)
def test_weather_strings_accept_supported_layouts(row):
    engine = BeePop()
    assert engine.set_weather_s(row)
    event = engine.session.get_weather().events[0]
    values = (event.max_temp, event.min_temp, event.temp, event.windspeed, event.rainfall)
    assert values == (20, 10, 15, 2, 0)


# Parameter files


@pytest.mark.parametrize("line", ["SimStart 04/01/2023", "SimEnd: 04/30/2023", "[Colony]"])
def test_parameter_file_rejects_line_without_equals(tmp_path, line):
    path = tmp_path / "parameters.txt"
    path.write_text(f"# Colony\n\nICWorkerAdults=77\n{line}\n")
    model = PyBeePop()
    previous = model.get_parameters()

    with pytest.raises(BeepopParameterError) as error:
        model.load_parameter_file(path)

    assert "Line 4" in str(error.value)
    assert line in str(error.value)
    assert model.get_parameters() == previous
    assert model.parameter_file is None

    engine = BeePop()
    assert not engine.load_parameter_file(path)
    assert "Line 4" in engine.get_error_list()[1][-1]


def test_parameter_file_ignores_blank_and_comment_lines(tmp_path):
    path = tmp_path / "parameters.txt"
    path.write_text("# A comment\n\n   \n  # Indented comment\nICWorkerAdults = 77\n")
    model = PyBeePop(parameter_file=path)
    assert model.get_parameters()["icworkeradults"] == "77"


# Reported settings


def test_get_parameters_reports_latest_value_for_any_capitalization(tmp_path):
    model = PyBeePop()

    model.set_parameters({"ICWorkerAdults": 20000})
    model.set_parameters({"icworkeradults": 9000})
    assert model.get_parameters()["icworkeradults"] == 9000
    colony = model.engine.model.session.get_colony()
    assert colony.m_init_cond.m_workerAdultsField == 9000

    path = tmp_path / "parameters.txt"
    path.write_text("ICWORKERADULTS=8000\n")
    model.load_parameter_file(path)
    assert model.get_parameters()["icworkeradults"] == "8000"

    model.set_parameters({"ICWorkerAdults": 7000})
    assert model.get_parameters()["icworkeradults"] == 7000


def test_get_parameters_returns_a_copy():
    model = PyBeePop()
    model.get_parameters()["icworkeradults"] = "changed"
    assert model.get_parameters()["icworkeradults"] != "changed"


def test_latitude_is_consistent_however_it_is_set(tmp_path):
    model = PyBeePop(latitude=35)
    assert model.get_latitude() == model.current_latitude == 35

    model.set_parameters({"Latitude": 60})
    assert model.get_latitude() == model.current_latitude == 60

    path = tmp_path / "parameters.txt"
    path.write_text("Latitude=-20.5\n")
    model.load_parameter_file(path)
    assert model.get_latitude() == model.current_latitude == -20.5

    with pytest.raises(BeepopParameterError):
        model.set_parameters({"Latitude": 95})
    assert model.get_latitude() == -20.5

    model.set_latitude(10)
    assert model.get_latitude() == model.current_latitude == 10
    assert model.get_parameters()["latitude"] == 10


# Residue files


@pytest.mark.parametrize(
    "content, message",
    [
        ("", "No valid residue records found"),
        ("# comment\n", "No valid residue records found"),
        ("Date,Nectar,Pollen\n", "No valid residue records found"),
        ("04/01/2023,1e-6\n", "Bad Residue Record: 04/01/2023,1e-6"),
        ("04/01/20x3,1e-6,2e-6\n", "Bad Residue Record: 04/01/20x3"),
        (",1e-6,2e-6\n", "Bad Residue Record: ,1e-6"),
        ("04/01/2023,1e-6,2e-6\n04/32/2023,1e-6,2e-6\n", "Bad Residue Record: 04/32"),
        ("04/01/2023,1e-6,2e-6\n04/02/2023,,2e-6,9\n", "Bad Residue Record: 04/02"),
        ("04/01/2023,1e-6,2e-6\n04/02/2023,nan,2e-6\n", "Bad Residue Record: 04/02"),
        ("04/01/2023,1e-6,2e-6\nDate,Nectar,Pollen\n", "Bad Residue Record: Date"),
    ],
    ids=[
        "empty",
        "comment-only",
        "header-only",
        "missing-column",
        "bad-first-date",
        "blank-first-date",
        "bad-later-date",
        "blank-value",
        "nan",
        "second-header",
    ],
)
def test_failed_residue_load_keeps_previous_data(tmp_path, content, message):
    good = tmp_path / "good.csv"
    good.write_text("Date,Nectar,Pollen\n04/01/2023,1e-6,2e-6\n04/02/2023,3e-6,4e-6\n")
    bad = tmp_path / "bad.csv"
    bad.write_text(content)
    model = PyBeePop(residue_file=good)
    table = model.engine.model.session.get_colony().m_nutrient_ct
    previous = list(table.cont_date_array)
    assert len(previous) == 2

    with pytest.raises(BeepopRuntimeError, match=message):
        model.load_residue_file(bad)

    table = model.engine.model.session.get_colony().m_nutrient_ct
    assert table.cont_date_array == previous
    assert table.is_enabled()
    assert model.residue_file == good


def test_failed_first_residue_load_leaves_residues_disabled(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("not,a,residue\n")
    model = PyBeePop()

    with pytest.raises(BeepopRuntimeError):
        model.load_residue_file(bad)

    assert not model.engine.model.session.get_colony().m_nutrient_ct.is_enabled()
    assert model.residue_file is None


@pytest.mark.parametrize(
    "header",
    ["", "Date,Nectar,Pollen\n", "Date, Conc 1, Conc 2\n", "  # Note\n\nDate Nectar Pollen\n"],
    ids=["none", "names", "names-with-digits", "after-comment"],
)
@pytest.mark.parametrize("row", ["4/1/2023,1e-6,2e-6", "04/01/2023 , 1E-06\t2E-06", "04/01/23 1e-6 2e-6"])
def test_residue_file_accepts_supported_layouts(tmp_path, header, row):
    path = tmp_path / "residues.csv"
    path.write_text(header + row + "\n")
    model = PyBeePop(residue_file=path)
    (record,) = model.engine.model.session.get_colony().m_nutrient_ct.cont_date_array
    assert f"{record.nc_date:%m/%d/%Y}" == "04/01/2023"
    assert (record.nc_nectar_cont, record.nc_pollen_cont) == (1e-6, 2e-6)


def test_residue_load_replaces_previous_data(tmp_path):
    first = tmp_path / "first.csv"
    first.write_text("04/01/2023,1e-6,2e-6\n04/02/2023,1e-6,2e-6\n")
    second = tmp_path / "second.csv"
    second.write_text("05/01/2023,5e-6,6e-6\n")
    model = PyBeePop(residue_file=first)
    model.load_residue_file(second)

    table = model.engine.model.session.get_colony().m_nutrient_ct
    values = [(r.nc_nectar_cont, r.nc_pollen_cont) for r in table.cont_date_array]
    assert values == [(5e-6, 6e-6)]
    assert model.residue_file == second


# File encodings


ENCODINGS = ["utf-8", "utf-8-sig", "cp1252"]


@pytest.mark.parametrize("encoding", ENCODINGS)
@pytest.mark.parametrize(
    "first_line",
    ["# Hive kept at 35°C\n", "\n", "ICQueenStrength=3\n"],
    ids=["comment", "blank", "parameter"],
)
def test_parameter_file_accepts_common_encodings(tmp_path, first_line, encoding):
    path = tmp_path / "parameters.txt"
    path.write_text(first_line + "ICWorkerAdults=77\n", encoding=encoding)
    model = PyBeePop(parameter_file=path)
    assert model.get_parameters()["icworkeradults"] == "77"


@pytest.mark.parametrize("encoding", ENCODINGS)
@pytest.mark.parametrize(
    "first_line",
    ["# Measured in µg/g\n", "\n", "Date,Nectar (µg/g),Pollen (µg/g)\n", ""],
    ids=["comment", "blank", "header", "data"],
)
def test_residue_file_accepts_common_encodings(tmp_path, first_line, encoding):
    path = tmp_path / "residues.csv"
    rows = "04/01/2023,1e-6,2e-6\n04/02/2023,3e-6,4e-6\n"
    path.write_text(first_line + rows, encoding=encoding)
    model = PyBeePop(residue_file=path)
    table = model.engine.model.session.get_colony().m_nutrient_ct
    assert [f"{r.nc_date:%m/%d/%Y}" for r in table.cont_date_array] == [
        "04/01/2023",
        "04/02/2023",
    ]


@pytest.mark.parametrize("encoding", ENCODINGS)
def test_weather_file_accepts_common_encodings(tmp_path, encoding):
    path = tmp_path / "weather.csv"
    rows = [GOOD_ROW, with_field(0, "04/02/2023")]
    path.write_text("\n".join(rows), encoding=encoding)
    model = PyBeePop(weather_file=path)
    events = model.engine.model.session.get_weather().events
    assert [f"{e.time:%m/%d/%Y}" for e in events] == ["04/01/2023", "04/02/2023"]


# Engine parameter updates


def test_engine_applies_parameters_from_a_generator():
    engine = BeePop()
    pairs = ["ICWorkerAdults=777", "Latitude=44"]
    assert engine.set_ic_variables_v((pair for pair in pairs), reset_ics=False)
    assert engine.session.get_colony().m_init_cond.m_workerAdultsField == 777
    assert engine.get_latitude() == (True, 44)


# Soil exposure parameters


def soil_engine(**overrides):
    """An engine with weather loaded and the soil pathway enabled."""
    import datetime as dt

    engine = BeePop()
    engine.initialize_model()
    rows = [
        f"{dt.date(2023, 4, 1) + dt.timedelta(i):%m/%d/%Y},20,10,15,2,0,12"
        for i in range(40)
    ]
    assert engine.set_weather_v(rows)
    settings = {
        "SoilEnabled": "true",
        "ESoilConcentration": "10",
        "SoilForageBegin": "04/05/2023",
        "SoilForageEnd": "04/20/2023",
        "ESoilTheta": "0.25",
        "ESoilP": "1.4",
        "ESoilFoc": "0.02",
        "AIKOC": "100",
        "AIKOW": "5011.87",
    }
    settings.update(overrides)
    pairs = [f"{name}={value}" for name, value in settings.items() if value is not None]
    assert engine.set_ic_variables_v(pairs, reset_ics=False)
    return engine


def incoming_pollen_residue(engine, day=8):
    """Grams AI per gram of incoming pollen, on a day inside the forage window."""
    return engine.session.get_colony().get_incoming_pollen_pesticide_concentration(day)


def test_soil_exposure_requires_a_positive_kow():
    engine = soil_engine(AIKOW=None)

    assert not engine.run_simulation()
    assert "AIKOW is not set" in engine.get_error_list()[1][-1]


@pytest.mark.parametrize("theta", ["0", "0.25", "1"])
def test_soil_exposure_is_computed_across_the_soil_water_range(theta):
    """A zero soil water content is valid and must not skip the soil pathway."""
    engine = soil_engine(ESoilTheta=theta)

    assert incoming_pollen_residue(engine) > 0
    assert engine.run_simulation()


def test_kow_is_used_as_a_linear_value():
    """AIKOW is the linear Kow, so BeePop+ takes log10 of it internally."""
    as_linear = incoming_pollen_residue(soil_engine(AIKOW="5011.87"))
    as_log = incoming_pollen_residue(soil_engine(AIKOW="3.7"))

    assert as_linear == pytest.approx(8.0788e-05, rel=1e-4)
    assert as_log < as_linear / 20


def test_nectar_and_pollen_share_the_soil_uptake_factors():
    engine = soil_engine()
    colony = engine.session.get_colony()

    assert colony.get_incoming_nectar_pesticide_concentration(
        8
    ) == pytest.approx(incoming_pollen_residue(engine))
