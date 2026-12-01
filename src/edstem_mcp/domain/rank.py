from collections.abc import Callable, Iterable
from typing import TypeVar

_Item = TypeVar("_Item")


def rank_by_count(
    items: Iterable[_Item], *, count_and_number: Callable[[_Item], tuple[int, int]]
) -> list[_Item]:
    def key(item: _Item) -> tuple[int, int]:
        count, number = count_and_number(item)
        return -count, number

    return sorted(items, key=key)
