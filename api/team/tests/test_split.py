import random
from datetime import date, timedelta
from unittest import TestCase

from team.split import split_pot

DAY = date(2026, 12, 17)


class SplitPotTest(TestCase):
    def test_example(self):
        shares = split_pot(1000, [1, 2, 3], DAY)

        self.assertEqual(sorted(shares.values()), [333, 333, 334])

    def test_always_sums_to_the_pot(self):
        rng = random.Random(2026)
        for _ in range(5_000):
            pot = rng.randint(0, 1_000_000)
            members = rng.sample(range(1_000), rng.randint(1, 40))
            day = DAY + timedelta(days=rng.randint(0, 1_000))

            with self.subTest(pot=pot, members=len(members), day=day):
                shares = split_pot(pot, members, day)

                self.assertEqual(sum(shares.values()), pot)
                self.assertEqual(shares.keys(), set(members))
                self.assertLessEqual(max(shares.values()) - min(shares.values()), 1)
                self.assertTrue(all(type(cents) is int for cents in shares.values()))

    def test_leftover_cent_rotates(self):
        """One cent left for 4 people, 4 days in a row: each gets it once."""
        lucky = []
        for offset in range(4):
            shares = split_pot(401, [1, 2, 3, 4], DAY + timedelta(days=offset))
            lucky += [member for member, cents in shares.items() if cents == 101]

        self.assertEqual(sorted(lucky), [1, 2, 3, 4])

    def test_order_does_not_matter(self):
        self.assertEqual(split_pot(1001, [1, 2, 3], DAY), split_pot(1001, [3, 1, 2], DAY))

    def test_less_than_a_cent_each(self):
        self.assertEqual(sorted(split_pot(2, [1, 2, 3], DAY).values()), [0, 1, 1])

    def test_nobody_present(self):
        self.assertEqual(split_pot(1000, [], DAY), {})
