import unittest

from daily_flight_scraper import extract_prices


class ExtractPricesTests(unittest.TestCase):
    def test_extracts_unique_configured_currency_fares(self):
        fares = extract_prices(
            ["Best flight SAR 2,450.00 · Saudia", "Best flight SAR 2,450.00 · Saudia"],
            "https://example.test/search",
            "SAR",
        )

        self.assertEqual(len(fares), 1)
        self.assertEqual(fares[0]["price"], 2450)
        self.assertEqual(fares[0]["currency"], "SAR")
        self.assertEqual(fares[0]["source"], "Skyscanner")

    def test_supports_currency_after_amount_and_filters_other_currencies(self):
        fares = extract_prices(
            ["2,100 SAR", "£450"],
            "https://example.test/search",
            "SAR",
        )

        self.assertEqual([fare["price"] for fare in fares], [2100])

    def test_no_matching_fares_returns_empty_list(self):
        self.assertEqual(extract_prices(["No flights found"], "https://example.test", "SAR"), [])


if __name__ == "__main__":
    unittest.main()
