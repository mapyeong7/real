import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auction_tracker.cases import parse_case_number
from auction_tracker.config import ConfigError, load_settings


CONFIG = """
app:
  state_db: data/test.sqlite3
  output_dir: output
courtauction:
  base_url: https://www.courtauction.go.kr
  index_path: /pgj/index.on
  search_endpoint: /pgj/pgjsearch/searchControllerMain.on
  page_size: 40
  timeout_seconds: 30
search:
  areas:
    - name: Daegu Suseong
      sido_code: "27"
      sgg_code: "260"
filters:
  regions: []
  price:
    min: 0
    max: 1000
  bid_date:
    start: ""
    end: ""
telegram:
  enabled: false
"""


class CasesConfigTests(unittest.TestCase):
    def test_parse_case_number(self):
        year, number, normalized = parse_case_number("2019 \ud0c0\uacbd 28938")
        self.assertEqual(year, "2019")
        self.assertEqual(number, "28938")
        self.assertEqual(normalized, "2019\ud0c0\uacbd28938")

    def test_config_loads_courtauction_area(self):
        path = _write_config(CONFIG)
        with patch("auction_tracker.config.load_dotenv", lambda *args, **kwargs: None), patch.dict(os.environ, {}, clear=True):
            settings = load_settings(path, disable_telegram=True)
        self.assertEqual(settings.search.areas[0].sido_code, "27")
        self.assertEqual(settings.search.areas[0].sgg_code, "260")

    def test_config_resolves_named_area_from_regions_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            regions_path = root / "regions.yaml"
            regions_path.write_text(
                """
regions:
  Daegu:
    Suseong:
      sido_code: "27"
      sgg_code: "260"
""",
                encoding="utf-8",
            )
            config_path = root / "config.yaml"
            config_path.write_text(
                f"""
app:
  state_db: {root.as_posix()}/state.sqlite3
  output_dir: {root.as_posix()}/output
courtauction:
  page_size: 40
  timeout_seconds: 30
search:
  regions_file: {regions_path.as_posix()}
  areas:
    - Daegu Suseong
telegram:
  enabled: false
""",
                encoding="utf-8",
            )
            settings = load_settings(config_path, disable_telegram=True)
        self.assertEqual(settings.search.areas[0].name, "Daegu Suseong")
        self.assertEqual(settings.search.areas[0].sido_name, "Daegu")

    def test_config_requires_at_least_one_area(self):
        path = _write_config(CONFIG.replace("    - name: Daegu Suseong\n      sido_code: \"27\"\n      sgg_code: \"260\"", ""))
        with self.assertRaises(ConfigError):
            load_settings(path, disable_telegram=True)


def _write_config(text: str) -> Path:
    temp_dir = tempfile.TemporaryDirectory()
    _TEMP_DIRS.append(temp_dir)
    path = Path(temp_dir.name) / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


_TEMP_DIRS = []


if __name__ == "__main__":
    unittest.main()
