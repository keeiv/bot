"""Plain-text summaries of a profile, for the AI characters."""

from src.services.endfield_service.constants import MAX_ROSTER
from src.services.endfield_service.models import Account
from src.services.endfield_service.models import Operator
from src.services.endfield_service.models import Profile


def _when(read_at: float, now: float, service: str) -> str:
    age = now - read_at
    if age < 600:  # a linked account is read every few minutes at most
        return "read just now"
    return f"read {int(age // 60)} min ago ({service} did not answer just now)"


def _operator_line(op: Operator) -> str:
    parts = [
        f"{op.name} {op.rarity}★ {op.element} {op.profession} Lv{op.level} potential {op.potential}"
    ]
    if op.weapon:
        parts.append(
            f"{op.weapon.name} {op.weapon.rarity}★ Lv{op.weapon.level} weapon potential {op.weapon.potential}"
        )
    if op.sets:
        parts.append(", ".join(f"{name} ×{count}" for name, count in op.sets))
    if op.skills:
        parts.append(" ".join(f"{kind} {level}" for kind, level in op.skills))
    return "- " + " · ".join(parts)


def describe_account(account: Account, now: float) -> str:
    """The member's whole roster for the AI characters; the UID and token stay out."""
    head = f"Arknights: Endfield — name {account.name or 'unknown'}"
    if account.stamina is not None:
        head += f", stamina {account.stamina}/{account.stamina_max}"
    lines = [
        f"({_when(account.read_at, now, 'SKPORT')})",
        head,
        f"operators owned ({len(account.operators)}):",
    ]
    lines += [_operator_line(op) for op in account.operators[:MAX_ROSTER]]
    if len(account.operators) > MAX_ROSTER:
        lines.append(
            f"- and {len(account.operators) - MAX_ROSTER} more at lower levels"
        )
    return "\n".join(lines)


def describe(profile: Profile, now: float) -> str:
    """The profile as plain lines for the AI characters (English labels, game names).

    The UID is left out: the model needs the operators, not the account.
    """
    age = now - profile.read_at
    when = (
        "read just now"
        if age < 120
        else f"read {int(age // 60)} min ago (Enka.Network did not answer just now)"
    )
    lines = [
        f"({when})",
        f"Arknights: Endfield ({profile.region}) — name {profile.name}, "
        f"authority level {profile.adventure_level}, world level {profile.world_level}, "
        f"{profile.operators_owned} operators and {profile.weapons_owned} weapons owned",
        f"operators in the public showcase ({len(profile.showcase)}; the others are not visible):",
    ]
    lines += [_operator_line(op) for op in profile.showcase]
    return "\n".join(lines)
