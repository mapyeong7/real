import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.config import BidDateFilter, FilterConfig, PriceFilter, SearchArea
from auction_tracker.filters import matches_filters
from auction_tracker.normalizer import normalize_courtauction_row
from auction_tracker.presentation import format_alert_item, format_korean_money, format_sale_date_with_dday


SAMPLE = {
    "boCd": "B000310",
    "saNo": "20240130003534",
    "maemulSer": "1",
    "mokmulSer": "1",
    "srnSaNo": "2024\ud0c0\uacbd3534",
    "jiwonNm": "\ub300\uad6c\uc9c0\ubc29\ubc95\uc6d0",
    "printSt": "\ub300\uad6c\uad11\uc5ed\uc2dc \uc218\uc131\uad6c \ubc94\uc5b4\ub3d9 1",
    "dspslUsgNm": "\uc544\ud30c\ud2b8",
    "gamevalAmt": "264000000",
    "minmaePrice": "184800000",
    "maeGiil": "20260601",
    "maeHh1": "1000",
    "maePlace": "\uacbd\ub9e4\ubc95\uc815",
    "yuchalCnt": "1",
}


class NormalizerFilterTests(unittest.TestCase):
    def test_normalizes_courtauction_row_to_item(self):
        item = normalize_courtauction_row(SAMPLE)
        self.assertEqual(item.item_id, "courtauction:B000310:20240130003534:1:1")
        self.assertEqual(item.case_number, "2024\ud0c0\uacbd3534")
        self.assertEqual(item.minimum_price, 184800000)
        self.assertEqual(item.appraisal_price, 264000000)
        self.assertEqual(item.minimum_price_rate, 70.0)
        self.assertEqual(item.failed_bid_count, 1)
        self.assertEqual(item.sale_date, "2026-06-01 10:00")
        self.assertEqual(item.address, "\ub300\uad6c\uad11\uc5ed\uc2dc \uc218\uc131\uad6c \ubc94\uc5b4\ub3d9 1")

    def test_filters_by_region_price_type_and_date(self):
        item = normalize_courtauction_row(SAMPLE)
        filters = FilterConfig(
            regions=["\uc218\uc131\uad6c"],
            price=PriceFilter(min=100000000, max=300000000),
            property_types=["\uc544\ud30c\ud2b8"],
            bid_date=BidDateFilter(start="20260601", end="20260630"),
        )
        self.assertTrue(matches_filters(item, filters))

    def test_property_type_filter_uses_use_type_not_address(self):
        sample = dict(SAMPLE)
        sample["printSt"] = "\uc544\ud30c\ud2b8\ub85c 1"
        sample["dspslUsgNm"] = "\ub2e4\uc138\ub300\uc8fc\ud0dd"
        item = normalize_courtauction_row(sample)
        self.assertFalse(matches_filters(item, FilterConfig(property_types=["\uc544\ud30c\ud2b8"])))

    def test_normalizer_keeps_search_area(self):
        area = SearchArea(
            name="\ub300\uad6c \uc218\uc131\uad6c",
            sido_code="27",
            sgg_code="260",
            sido_name="\ub300\uad6c",
            sgg_name="\uc218\uc131\uad6c",
        )
        item = normalize_courtauction_row(SAMPLE, area=area)
        self.assertEqual(item.search_area, "\ub300\uad6c \uc218\uc131\uad6c")
        self.assertEqual(item.sgg_name, "\uc218\uc131\uad6c")

    def test_document_analysis_is_not_filled_from_list_payload(self):
        sample = dict(SAMPLE)
        sample["mulBigo"] = "\uc120\uc21c\uc704 \uac00\ub4f1\uae30 \uac00\ucc98\ubd84 \uac00\uc555\ub958 \uc555\ub958"
        item = normalize_courtauction_row(sample)
        self.assertEqual(item.document_risk_level, "")
        self.assertEqual(item.risk_keywords, [])
        self.assertEqual(item.risk_detail, "")
        message = format_alert_item(item)
        self.assertIn("\ubc95\uc6d0: \ub300\uad6c\uc9c0\ubc29\ubc95\uc6d0", message)
        self.assertNotIn("[\uacbd\ub9e4 \ubb3c\uac74 \uc54c\ub9bc]", message)
        self.assertNotIn("\ubb3c\uac74\ubc88\ud638:", message)
        self.assertNotIn("\uc6a9\ub3c4:", message)
        self.assertIn("\ucd5c\uc800\uac00\uc728: 70.0%", message)
        self.assertNotIn("\ubb38\uc11c \ubd84\uc11d", message)

        analyzed_item = replace(
            item,
            document_risk_level="\ub192\uc74c",
            risk_keywords=["\uc120\uc21c\uc704"],
            risk_detail="\uc704\ud5d8 \ud0a4\uc6cc\ub4dc 1\uac1c \ubc1c\uacac: \uc120\uc21c\uc704",
        )
        message = format_alert_item(analyzed_item)
        self.assertIn("\ubb38\uc11c \ubd84\uc11d", message)

    def test_presentation_helpers(self):
        self.assertEqual(format_korean_money(537000000), "5\uc5b5 3,700\ub9cc\uc6d0")
        self.assertEqual(format_korean_money(400000000), "4\uc5b5\uc6d0")
        self.assertEqual(
            format_sale_date_with_dday("2026-05-22 10:00", today=__import__("datetime").date(2026, 5, 17)),
            "2026-05-22 (5\uc77c \ud6c4)",
        )


if __name__ == "__main__":
    unittest.main()
