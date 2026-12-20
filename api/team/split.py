def split_pot(pot_cents, member_ids, day):
    """Share a shift's pot equally, to the cent. Returns {member_id: cents}.

    €10.00 between 3 -> 334, 333, 333.

    Leftover cents go one per person. The first to get one changes every day,
    so nobody is always favoured:

        day 1   +1   .   .
        day 2    .  +1   .
        day 3    .   .  +1
    """
    if not member_ids:
        return {}

    count = len(member_ids)
    base, leftover = divmod(pot_cents, count)
    first = day.toordinal() % count

    # Sorted, so the same day always gives the same result.
    shares = {}
    for position, member_id in enumerate(sorted(member_ids)):
        gets_one_more = (position - first) % count < leftover
        shares[member_id] = base + 1 if gets_one_more else base

    return shares
