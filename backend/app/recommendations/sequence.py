"""Deterministic rank-greedy selection with quota feasibility lookahead.

Only category counts matter to feasibility; each category's head is its best article.
The bounded quotas (at most three) keep the lookahead small, independent of cache size.
"""

from functools import lru_cache


def select_sequence(articles, unexplored, config):
    categories = sorted({a["category_id"] for a in articles})
    indexes = {c: i for i, c in enumerate(categories)}
    buckets = [[] for _ in categories]
    for rank, article in enumerate(articles):
        buckets[indexes[article["category_id"]]].append((rank, article))
    unknown = {indexes[c] for c in unexplored if c in indexes}
    remaining = tuple(len(b) for b in buckets)
    total_unknown = sum(remaining[i] for i in unknown)
    checkpoints = [
        (config.exploration_first_window, min(config.exploration_first_minimum, total_unknown), 0),
        (
            config.exploration_window,
            min(config.exploration_minimum, total_unknown),
            min(config.exploration_minimum, len(unknown)),
        ),
    ]

    @lru_cache(maxsize=10000)
    def steps(counts, last, run, need, distinct, seen):
        if need <= 0 and distinct <= len(seen):
            return 0
        useful = [
            i
            for i in unknown
            if counts[i]
            and (need > 0 or i not in seen)
            and (i != last or run < config.max_category_run)
        ]
        # A spacer is useful only when the last category blocks an otherwise useful draw.
        if not useful:
            blocked = last in unknown and counts[last] and run >= config.max_category_run
            choices = [i for i, n in enumerate(counts) if n and i != last] if blocked else []
        else:
            choices = useful
        best = 1000
        for i in choices:
            rest = list(counts)
            rest[i] -= 1
            tail = steps(
                tuple(rest),
                i,
                run + 1 if i == last else 1,
                max(0, need - int(i in unknown)),
                distinct,
                seen | frozenset([i]) if i in unknown else seen,
            )
            best = min(best, 1 + tail)
        return best

    result, used, seen, last, run = [], 0, frozenset(), -1, 0
    while any(remaining):
        position = len(result) + 1
        heads = sorted(
            (b[len(b) - remaining[i]][0], i) for i, b in enumerate(buckets) if remaining[i]
        )
        eligible = [(rank, i) for rank, i in heads if i != last or run < config.max_category_run]
        if not eligible:
            break
        goals = [
            (window, target, distinct)
            for window, target, distinct in checkpoints
            if position <= window
            and steps(remaining, last, run, max(0, target - used), distinct, seen)
            <= window - position + 1
        ]
        choice = eligible[0]
        for candidate in eligible:
            _, i = candidate
            rest = list(remaining)
            rest[i] -= 1
            next_seen = seen | frozenset([i]) if i in unknown else seen
            if all(
                steps(
                    tuple(rest),
                    i,
                    run + 1 if i == last else 1,
                    max(0, target - used - int(i in unknown)),
                    distinct,
                    next_seen,
                )
                <= window - position
                for window, target, distinct in goals
            ):
                choice = candidate
                break
        rank, i = choice
        article = buckets[i][len(buckets[i]) - remaining[i]][1]
        promoted = choice != eligible[0]
        diversity = not promoted and choice != heads[0]
        explanation = list(article["ranking"]["explanations"])
        if promoted:
            explanation.append(
                "Предлагаем вам новую тему, чтобы лучше узнать ваши интересы."
                if i in unknown
                else "Порядок учитывает знакомство с новыми темами."
            )
        if diversity:
            explanation.append("Новость добавлена для разнообразия вашей подборки.")
        result.append(
            {
                **article,
                "ranking": {
                    **article["ranking"],
                    "unexplored_category": i in unknown,
                    "exploration_promoted": promoted,
                    "diversity_promoted": diversity,
                    "explanations": explanation,
                },
            }
        )
        rest = list(remaining)
        rest[i] -= 1
        remaining = tuple(rest)
        if i in unknown:
            used += 1
            seen |= frozenset([i])
        run, last = (run + 1 if last == i else 1), i
    return result


def valid_prefix(items, available_ids, max_run):
    """Remove unavailable articles, never reorder or fill gaps; cut an invalid tail."""
    result, last, run = [], None, 0
    truncated = False
    for index, item in enumerate(items):
        if item["id"] not in available_ids:
            continue
        category = item["category_id"]
        run = run + 1 if category == last else 1
        if run > max_run:
            truncated = True
            break
        result.append((index, item))
        last = category
    return result, truncated
