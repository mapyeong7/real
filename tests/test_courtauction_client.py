import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.config import CourtAuctionConfig, SearchArea
from auction_tracker.courtauction_client import CourtAuctionClient
from auction_tracker.models import AuctionItem


class CourtAuctionClientTests(unittest.TestCase):
    def test_searches_area_with_websquare_body(self):
        session = FakeSession()
        client = CourtAuctionClient(_config(), session=session)
        result = client.search_area(SearchArea(name="Daegu Suseong", sido_code="27", sgg_code="260"))

        self.assertEqual(result.total_items, 1)
        self.assertEqual(result.total_cases, 1)
        self.assertEqual(result.rows[0]["srnSaNo"], "2024\ud0c0\uacbd3534")
        posted = session.posts[0]["json"]
        self.assertEqual(posted["dma_srchGdsDtlSrchInfo"]["rprsAdongSdCd"], "27")
        self.assertEqual(posted["dma_srchGdsDtlSrchInfo"]["rprsAdongSggCd"], "260")
        self.assertEqual(session.posts[0]["headers"]["SC-Pgmid"], "PGJ151M01")

    def test_fetches_item_detail_with_websquare_wrapper(self):
        session = FakeSession()
        client = CourtAuctionClient(_config(), session=session)
        item = AuctionItem(
            item_id="courtauction:B000320:20250130030912:1:1",
            court_name="\ub300\uad6c\uc11c\ubd80\uc9c0\uc6d0",
            case_number="2025\ud0c0\uacbd30912",
            item_number="1",
            raw={"raw": {"boCd": "B000320", "srnSaNo": "2025\ud0c0\uacbd30912", "maemulSer": "1"}},
        )

        detail = client.fetch_item_detail(item)

        self.assertEqual(detail["dspslGdsDxdyInfo"]["gdsSpcfcRmk"], "\ub300\ud56d\ub825 \uc788\ub294 \uc784\ucc28\uc778 \uc788\uc74c")
        post = session.posts[0]
        self.assertEqual(post["headers"]["SC-Pgmid"], "PGJ15BM01")
        self.assertIn("dma_srchGdsDtlSrch", post["json"])
        self.assertEqual(post["json"]["dma_srchGdsDtlSrch"]["cortOfcCd"], "B000320")


class FakeSession:
    def __init__(self):
        self.posts = []

    def get(self, url, headers=None, timeout=None):
        return FakeResponse({"status": 200})

    def post(self, url, headers=None, json=None, timeout=None):
        self.posts.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        if url.endswith("/pgj/pgj15B/selectAuctnCsSrchRslt.on"):
            return FakeResponse(
                {
                    "status": 200,
                    "data": {
                        "dma_result": {
                            "dspslGdsDxdyInfo": {
                                "gdsSpcfcRmk": "\ub300\ud56d\ub825 \uc788\ub294 \uc784\ucc28\uc778 \uc788\uc74c"
                            }
                        }
                    },
                }
            )
        return FakeResponse(
            {
                "status": 200,
                "message": "\uac80\uc0c9 \uacb0\uacfc\uac00 \uc870\ud68c\ub418\uc5c8\uc2b5\ub2c8\ub2e4.",
                "data": {
                    "dma_pageInfo": {"totalCnt": "1", "groupTotalCount": 1, "pageNo": "1", "pageSize": "40"},
                    "dlt_srchResult": [_row()],
                },
            }
        )


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        return None


def _config():
    return CourtAuctionConfig(
        base_url="https://www.courtauction.go.kr",
        index_path="/pgj/index.on",
        search_endpoint="/pgj/pgjsearch/searchControllerMain.on",
        page_size=40,
        timeout_seconds=30,
        user_agent="Mozilla/5.0",
    )


def _row():
    return {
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


if __name__ == "__main__":
    unittest.main()
