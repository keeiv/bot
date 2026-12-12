"""Reading HoYoLAB answers that the genshin library does not understand yet."""

import logging

import pydantic

logger = logging.getLogger(__name__)


# When a game update adds codes (new attributes, new traits) that genshin.py does not know yet, skip only that character rather than losing the whole list.
def _readable(model, data: dict, key: str, clear=()) -> dict:
    """``data`` without the entries of the ``key`` list that ``model`` cannot read; the lists in ``clear`` are emptied before the check."""
    base = {**data, **{name: [] for name in clear}}
    kept = []
    for item in data.get(key) or []:
        try:
            model(**{**base, key: [item]})
        except pydantic.ValidationError:
            logger.info("略過一筆 genshin.py 還讀不懂的 %s 資料", model.__name__)
            continue
        kept.append(item)
    return {**data, key: kept}


def _each(model, items) -> list:
    """Read ``items`` one at a time, skipping any that cannot be read."""
    parsed = []
    for item in items:
        try:
            parsed.append(model(**item))
        except pydantic.ValidationError:
            logger.info("略過一筆 genshin.py 還讀不懂的 %s 資料", model.__name__)
    return parsed
