"""Жеребьёвка: случайное паросочетание даритель -> получатель с исключениями."""
import random

class DrawImpossible(Exception):
    pass

def draw(ids, exclusions=(), rng=None):
    rng = rng or random.SystemRandom()
    ids = list(ids)
    if len(ids) < 3:
        raise DrawImpossible("Нужно минимум 3 участника")
    banned = {frozenset(p) for p in exclusions}
    options = {}
    for g in ids:
        options[g] = [r for r in ids if r != g and frozenset((g, r)) not in banned]
        rng.shuffle(options[g])
    giver_of = {}

    def augment(g, seen):
        for r in options[g]:
            if r in seen:
                continue
            seen.add(r)
            if r not in giver_of or augment(giver_of[r], seen):
                giver_of[r] = g
                return True
        return False

    order = ids[:]
    rng.shuffle(order)
    for g in order:
        if not augment(g, set()):
            raise DrawImpossible("С такими исключениями жеребьёвка невозможна. Уберите часть исключений или добавьте участников.")
    return {g: r for r, g in giver_of.items()}

def possible(ids, exclusions) -> bool:
    try:
        draw(ids, exclusions)
        return True
    except DrawImpossible:
        return False

def personal_limit(members: int) -> int:
    """Сколько человек участник может не ставить с собой в пару: чем меньше группа, тем меньше."""
    return 0 if members < 4 else 1 if members < 6 else 2
