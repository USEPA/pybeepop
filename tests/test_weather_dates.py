"""Tests for how simulation dates and loaded weather interact."""

from datetime import datetime, timedelta

import pytest

from pybeepop import PyBeePop
from pybeepop.beepop.beepop import BeePop
from pybeepop.exceptions import BeepopRuntimeError


def weather_rows(start, days, temp=20):
    first = datetime.strptime(start, "%m/%d/%Y")
    return [
        f"{first + timedelta(days=i):%m/%d/%Y},{temp + 5},{temp - 5},{temp},2,0,12"
        for i in range(days)
    ]


@pytest.fixture
def write_weather(tmp_path):
    def write(name, start, days, temp=20):
        path = tmp_path / name
        path.write_text("\n".join(weather_rows(start, days, temp)))
        return path

    return write


def simulated_dates(results):
    dates = results["Date"].tolist()
    assert dates[0] == "Initial"
    return dates[1], dates[-1], len(dates) - 1


@pytest.mark.parametrize(
    "start, end",
    [
        ("03/31/2023", "04/10/2023"),
        ("04/20/2023", "05/01/2023"),
        ("04/05/2022", "04/10/2022"),
        ("04/05/2024", "04/10/2024"),
    ],
    ids=["starts-early", "ends-late", "before-weather", "after-weather"],
)
def test_run_rejects_dates_not_covered_by_weather(write_weather, start, end):
    model = PyBeePop(weather_file=write_weather("w.csv", "04/01/2023", 30))
    model.set_simulation_dates(start, end)

    with pytest.raises(
        BeepopRuntimeError,
        match=f"{start} to {end} are not fully covered.*04/01/2023 to 04/30/2023",
    ):
        model.run_model()


def test_run_rejects_start_after_end(write_weather):
    model = PyBeePop(weather_file=write_weather("w.csv", "04/01/2023", 30))
    model.set_simulation_dates("04/20/2023", "04/10/2023")

    with pytest.raises(BeepopRuntimeError, match="is after SimEnd"):
        model.run_model()


def test_run_accepts_exact_weather_range_and_single_day(write_weather):
    model = PyBeePop(weather_file=write_weather("w.csv", "04/01/2023", 30))

    model.set_simulation_dates("04/01/2023", "04/30/2023")
    assert simulated_dates(model.run_model()) == ("04/01/2023", "04/30/2023", 30)

    model.set_simulation_dates("04/30/2023", "04/30/2023")
    assert simulated_dates(model.run_model()) == ("04/30/2023", "04/30/2023", 1)


def test_model_runs_after_date_error_is_corrected(write_weather):
    weather = write_weather("w.csv", "04/01/2023", 30)
    model = PyBeePop(weather_file=weather)
    model.set_simulation_dates("04/01/2024", "04/30/2024")
    with pytest.raises(BeepopRuntimeError):
        model.run_model()
    model.set_simulation_dates("04/05/2023", "04/20/2023")

    fresh = PyBeePop(weather_file=weather)
    fresh.set_simulation_dates("04/05/2023", "04/20/2023")

    assert model.run_model().equals(fresh.run_model())


def test_explicit_dates_survive_weather_reload(write_weather):
    replacement = write_weather("new.csv", "03/01/2023", 90, temp=25)
    model = PyBeePop(weather_file=write_weather("old.csv", "04/01/2023", 30))
    model.set_simulation_dates("04/05/2023", "04/20/2023")
    model.load_weather(replacement)

    fresh = PyBeePop(weather_file=replacement)
    fresh.set_simulation_dates("04/05/2023", "04/20/2023")

    results = model.run_model()
    assert simulated_dates(results) == ("04/05/2023", "04/20/2023", 16)
    assert results.equals(fresh.run_model())


def test_reload_outside_explicit_dates_raises(write_weather):
    model = PyBeePop(weather_file=write_weather("2021.csv", "01/01/2021", 365))
    model.set_simulation_dates("06/01/2021", "07/01/2021")
    model.load_weather(write_weather("2022.csv", "01/01/2022", 365))

    with pytest.raises(BeepopRuntimeError, match="not fully covered"):
        model.run_model()


