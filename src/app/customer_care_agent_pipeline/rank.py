from typing import Callable, Any


def reverse_rank(candidates: list[list[dict[str, Any]]], const: int = 60, hash_f: Callable = hash) -> list[
    dict[str, Any]]:
    score_dict = {}

    for chunk in candidates:
        for rank, c in enumerate(chunk):
            key = hash_f(c)
            if key not in score_dict:
                score_dict[key] = c
                score_dict[key]["rank"] = 0.0
            score_dict[key]["rank"] += 1 / (const + rank)

    return sorted(score_dict.values(), key=lambda cand: -cand["rank"])




