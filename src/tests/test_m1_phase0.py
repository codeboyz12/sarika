import pytest

from src.m1_ingestion.phase0 import compute_overlap


def test_no_shared_users():
    result = compute_overlap({"A": {1, 2}, "B": {3, 4}, "C": {5}}, threshold=0.05)

    assert result["overlap_rate"] == 0.0
    assert result["multi_category_users"] == 0
    assert result["cross_category_linked"] is False


def test_hand_computed_three_categories():
    # Electronics: 1 2 3 4 5 6
    # Clothing:          5 6 7 8
    # Home:        1         7   9 10
    # Union = {1..10} = 10 users. In >= 2 categories: 1 (E,H), 5 (E,C), 6 (E,C), 7 (C,H) -> 4
    data = {
        "Electronics": {1, 2, 3, 4, 5, 6},
        "Clothing": {5, 6, 7, 8},
        "Home_and_Kitchen": {1, 7, 9, 10},
    }
    result = compute_overlap(data, threshold=0.05)

    assert result["total_users"] == 10
    assert result["multi_category_users"] == 4
    assert result["overlap_rate"] == pytest.approx(0.4)
    assert result["cross_category_linked"] is True
    assert result["users_per_category"] == {"Clothing": 4, "Electronics": 6, "Home_and_Kitchen": 4}
    # Pair keys are sorted alphabetically: "A|B" with A < B
    assert result["pairwise"] == {
        "Clothing|Electronics": {"intersection": 2, "jaccard": pytest.approx(2 / 8)},
        "Clothing|Home_and_Kitchen": {"intersection": 1, "jaccard": pytest.approx(1 / 7)},
        "Electronics|Home_and_Kitchen": {"intersection": 1, "jaccard": pytest.approx(1 / 9)},
    }


def test_user_in_all_three_counts_once():
    result = compute_overlap({"A": {1, 2}, "B": {1}, "C": {1}}, threshold=0.05)

    assert result["total_users"] == 2
    assert result["multi_category_users"] == 1
    assert result["overlap_rate"] == pytest.approx(0.5)


@pytest.mark.parametrize("threshold, linked", [(0.06, False), (0.05, True), (0.04, True)])
def test_threshold_boundary(threshold, linked):
    # 1 shared user out of 20 -> overlap_rate = 0.05 exactly
    data = {"A": set(range(0, 11)), "B": {10} | set(range(11, 20))}
    result = compute_overlap(data, threshold=threshold)

    assert result["overlap_rate"] == pytest.approx(0.05)
    assert result["cross_category_linked"] is linked


def test_empty_categories_do_not_divide_by_zero():
    result = compute_overlap({"A": set(), "B": set()}, threshold=0.0)

    assert result["overlap_rate"] == 0.0
    assert result["pairwise"]["A|B"] == {"intersection": 0, "jaccard": 0.0}
    assert result["cross_category_linked"] is False  # no users at all -> nothing to link


def test_accepts_any_iterable_and_ignores_duplicates():
    result = compute_overlap({"A": [1, 1, 2], "B": (2, 2, 3)}, threshold=0.05)

    assert result["users_per_category"] == {"A": 2, "B": 2}
    assert result["overlap_rate"] == pytest.approx(1 / 3)


@pytest.mark.parametrize("threshold", [-0.1, 1.5])
def test_invalid_threshold(threshold):
    with pytest.raises(ValueError, match="threshold"):
        compute_overlap({"A": {1}}, threshold=threshold)
