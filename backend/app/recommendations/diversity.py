def diversify(sorted_articles: list[dict], max_run: int) -> list[dict]:
    """Stable greedy selection; input scores and relative order never change."""
    remaining = list(sorted_articles)
    result = []
    last = None
    run = 0
    while remaining:
        index = 0
        if run >= max_run:
            index = next((i for i, item in enumerate(remaining) if item["category_id"] != last), -1)
            if index < 0:
                break
        item = remaining.pop(index)
        if index:
            item = {
                **item,
                "ranking": {
                    **item["ranking"],
                    "diversity_promoted": True,
                    "explanations": [
                        *item["ranking"]["explanations"],
                        "Новость добавлена для разнообразия вашей подборки.",
                    ],
                },
            }
        result.append(item)
        if item["category_id"] == last:
            run += 1
        else:
            last, run = item["category_id"], 1
    return result
