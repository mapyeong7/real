from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover - exercised when PyYAML is not installed
    yaml = None

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - exercised when python-dotenv is not installed
    load_dotenv = None


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class AppConfig:
    state_db: Path
    output_dir: Path
    timezone: str = "Asia/Seoul"


@dataclass(frozen=True)
class CourtAuctionConfig:
    base_url: str
    index_path: str
    search_endpoint: str
    page_size: int
    timeout_seconds: int
    user_agent: str


@dataclass(frozen=True)
class SearchArea:
    name: str
    sido_code: str
    sgg_code: str
    emd_code: str = ""
    sido_name: str = ""
    sgg_name: str = ""


@dataclass(frozen=True)
class SearchConfig:
    areas: list[SearchArea] = field(default_factory=list)
    regions_file: Path | None = None


@dataclass(frozen=True)
class PriceFilter:
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True)
class BidDateFilter:
    start: str = ""
    end: str = ""


@dataclass(frozen=True)
class FilterConfig:
    regions: list[str] = field(default_factory=list)
    price: PriceFilter = field(default_factory=PriceFilter)
    property_types: list[str] = field(default_factory=list)
    statuses: list[str] = field(default_factory=list)
    bid_date: BidDateFilter = field(default_factory=BidDateFilter)


@dataclass(frozen=True)
class TelegramConfig:
    enabled: bool
    bot_token: str
    chat_id: str
    max_detail_items: int
    attach_excel_on_changes: bool


@dataclass(frozen=True)
class EmailConfig:
    enabled: bool
    smtp_host: str
    smtp_port: int
    username: str
    password: str
    sender: str
    recipients: list[str]
    use_starttls: bool
    attach_excel_on_changes: bool


@dataclass(frozen=True)
class Settings:
    app: AppConfig
    courtauction: CourtAuctionConfig
    search: SearchConfig
    filters: FilterConfig
    telegram: TelegramConfig
    email: EmailConfig


def load_settings(
    config_path: str | Path = "config/config.yaml",
    *,
    disable_telegram: bool = False,
) -> Settings:
    _load_dotenv()
    path = Path(config_path)
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    data = _load_yaml(path)
    root = Path.cwd()

    app_raw = data.get("app", {})
    court_raw = data.get("courtauction", {})
    search_raw = data.get("search", {})
    filters_raw = data.get("filters", {})
    telegram_raw = data.get("telegram", {})
    email_raw = data.get("email", {})

    regions_file = _resolve_path(search_raw.get("regions_file", "config/regions.yaml"), root)
    region_registry = _load_region_registry(regions_file)

    settings = Settings(
        app=AppConfig(
            state_db=_resolve_path(app_raw.get("state_db", "data/auction_state.sqlite3"), root),
            output_dir=_resolve_path(app_raw.get("output_dir", "output"), root),
            timezone=str(app_raw.get("timezone", "Asia/Seoul")),
        ),
        courtauction=CourtAuctionConfig(
            base_url=str(court_raw.get("base_url", "https://www.courtauction.go.kr")).rstrip("/"),
            index_path=str(court_raw.get("index_path", "/pgj/index.on")),
            search_endpoint=str(court_raw.get("search_endpoint", "/pgj/pgjsearch/searchControllerMain.on")),
            page_size=int(court_raw.get("page_size", 40)),
            timeout_seconds=int(court_raw.get("timeout_seconds", 30)),
            user_agent=str(court_raw.get("user_agent", "Mozilla/5.0")),
        ),
        search=SearchConfig(
            areas=_parse_areas(search_raw.get("areas", []), region_registry),
            regions_file=regions_file,
        ),
        filters=FilterConfig(
            regions=[str(value).strip() for value in filters_raw.get("regions", []) if str(value).strip()],
            price=PriceFilter(
                min=_optional_int(filters_raw.get("price", {}).get("min")),
                max=_optional_int(filters_raw.get("price", {}).get("max")),
            ),
            property_types=[
                str(value).strip()
                for value in filters_raw.get("property_types", [])
                if str(value).strip()
            ],
            statuses=[str(value).strip() for value in filters_raw.get("statuses", []) if str(value).strip()],
            bid_date=BidDateFilter(
                start=_clean_date(str(filters_raw.get("bid_date", {}).get("start", "")).strip()),
                end=_clean_date(str(filters_raw.get("bid_date", {}).get("end", "")).strip()),
            ),
        ),
        telegram=TelegramConfig(
            enabled=bool(telegram_raw.get("enabled", True)) and not disable_telegram,
            bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
            chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
            max_detail_items=int(telegram_raw.get("max_detail_items", 20)),
            attach_excel_on_changes=bool(telegram_raw.get("attach_excel_on_changes", True)),
        ),
        email=EmailConfig(
            enabled=bool(email_raw.get("enabled", False)),
            smtp_host=os.getenv("EMAIL_SMTP_HOST", ""),
            smtp_port=int(os.getenv("EMAIL_SMTP_PORT", str(email_raw.get("smtp_port", 587)))),
            username=os.getenv("EMAIL_USERNAME", ""),
            password=os.getenv("EMAIL_PASSWORD", ""),
            sender=os.getenv("EMAIL_FROM", ""),
            recipients=_parse_email_recipients(os.getenv("EMAIL_TO", "")),
            use_starttls=bool(email_raw.get("use_starttls", True)),
            attach_excel_on_changes=bool(email_raw.get("attach_excel_on_changes", True)),
        ),
    )
    validate_settings(settings)
    return settings


