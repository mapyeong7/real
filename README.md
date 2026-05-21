# Court Auction Tracker

`courtauction.go.kr` 내부 JSON 검색 API로 법원경매 물건을 수집하고, SQLite에 저장한 뒤 신규/중요 변경 물건을 텔레그램으로 보내는 개인용 CLI입니다.

DB가 원본이고 엑셀은 검토와 메모 입력을 위한 산출물입니다. 현재 기본 설정은 `대구 수성구`, `대구 달서구`의 `아파트`만 수집합니다.

수집 물건은 감정가, 최저가, 최저가율, 유찰횟수, 매각기일 D-Day를 엑셀과 텔레그램 알림에 표시합니다. `문서분석요청`에 `Y`를 표시한 물건만 별도 분석해 문서 위험도, 위험 키워드, 문서분석 상세를 채웁니다.

## Setup

macOS:

```sh
cd /Users/passi/dev/real
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
cp config/config.example.yaml config/config.yaml
```

Windows:

```powershell
cd C:\dev\real
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
Copy-Item config\config.example.yaml config\config.yaml
```

`.env`에는 텔레그램 값만 넣습니다.

```text
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
```

학교망처럼 Telegram API가 막히는 환경에서는 이메일 fallback을 켤 수 있습니다.

```text
EMAIL_SMTP_HOST=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_USERNAME=...
EMAIL_PASSWORD=...
EMAIL_FROM=...
EMAIL_TO=...
```

`config.yaml`에서 이메일을 켜면 Telegram 전송 실패 시 같은 요약과 `latest.xlsx`를 이메일로 보냅니다.

```yaml
email:
  enabled: true
  smtp_port: 587
  use_starttls: true
  attach_excel_on_changes: true
```

## Config

지역 코드는 `config/regions.yaml`에서 관리하고, 실제 검색 지역은 이름으로만 설정합니다.

```yaml
search:
  regions_file: config/regions.yaml
  areas:
    - 대구 수성구
    - 대구 달서구

filters:
  property_types:
    - 아파트
```

새 지역이 필요하면 `config/regions.yaml`에 시도/시군구 이름과 코드를 추가한 뒤 `config.yaml`의 `search.areas`에 이름을 넣으면 됩니다.

## Commands

```sh
auction regions search 수성
auction regions list
auction regions validate
auction areas
auction run
auction run --analyze-requested
auction run --no-telegram
auction export excel
auction export excel --include-expired
auction export excel --include-outside-areas
auction import-notes output/latest.xlsx
auction docs analyze-requested --excel output/latest.xlsx
auction link-server
auction db stats
auction db logs
auction db backup
auction db prune --current-filter
auction db prune --current-filter --yes
auction db prune-snapshots --days 30
auction db prune-snapshots --days 30 --yes
auction telegram-test
auction email-test
```

`auction run`은 설정된 지역을 조회하고, 현재 필터에 맞는 물건만 DB 저장/변경 감지/텔레그램 알림 대상으로 처리합니다. 실행 전 `output/latest.xlsx`의 수동 입력값을 DB에 먼저 반영하고, 실행 후 `latest.xlsx`를 항상 갱신합니다. 신규 또는 변경 물건이 있을 때만 텔레그램 알림을 보냅니다. 현재 `search.areas`에 없는 지역의 기존 DB 물건과 매각기일이 오늘보다 이전인 물건은 DB에는 남기지만 기본 엑셀 산출물에서는 제외합니다.

`email.enabled: true`이면 Telegram 전송이 실패했을 때 이메일 fallback으로 같은 알림과 엑셀 첨부를 보냅니다. 이메일 연결만 확인하려면 `auction email-test`를 사용합니다.

지난 매각기일 물건까지 포함한 전체 엑셀을 다시 뽑으려면 `auction export excel --include-expired`를 사용합니다.

현재 설정 지역 밖의 기존 DB 물건까지 포함하려면 `auction export excel --include-outside-areas`를 사용합니다.

`auction run --analyze-requested`는 일반 수집 후 `문서분석요청=Y` 물건까지 이어서 분석합니다. 문서분석만 따로 실행하려면 `auction docs analyze-requested --excel output/latest.xlsx`를 사용합니다.

법원 사이트 일부 지역 조회 실패, 엑셀 메모 동기화 실패, 전체 실행 실패가 발생하면 텔레그램으로 `[경매 프로그램 오류]` 알림을 보냅니다. `--no-telegram`을 붙인 테스트 실행에서는 실패 알림도 보내지 않습니다.

`auction db stats`는 현재 DB에서 설정 필터에 맞는 물건과 필터 밖 물건 수를 보여줍니다. `auction db prune --current-filter`는 삭제 후보만 보여주는 드라이런이고, 실제 삭제는 `--yes`를 붙였을 때만 실행됩니다. 메모, 관심도, 네이버 링크, 숨김 표시, 문서분석요청이 있는 물건은 기본적으로 삭제하지 않습니다.

