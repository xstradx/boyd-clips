"""records.confirm_defendant picks between two people with the same name by a recent booking for the hearing's
charge (XiWwYFPhPn0:10206, 2026-10-04: two HARRIS, JACOB M). No network: jail_search is stubbed."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from boydclips import records  # noqa: E402


def _hit(so, dob, booked, charge):
    return {"defendantName": "HARRIS, JACOB M", "defendantSONum": so, "defendantDOB": dob, "bookingDate": booked,
            "charges": [{"chargeDescription": charge}]}


def test_the_person_booked_on_this_charge_is_the_defendant(monkeypatch):
    hits = [_hit("1", "2002-05-01T00:00:00", "2020-08-29T00:00:00", "THEFT $100 TO < $750"),
            _hit("2", "1999-12-01T00:00:00", "2026-07-04T00:00:00", "EVADING ARREST DET W/VEH")]
    monkeypatch.setattr(records, "jail_search", lambda q, size=200: {"hits": hits})
    day = date(2026, 7, 21)
    assert records.confirm_defendant("Jacob Harris", day) is None            # ambiguous without the hearing
    rec = records.confirm_defendant("Jacob Harris", day,
                                    hearing_text="placed on deferred adjudication for evading arrest with a vehicle")
    assert rec and rec["age"] == 26 and "SO 2" in rec["source"]
    # a hearing about something else does not pick anyone
    assert records.confirm_defendant("Jacob Harris", day, hearing_text="driving while intoxicated") is None
