import unittest

from wikitimeline import server


class BucketGridTests(unittest.TestCase):
    def test_bucket_sizes_snap_to_powers_of_two(self):
        self.assertEqual(server.bucket_days(100), 128)
        self.assertEqual(server.bucket_days(90), 64)
        self.assertEqual(server.bucket_days(0.2), 1)

    def test_buckets_stay_put_when_the_view_moves(self):
        size = server.bucket_days(1000)
        self.assertEqual(server.BUCKET_ORIGIN_DAY % size, 0)
        bucket_of = lambda day: (day - server.BUCKET_ORIGIN_DAY) // size
        self.assertEqual(bucket_of(-5_000_000_000_000) + 1, bucket_of(-5_000_000_000_000 + size))
        self.assertEqual(bucket_of(-1) + 1, bucket_of(-1 + size))


if __name__ == "__main__":
    unittest.main()
