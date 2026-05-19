from __future__ import annotations

import re


CASE_KIND = "\ud0c0\uacbd"


class CaseNumberError(ValueError):
    pass


def parse_case_number(case_number: str) -> tuple[str, str, str]:
    text = re.sub(r"\s+", "", str(case_number or ""))
    match = re.fullmatch(rf"(\d{{4}}){CASE_KIND}(\d+)", text)
    if not match:
        raise CaseNumberError(f"case_number must look like 2019{CASE_KIND}28938.")
    return match.group(1), match.group(2), f"{match.group(1)}{CASE_KIND}{match.group(2)}"


def build_case_number(year: str, number: str) -> str:
    return f"{str(year).strip()}{CASE_KIND}{str(number).strip()}"