def validate_settings(settings: Settings) -> None:
    if settings.courtauction.page_size <= 0:
        raise ConfigError("courtauction.page_size must be greater than 0.")
    if settings.courtauction.timeout_seconds <= 0:
        raise ConfigError("courtauction.timeout_seconds must be greater than 0.")
    if not settings.search.areas:
        raise ConfigError("search.areas must include at least one area.")
    for area in settings.search.areas:
        if not area.sido_code or not area.sgg_code:
            raise ConfigError("Each search area needs sido_code and sgg_code.")
    if settings.telegram.enabled:
        if not settings.telegram.bot_token:
            raise ConfigError("TELEGRAM_BOT_TOKEN is required when telegram.enabled is true.")
        if not settings.telegram.chat_id:
            raise ConfigError("TELEGRAM_CHAT_ID is required when telegram.enabled is true.")
    if settings.email.enabled:
        if not settings.email.smtp_host:
            raise ConfigError("EMAIL_SMTP_HOST is required when email.enabled is true.")
        if settings.email.smtp_port <= 0:
            raise ConfigError("EMAIL_SMTP_PORT must be greater than 0 when email.enabled is true.")
        if not settings.email.sender:
            raise ConfigError("EMAIL_FROM is required when email.enabled is true.")
        if not settings.email.recipients:
            raise ConfigError("EMAIL_TO is required when email.enabled is true.")
        if settings.email.username and not settings.email.password:
            raise ConfigError("EMAIL_PASSWORD is required when EMAIL_USERNAME is set.")
    if settings.filters.price.min is not None and settings.filters.price.max is not None:
        if settings.filters.price.min > settings.filters.price.max:
            raise ConfigError("filters.price.min cannot be greater than filters.price.max.")
    if settings.filters.bid_date.start:
        _parse_yyyymmdd(settings.filters.bid_date.start, "filters.bid_date.start")
    if settings.filters.bid_date.end:
        _parse_yyyymmdd(settings.filters.bid_date.end, "filters.bid_date.end")
    if settings.filters.bid_date.start and settings.filters.bid_date.end:
        if settings.filters.bid_date.start > settings.filters.bid_date.end:
            raise ConfigError("filters.bid_date.start cannot be later than filters.bid_date.end.")


def load_region_areas(path: str | Path = "config/regions.yaml") -> list[SearchArea]:
    return sorted(_load_region_registry(Path(path)).values(), key=lambda area: (area.sido_name, area.sgg_name))


def _parse_areas(raw_areas: Any, registry: dict[str, SearchArea] | None = None) -> list[SearchArea]:
    areas: list[SearchArea] = []
    if not isinstance(raw_areas, list):
        raise ConfigError("search.areas must be a list.")
    for raw in raw_areas:
        if isinstance(raw, str):
            area_name = _normalize_area_name(raw)
            if registry and area_name in registry:
                areas.append(registry[area_name])
                continue
            raise ConfigError(f"Unknown search area '{raw}'. Add it to search.regions_file.")
        if isinstance(raw, dict):
            name = str(raw.get("name", "")).strip()
            sido_name, sgg_name = _split_area_name(name)
            areas.append(
                SearchArea(
                    name=name,
                    sido_code=str(raw.get("sido_code", "")).strip(),
                    sgg_code=str(raw.get("sgg_code", "")).strip(),
                    emd_code=str(raw.get("emd_code", "")).strip(),
                    sido_name=str(raw.get("sido_name", sido_name)).strip(),
                    sgg_name=str(raw.get("sgg_name", sgg_name)).strip(),
                )
            )
            continue
        raise ConfigError("Each search area must be a name string or an object.")
    return areas


