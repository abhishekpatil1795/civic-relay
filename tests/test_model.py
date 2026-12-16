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


@pytest.mark.parametrize(
    "text",
    [
        "Person unconscious at the bus stop",
        "A child drowned in the pond",
        "Gas leak in the kitchen",
        "A child is drowning",
        "बस स्टॉप पर एक व्यक्ति बेहोश है।",
        "तालाब में बच्चा डूब गया।",
        "बच्ची डूब रही है।",
        "रसोई में गैस का रिसाव हो रहा है।",
        "गैस लीक हो रही है।",
        "बस थांब्यावर एक व्यक्ती बेशुद्ध आहे.",
        "तलावात मूल बुडाले.",
        "मुलगी पाण्यात बुडत आहे.",
        "स्वयंपाकघरात गॅस गळती होत आहे.",
        "गॅसची गळती होत आहे.",
    ],
)
def test_emergency_urgency(text):
    assert classify(text)["urgency"] == "High"
