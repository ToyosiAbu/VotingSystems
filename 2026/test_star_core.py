import pytest

from star_core import ElectionError, Entry, load_roster


def write(path, text):
    """Write CSV text to path and return the path."""
    path.write_text(text, encoding="utf-8")
    return path


def test_load_roster_reads_slot_baker_and_bread_name(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "1,Olivia,Nutella Swirl\n"
        "3,Alex,Chocolate Chip\n",
    )

    assert load_roster(path) == [
        Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl"),
        Entry(slot=3, baker="Alex", bread_name="Chocolate Chip"),
    ]


def test_entry_label_reveals_bread_and_baker():
    entry = Entry(slot=1, baker="Olivia", bread_name="Nutella Swirl")

    assert entry.label == "Nutella Swirl (Olivia)"


def test_load_roster_rejects_duplicate_slots(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "2,Sai,Espresso Walnut\n"
        "2,Alex,Chocolate Chip\n",
    )

    with pytest.raises(ElectionError, match="duplicate slot 2"):
        load_roster(path)


def test_load_roster_rejects_non_numeric_slot(tmp_path):
    path = write(
        tmp_path / "roster.csv",
        "slot,baker,bread_name\n"
        "one,Sai,Espresso Walnut\n",
    )

    with pytest.raises(ElectionError, match="not a number"):
        load_roster(path)


def test_load_roster_rejects_missing_column(tmp_path):
    path = write(tmp_path / "roster.csv", "slot,baker\n1,Olivia\n")

    with pytest.raises(ElectionError, match="bread_name"):
        load_roster(path)