def _load_region_registry(path: Path) -> dict[str, SearchArea]:
    if not path.exists():
        return {}
    raw = _load_yaml(path)
    regions_raw = raw.get("regions", raw)
    if not isinstance(regions_raw, dict):
        raise ConfigError("regions file must contain a mapping.")
    registry: dict[str, SearchArea] = {}
    for sido_name, districts in regions_raw.items():
        if not isinstance(districts, dict):
            continue
        for sgg_name, values in districts.items():
            if not isinstance(values, dict):
                continue
            name = f"{sido_name} {sgg_name}".strip()
            area = SearchArea(
                name=name,
                sido_code=str(values.get("sido_code", "")).strip(),
                sgg_code=str(values.get("sgg_code", "")).strip(),
                emd_code=str(values.get("emd_code", "")).strip(),
                sido_name=str(sido_name).strip(),
                sgg_name=str(sgg_name).strip(),
            )
            registry[_normalize_area_name(name)] = area
    return registry


def _normalize_area_name(value: str) -> str:
    return " ".join(str(value).split())


def _split_area_name(value: str) -> tuple[str, str]:
    parts = _normalize_area_name(value).split(" ", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return value.strip(), ""


def _load_dotenv() -> None:
    if load_dotenv is not None:
        load_dotenv()
        return
    path = Path(".env")
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _load_yaml(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if yaml is not None:
        return yaml.safe_load(text) or {}
    return _parse_simple_yaml(text)


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    entries: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        line = raw_line.split(" #", 1)[0].rstrip()
        entries.append((len(line) - len(line.lstrip(" ")), line.strip()))

    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    for index, (indent, content) in enumerate(entries):
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if content.startswith("- "):
            if not isinstance(parent, list):
                raise ConfigError("Invalid YAML list indentation.")
            item_content = content[2:].strip()
            if ":" in item_content:
                key, value = _split_yaml_key_value(item_content)
                item: dict[str, Any] = {key: _parse_scalar(value)}
                parent.append(item)
                stack.append((indent, item))
            else:
                parent.append(_parse_scalar(item_content))
            continue

        key, value = _split_yaml_key_value(content)
        if value == "":
            next_is_list = _next_child_is_list(entries, index, indent)
            child: Any = [] if next_is_list else {}
            if isinstance(parent, dict):
                parent[key] = child
            else:
                raise ConfigError("Invalid YAML mapping indentation.")
            stack.append((indent, child))
        else:
            if isinstance(parent, dict):
                parent[key] = _parse_scalar(value)
            else:
                raise ConfigError("Invalid YAML scalar indentation.")
    return root


def _split_yaml_key_value(content: str) -> tuple[str, str]:
    if ":" not in content:
        raise ConfigError(f"Invalid YAML line: {content}")
    key, value = content.split(":", 1)
    return key.strip(), value.strip()


def _next_child_is_list(entries: list[tuple[int, str]], index: int, indent: int) -> bool:
    for next_indent, next_content in entries[index + 1 :]:
        if next_indent <= indent:
            return False
        return next_content.startswith("- ")
    return False


def _parse_scalar(value: str) -> Any:
    value = value.strip()
    if value == "[]":
        return []
    if value == "{}":
        return {}
    if value.startswith("{") and value.endswith("}"):
        return _parse_inline_map(value)
    if value in {'""', "''"}:
        return ""
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re_match := _int_text(value):
        return int(re_match)
    return value


def _parse_inline_map(value: str) -> dict[str, Any]:
    body = value[1:-1].strip()
    if not body:
        return {}
    result: dict[str, Any] = {}
    for part in body.split(","):
        key, raw_value = _split_yaml_key_value(part.strip())
        result[key] = _parse_scalar(raw_value)
    return result


def _int_text(value: str) -> str:
    if value and value.lstrip("-").isdigit():
        return value
    return ""


def _resolve_path(value: str | Path, root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return root / path


def _optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    return int(value)


def _parse_email_recipients(value: str) -> list[str]:
    return [part.strip() for part in value.replace(";", ",").split(",") if part.strip()]


def _clean_date(value: str) -> str:
    if not value:
        return ""
    return value.replace("-", "")


def _parse_yyyymmdd(value: str, label: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y%m%d")
    except ValueError as exc:
        raise ConfigError(f"{label} must be YYYYMMDD or YYYY-MM-DD.") from exc