`auction db backup`은 SQLite 백업 파일을 `data/backups`에 생성합니다. `auction db prune-snapshots --days 30`은 30일보다 오래된 스냅샷 삭제 후보 수를 보여주고, 실제 삭제는 `--yes`를 붙였을 때만 수행합니다.

엑셀의 `링크` 컬럼은 `http://127.0.0.1:8765/open?item_id=...` 형식의 로컬 프로그램 링크입니다. 엑셀에서 링크를 쓰려면 먼저 `auction link-server`, macOS의 `scripts/link_server.sh`, 또는 Windows의 `scripts\link_server.ps1`을 켜둡니다. 링크를 클릭하면 로컬 서버가 DB에서 해당 물건을 찾아 법원경매 상세 화면을 엽니다.

`문서분석요청`, `네이버단지링크`, `메모`, `관심도`, `숨김여부`를 수정한 뒤 아래 명령으로 DB에 다시 반영할 수 있습니다. 물건 시트의 `문서분석요청`, `관심도`, `숨김여부`는 드롭다운으로 입력할 수 있고, `item_id`는 숨김 처리됩니다.

```sh
auction import-notes output/latest.xlsx
```

## Scripts

공통 실행 로직은 `scripts/lib/auction_env.sh`와 `scripts/lib/auction_env.ps1`에서 관리합니다. `AUCTION_PYTHON` 환경변수를 지정하면 원하는 Python 실행 파일을 강제로 사용할 수 있습니다.

macOS:

- `scripts/run_daily.sh`: 지역 검색, DB 저장, 신규/변경 텔레그램 알림
- `scripts/run_test.sh`: 텔레그램 없이 수집 테스트
- `scripts/run_with_docs.sh`: 수집 후 `문서분석요청=Y` 물건까지 분석
- `scripts/analyze_requested.sh`: `output/latest.xlsx`의 `문서분석요청=Y` 물건만 분석
- `scripts/export_excel.sh`: `output/latest.xlsx` 생성
- `scripts/import_notes.sh`: `output/latest.xlsx`의 수동 메모를 DB로 반영
- `scripts/link_server.sh`: 엑셀 `링크` 클릭을 처리하는 로컬 서버 실행
- `scripts/db_stats.sh`: DB 현황 출력
- `scripts/backup_db.sh`: DB 백업 생성
- `scripts/register_daily_launchd.sh`: macOS launchd에 매일 실행 등록
- `scripts/unregister_daily_launchd.sh`: 등록된 launchd 작업 제거

Windows:

- `scripts\run_daily.ps1`: 지역 검색, DB 저장, 신규/변경 텔레그램 알림
- `scripts\run_test.ps1`: 텔레그램 없이 수집 테스트
- `scripts\run_with_docs.ps1`: 수집 후 `문서분석요청=Y` 물건까지 분석
- `scripts\analyze_requested.ps1`: `output\latest.xlsx`의 `문서분석요청=Y` 물건만 분석
- `scripts\export_excel.ps1`: `output\latest.xlsx` 생성
- `scripts\import_notes.ps1`: `output\latest.xlsx`의 수동 메모를 DB로 반영
- `scripts\link_server.ps1`: 엑셀 `링크` 클릭을 처리하는 로컬 서버 실행
- `scripts\db_stats.ps1`: DB 현황 출력
- `scripts\backup_db.ps1`: DB 백업 생성
- `scripts\register_daily_task.ps1`: Windows 작업 스케줄러에 매일 실행 등록
- `scripts\unregister_daily_task.ps1`: 등록된 작업 스케줄러 제거

## Scheduling

macOS launchd에는 아래처럼 등록합니다.

```sh
./scripts/register_daily_launchd.sh
```

기본값은 매일 오전 9시에 `scripts/run_daily.sh`를 실행하고, 로그는 `output/auction_daily.log`와 `output/auction_daily.err.log`에 남깁니다. 시간을 바꾸려면:

```sh
./scripts/register_daily_launchd.sh --at 08:30
```

수집 후 문서분석요청까지 자동 실행하려면:

```sh
./scripts/register_daily_launchd.sh --with-docs
```

등록을 제거하려면:

```sh
./scripts/unregister_daily_launchd.sh
```

Windows 작업 스케줄러에는 아래처럼 등록합니다.

```powershell
.\scripts\register_daily_task.ps1
```

시간을 바꾸려면:

```powershell
.\scripts\register_daily_task.ps1 -At 08:30
```

수집 후 문서분석요청까지 자동 실행하려면:

```powershell
.\scripts\register_daily_task.ps1 -WithDocs
```

등록을 제거하려면:

```powershell
.\scripts\unregister_daily_task.ps1
```
