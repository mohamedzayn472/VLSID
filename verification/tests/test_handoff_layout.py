"""Host proposal only. Block numbers start at the assumed Secure boundary."""
import unittest

BASE = 0x08000000
END = 0x08001000
# (first block, block count, required payload in bytes)
REGIONS = dict(provision=(0, 2, 128), fault_log=(2, 51, 51 * 64),
               boot_a=(53, 1, 16), boot_b=(54, 1, 16), scratch=(55, 1, 4),
               freshness_a=(56, 4, 148), freshness_b=(60, 4, 148))


def validate(regions, end=END):
    occupied = set()
    for name, (first, count, required) in regions.items():
        start = BASE + first * 64
        stop = start + count * 64
        if start % 64 or stop % 64 or required % 4:
            raise ValueError(f"alignment: {name}")
        if not BASE <= start < stop <= end:
            raise ValueError(f"containment: {name}")
        if stop - start < required:
            raise ValueError(f"payload: {name}")
        blocks = set(range(start, stop, 64))
        if occupied & blocks:
            raise ValueError(f"overlap: {name}")
        occupied.update(blocks)


class LayoutTests(unittest.TestCase):
    def test_proposal(self):
        validate(REGIONS)

    def test_conflicts(self):
        for changes, reason in [
            (dict(fault_log=(2, 62, 3968)), "overlap"),
            (dict(freshness_a=(56, 1, 148)), "payload"),
            (dict(scratch=(1, 1, 4)), "overlap"),
            (dict(scratch=(64, 1, 4)), "containment"),
            (dict(scratch=(55.5, 1, 4)), "alignment"),
        ]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, reason):
                validate({**REGIONS, **changes})
