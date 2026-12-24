import pytest

from slsaw.ml.geotagger import districts_in
from slsaw.ml.language import detect


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("Heavy rain warning issued for 14 districts", "en"),
        ("නොවැම්බරේ උද්ධමනය 9.8%ට නගී", "si"),
        ("நாட்டில் முட்டை விலை சடுதியாக அதிகரிப்பு", "ta"),
        ("2026 වසරේ ඩෙංගු රෝගීන් 121,218යි - WHO", "si"),
        ("12345 !!", "en"),
    ],
)
def test_language(text, language):
    assert detect(text) == language


@pytest.mark.parametrize(
    ("text", "codes"),
    [
        ("Nine injured as private bus overturns in Maskeliya", ["LK23"]),
        ("Kandy-Mahiyanganaya main road blocked by falling rocks", ["LK21", "LK81"]),
        ("මස්කෙළියේ බස් අනතුරෙන් 9ක් රෝහලේ", ["LK23"]),  # locative ending on the name
        ("அம்பாறையில் போதைப்பொருளுடன் அதிகாரி கைது", ["LK52"]),
        ("Sri Lanka rupee at 332 to US dollar", []),
        ("Festive spirit overshadows activity at Colombo Stock Exchange", []),
        ("Accident on Galle Road causes delays", []),
    ],
)
def test_districts(text, codes):
    assert districts_in(text) == codes


def test_place_name_must_be_a_whole_word():
    assert districts_in("Gallery opens its doors") == []
