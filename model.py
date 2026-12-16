"""Local multilingual prototype classifier and incident embedding."""

import re
import unicodedata
from collections import Counter
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt

# Each row is one shared semantic dimension across the three languages.
SEEDS = [
    (
        "Water",
        "pipe leaking burst water leak tap leakage|पाइप फटा पानी रिस रहा नल लीक|पाईप फुटला पाणी गळती नळ गळतो",
    ),
    (
        "Water",
        "no water dry taps supply stopped|पानी नहीं आ रहा आपूर्ति बंद|पाणी नाही पुरवठा बंद",
    ),
    (
        "Waste",
        "garbage trash rubbish waste bin overflowing litter|कचरा कूड़ा ढेर सफाई डिब्बा|कचरा ढीग कचरापेटी भरली घाण",
    ),
    (
        "Waste",
        "drain blocked sewer sewage overflowing|नाली जाम सीवर गंदा नाला|गटार तुंबले सांडपाणी नाला",
    ),
    (
        "Roads",
        "pothole road hole broken pavement crater|सड़क गड्ढा रास्ता टूटा|रस्ता खड्डा रस्त्यावर खड्डे",
    ),
    (
        "Roads",
        "fallen tree blocking street road debris|पेड़ गिरा रास्ता बंद|झाड पडले रस्ता अडला",
    ),
    (
        "Power",
        "streetlight lamp dark lights broken|स्ट्रीट लाइट अंधेरा बत्ती|पथदिवा दिवे अंधार दिवा",
    ),
    ("Power", "electricity outage power cut blackout|बिजली कटौती गुल|वीज गेली वीजपुरवठा"),
    (
        "Power",
        "live wire cable sparks electric shock|तार करंट चिंगारी|तार ठिणग्या विजेचा धक्का",
    ),
]
KEYS = {
    "Water": "water पानी पाणी",
    "Waste": "garbage कचरा",
    "Power": "electricity बिजली वीज",
    "Roads": "road सड़क रस्ता",
}
DANGER = "injured|danger|sparks|live wire|flooding|accident|hospital|shock|fire|bleeding|घायल|खतरा|करंट|चिंगारी|अस्पताल|हादसा|आग|बाढ़|जखमी|धोका|ठिणग्या|अपघात|रुग्णालय|पूर|धक्का"
DANGER += (
    "|unconscious|drowned|drowning|gas leak|gas is leaking"
    "|बेहोश|डूब गया|डूब गई|डूब गए|डूब रहा|डूब रही|डूब रहे"
    "|गैस रिसाव|गैस का रिसाव|गैस लीक|गैस रिस रही"
    "|बेशुद्ध|बुडाला|बुडाली|बुडाले|बुडालं|बुडत आहे"
    "|गॅस गळती|गॅसगळती|गॅसची गळती|गॅस लीक|गॅस गळत"
)
URGENT = "urgent|emergency|तुरंत|तातडी"


def clean(s):
    return " ".join(unicodedata.normalize("NFC", s).lower().split())


@lru_cache(maxsize=128)
def features(s):
    f = Counter()
    for w in clean(s).split():
        w = "^" + w.strip(".,!?।") + "$"
        for n in (3, 4, 5):
            f.update(w[i : i + n] for i in range(len(w) - n + 1))
    size = sqrt(sum(v * v for v in f.values())) or 1
    return {k: v / size for k, v in f.items()}


def encode(text):
    f = features(text)

    def score(phrase):
        return sum(v * f.get(k, 0) for k, v in features(phrase).items())

    raw = [max(map(score, row.split("|"))) ** 2 for _, row in SEEDS]
    norm = sqrt(sum(x * x for x in raw)) or 1
    return [x / norm for x in raw], sqrt(max(raw))


# Python word boundaries split Devanagari combining marks. Keep them in tokens.
CUES = {
    tuple(term.split())
    for term in (URGENT + "|" + DANGER + "|रुग्णालयात|तातडीने").split("|")
}


def emergency(text):
    for clause in re.split(r"[.,;!?।\n]", text):
        words = "".join(
            ch if ch.isalnum() or unicodedata.category(ch).startswith("M") else " "
            for ch in clause
        ).split()
        for i in range(len(words)):
            for size in (1, 2, 3):
                end = i + size
                if end > len(words) or tuple(words[i:end]) not in CUES:
                    continue
                before = words[max(0, i - 2) : i]
                if before and before[-1] in {"no", "not", "without", "नहीं", "नाही"}:
                    continue
                if before in (["no", "immediate"], ["no", "signs"]):
                    continue
                if words[end : end + 1] in (["नहीं"], ["नाही"], ["नसून"]):
                    continue
                return True
    return False


def classify(text, baseline=False):
    s = clean(text)
    high = any(t in s for t in URGENT.split("|")) if baseline else emergency(s)
    if baseline:
        vec = [int(any(w in s for w in keys.split())) for keys in KEYS.values()]
        category = list(KEYS)[vec.index(1)] if any(vec) else "Other"
        confidence = float(any(vec))
    else:
        vec, strength = encode(s)
        first, second = sorted(vec, reverse=True)[:2]
        category = SEEDS[vec.index(first)][0] if strength >= 0.12 else "Other"
        confidence = min(1, strength * 2, first - second)
    return dict(
        category=category,
        urgency="High" if high else "Routine",
        confidence=round(confidence, 3),
        embedding=vec,
    )


def distance(a, b):
    x, y = map(radians, (a["lat"], b["lat"]))
    return 12742000 * asin(
        sqrt(
            min(
                1,
                sin((x - y) / 2) ** 2
                + cos(x) * cos(y) * sin(radians(a["lon"] - b["lon"]) / 2) ** 2,
            )
        )
    )


def match(a, b):
    if distance(a, b) > 150:
        return 0
    return sum(x * y for x, y in zip(a["embedding"], b["embedding"]))
