import unittest

import config


class ConfigTests(unittest.TestCase):
    def test_categories_are_unique(self):
        self.assertEqual(len(config.DEFAULT_CATEGORIES), 10)
        self.assertEqual(len(set(config.DEFAULT_CATEGORIES)), 10)

    def test_budget_thresholds_increase(self):
        self.assertLess(config.BUDGET_WARNING_PERCENT, config.BUDGET_CRITICAL_PERCENT)
        self.assertLess(config.BUDGET_CRITICAL_PERCENT, config.BUDGET_EXCEEDED_PERCENT)

    def test_demo_database_is_separate(self):
        self.assertNotEqual(config.DATABASE_PATH, config.DEMO_DATABASE_PATH)


if __name__ == "__main__":
    unittest.main()
