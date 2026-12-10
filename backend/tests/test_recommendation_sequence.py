from itertools import groupby

import pytest

from app.recommendations.config import RankingConfig
from app.recommendations.sequence import select_sequence, valid_prefix


def articles(groups):
    result = []
    for category, count, score in groups:
        result.extend(
            {
                "id": f"{category}-{n}",
                "category_id": category,
                "ranking": {"score": score - n / 100, "explanations": []},
            }
            for n in range(count)
        )
    return sorted(result, key=lambda item: -item["ranking"]["score"])


def test_exploration_survives_large_score_gap_and_does_not_change_scores():
    source = articles([("a", 30, 100), ("b", 30, 90), ("c", 3, 5), ("d", 3, 1)])
    result = select_sequence(source, {"c", "d"}, RankingConfig())
    assert any(i["category_id"] in {"c", "d"} for i in result[:10])
    assert {i["category_id"] for i in result[:20]} >= {"c", "d"}
    assert max(len(list(g)) for _, g in groupby(i["category_id"] for i in result)) <= 3
    assert len({i["id"] for i in result}) == len(result)
    assert {i["id"]: i["ranking"]["score"] for i in result} == {
        i["id"]: i["ranking"]["score"] for i in source if i["id"] in {r["id"] for r in result}
    }
    promoted = [i for i in result if i["ranking"]["exploration_promoted"]]
    assert promoted and all("новую тему" in i["ranking"]["explanations"][-1] for i in promoted)
    assert select_sequence(source, {"c", "d"}, RankingConfig()) == result
    assert all(i["ranking"]["explanations"] == [] for i in source)


def test_natural_exploration_counts_without_extra_promotion():
    result = select_sequence(
        articles([("a", 20, 100), ("c", 1, 99), ("d", 1, 98)]), {"c", "d"}, RankingConfig()
    )
    assert not any(i["ranking"]["exploration_promoted"] for i in result[:20])


@pytest.mark.parametrize("unknown", [set(), {"missing"}, {"a"}, {"a", "b"}])
def test_absent_or_single_category_and_short_sequence(unknown):
    result = select_sequence(articles([("a", 30, 100)]), unknown, RankingConfig())
    assert len(result) == 3


def test_only_one_available_exploration_article():
    result = select_sequence(
        articles([("a", 30, 100), ("b", 30, 90), ("c", 1, 1)]), {"c"}, RankingConfig()
    )
    assert sum(i["category_id"] == "c" for i in result[:10]) == 1


def test_lookahead_preserves_spacer_for_conflicting_constraints():
    config = RankingConfig(
        max_category_run=1,
        exploration_first_window=3,
        exploration_first_minimum=2,
        exploration_window=5,
        exploration_minimum=2,
    )
    result = select_sequence(articles([("a", 1, 100), ("c", 2, 1)]), {"c"}, config)
    assert [i["category_id"] for i in result] == ["c", "a", "c"]


def test_pruning_preserves_order_and_cuts_invalid_tail():
    source = articles([("a", 4, 100), ("b", 1, 90)])
    source.insert(3, source.pop())
    allowed = {i["id"] for i in source if i["category_id"] != "b"}
    valid, truncated = valid_prefix(source, allowed, 3)
    assert [i["id"] for _, i in valid] == [i["id"] for i in source[:3]]
    assert truncated


@pytest.mark.parametrize(
    "params",
    [
        {"exploration_first_window": 20},
        {"exploration_first_minimum": 3},
        {"exploration_minimum": -1},
        {"exploration_window": 0},
    ],
)
def test_exploration_config_validation(params):
    with pytest.raises(ValueError):
        RankingConfig(**params)