@pytest.mark.parametrize("set_before_loading", [True, False])
@pytest.mark.parametrize(
    "parameters, expected",
    [
        ({"SimStart": "04/10/2023"}, ("04/10/2023", "05/30/2023", 51)),
        ({"SimEnd": "04/20/2023"}, ("04/01/2023", "04/20/2023", 20)),
    ],
    ids=["start-only", "end-only"],
)
def test_unset_date_follows_weather(
    write_weather, parameters, expected, set_before_loading
):
    model = PyBeePop()
    if set_before_loading:
        model.set_parameters(parameters)
    model.load_weather(write_weather("short.csv", "04/01/2023", 30))
    if not set_before_loading:
        model.set_parameters(parameters)
    model.load_weather(write_weather("long.csv", "04/01/2023", 60))

    assert simulated_dates(model.run_model()) == expected


def test_failed_date_update_does_not_pin_dates(write_weather):
    model = PyBeePop(weather_file=write_weather("old.csv", "04/01/2023", 30))
    with pytest.raises(BeepopRuntimeError):
        model.set_parameters({"SimStart": "04/05/2023", "SimEnd": "not-a-date"})
    model.load_weather(write_weather("new.csv", "05/01/2023", 10))

    assert simulated_dates(model.run_model()) == ("05/01/2023", "05/10/2023", 10)


@pytest.fixture
def engine():
    model = BeePop()
    model.initialize_model()
    return model


def loaded_dates(engine):
    return [f"{e.time:%m/%d/%Y}" for e in engine.session.get_weather().events]


def engine_results(engine):
    assert engine.run_simulation()
    success, results = engine.get_results_dataframe()
    assert success
    return results


def test_weather_strings_match_weather_file(engine, write_weather):
    rows = weather_rows("04/01/2023", 10)
    assert engine.set_weather_v(rows[:4])
    assert engine.set_weather_v(rows[4:])

    one_at_a_time = BeePop()
    one_at_a_time.initialize_model()
    for row in rows:
        assert one_at_a_time.set_weather_s(row)

    from_file = BeePop()
    from_file.initialize_model()
    assert from_file.set_weather_from_file(write_weather("w.csv", "04/01/2023", 10))

    expected = engine_results(from_file)
    assert simulated_dates(expected) == ("04/01/2023", "04/10/2023", 10)
    assert engine_results(engine).equals(expected)
    assert engine_results(one_at_a_time).equals(expected)


@pytest.mark.parametrize("start", ["04/03/2023", "04/05/2023", "03/31/2023"])
def test_weather_strings_must_continue_from_last_day(engine, start):
    assert engine.set_weather_v(weather_rows("04/01/2023", 3))
    before = loaded_dates(engine)
    rows = weather_rows(start, 2)

    assert not engine.set_weather_v(rows)
    assert not engine.set_weather_s(rows[0])

    assert loaded_dates(engine) == before
    assert engine.session.get_sim_end() == datetime(2023, 4, 3)
    assert "must be consecutive" in engine.get_error_list()[1][-1]


def test_weather_list_with_bad_row_loads_nothing(engine):
    rows = weather_rows("04/01/2023", 3)
    assert not engine.set_weather_v(rows + ["04/04/2023,not-a-number,10,15,2,0"])
    assert loaded_dates(engine) == []


def test_clear_weather_blocks_runs_until_new_weather_is_loaded(engine):
    assert engine.set_weather_v(weather_rows("04/01/2023", 5))
    assert engine.clear_weather()

    assert not engine.run_simulation()
    assert engine.get_error_list()[1][-1] == "No weather data is loaded."

    assert engine.set_weather_v(weather_rows("06/01/2022", 7))
    assert simulated_dates(engine_results(engine)) == ("06/01/2022", "06/07/2022", 7)
