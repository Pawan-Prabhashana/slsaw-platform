from datetime import timedelta

import numpy as np

from slsaw.ml.encoder import DIMENSIONS
from slsaw.ml.stories import CROSS_LANGUAGE, SAME_LANGUAGE, StoryBook, score_story
from slsaw.schema import utcnow


def unit(seed: int) -> np.ndarray:
    v = np.random.default_rng(seed).standard_normal(DIMENSIONS)
    return (v / np.linalg.norm(v)).astype("float32")


def at_similarity(base: np.ndarray, cosine: float, seed: int = 99) -> np.ndarray:
    other = unit(seed)
    other -= (other @ base) * base
    other /= np.linalg.norm(other)
    return (cosine * base + np.sqrt(1 - cosine**2) * other).astype("float32")


def test_similar_reports_join_one_story(article):
    book, base = StoryBook(), unit(1)
    first = book.assign(article("Bus overturns in Maskeliya", base), base)
    close = at_similarity(base, 0.8)
    second = book.assign(article("Nine hurt as bus overturns", close, outlet="onlanka"), close)
    assert first.id == second.id
    assert second.article_count == 2
    assert second.outlets == ["newswire", "onlanka"]


def test_unrelated_reports_stay_apart(article):
    book = StoryBook()
    a = book.assign(article("Bus overturns", unit(1)), unit(1))
    b = book.assign(article("Rupee steady", unit(2)), unit(2))
    assert a.id != b.id


def test_other_languages_need_less_similarity(article):
    middle = (SAME_LANGUAGE + CROSS_LANGUAGE) / 2
    base = unit(3)
    vector = at_similarity(base, middle)
    english = StoryBook()
    first = english.assign(article("Dengue cases pass 121,000", base), base)
    assert english.assign(article("Another English report", vector), vector).id != first.id
    mixed = StoryBook()
    first = mixed.assign(article("Dengue cases pass 121,000", base), base)
    joined = mixed.assign(article("ඩෙංගු රෝගීන් 121,218යි", vector, language="si"), vector)
    assert joined.id == first.id
    assert joined.languages == ["en", "si"]
    assert joined.title == "Dengue cases pass 121,000"


def test_same_event_type_in_two_districts_is_two_stories(article):
    book, base = StoryBook(), unit(4)
    first = book.assign(article("Man shot in Galle", base, districts=["LK31"]), base)
    near = at_similarity(base, SAME_LANGUAGE + 0.05)
    second = book.assign(article("Man shot in Jaffna", near, districts=["LK41"]), near)
    assert first.id != second.id


def test_seeing_an_article_twice_changes_nothing(article):
    book, base = StoryBook(), unit(5)
    item = article("One report", base)
    book.assign(item, base)
    assert book.assign(item, base).article_count == 1


def test_old_stories_do_not_absorb_new_reports(article):
    book, base = StoryBook(), unit(6)
    old = book.assign(article("Annual budget passed", base, hours_ago=24 * 10), base)
    new = book.assign(article("Annual budget passed", base, outlet="island"), base)
    assert old.id != new.id


def test_score_rises_with_reach_and_fades_with_time(article):
    book, base, now = StoryBook(), unit(7), utcnow()
    story = book.assign(article("Fuel shortage", base, topic="energy"), base)
    alone = score_story(story, now)
    story.outlets = ["a", "b", "c", "d"]
    assert score_story(story, now) > alone
    assert score_story(story, now + timedelta(days=2)) < alone
