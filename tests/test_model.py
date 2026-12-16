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


@pytest.mark.parametrize(
    "text",
    [
        "आगे कचरा है",
        "काम पूरा हुआ",
        "no danger",
        "No immediate danger.",
        "There is no gas leak",
        "कोई खतरा नहीं है",
        "आग नाही",
        "fireplace broken",
    ],
)
def test_routine_context(text):
    assert classify(text)["urgency"] == "Routine"


@pytest.mark.parametrize(
    "text",
    [
        "आग लगी है।",
        "नदीला पूर आला",
        "No danger here, but a child is drowning",
        "आग नहीं है, बच्चा बेहोश है",
        "गॅस गळती नाही पण व्यक्ती बेशुद्ध आहे",
        "No water at hospital",
        "रुग्णालयात पाणी नाही",
    ],
)
def test_separate_emergency(text):
    assert classify(text)["urgency"] == "High"


def test_semantic_classifier(monkeypatch):
    from unittest.mock import Mock
    import semantic

    text = "Person unconscious by the bus stop"
    provider = Mock(
        return_value={
            "Water": 0.28,
            "Roads": 0.83,
            "Power": 0.12,
            "Waste": 0.09,
            "Other": 0.21,
        }
    )
    monkeypatch.setattr(semantic, "scores", provider)
    prediction = semantic.classify(text)
    assert prediction["category"] == "Roads"
    assert prediction["urgency"] == "High"
    assert prediction["embedding"] == classify(text)["embedding"]
    provider.return_value = {"Roads": 0.51, "Waste": 0.50}
    assert semantic.classify(text)["confidence"] < 0.55
    provider.return_value = {"Roads": 0.12, "Water": 0.10}
    assert semantic.classify(text)["category"] == "Other"
