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
