import pytest

from model import classify, match


@pytest.mark.parametrize(
    "text,category,priority",
    [
        ("Streetlight broken", "Power", "Routine"),
        ("पानी नहीं आ रहा", "Water", "Routine"),
        ("रस्त्यावर खड्डा अपघात", "Roads", "High"),
        ("??? unknown", "Other", "Routine"),
    ],
)
def test_local(text, category, priority):
    p = classify(text)
    assert (p["category"], p["urgency"]) == (category, priority)
    if category == "Other":
        assert p["confidence"] < 0.55


def test_boundary():
    a = dict(lat=0, lon=0, embedding=[1, 0])
    assert match(a, a | dict(lat=0.001)) == 1
    assert match(a, a | dict(lat=0.002)) == 0
    assert match(a, a | dict(embedding=[0, 1])) == 0
