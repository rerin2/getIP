# getIP

도메인·URL·IP의 위치를 지도에 보여 주는 Windows용 개인 도구입니다.
위치 DB가 알려 주는 좌표를 그대로 믿지 않고, CDN·애니캐스트 주소는 지연 시간과 응답 헤더로 **실제로 접속되는 지점**을 추정해 근거와 신뢰도를 함께 보여 줍니다.

- `getIP.exe` — 지도 창 (콘솔 없음)
- `ip_lookup.exe` — 같은 기능의 대화형 콘솔 도구 (기록 DB를 같이 씀)

## 주요 기능

| 기능 | 설명 |
|---|---|
| 조회 | IP, ISP, 국가·도시, ASN, 좌표, 호스팅 여부 ([ip-api.com](https://ip-api.com)). IP가 여러 개인 도메인은 첫 IP를 조회하고, 나머지는 상세 화면의 IP 항목에서 고를 수 있음 |
| 위치 추정 | ASN·역방향 DNS로 CDN을 알아보고, DB 위치를 쓸지 버릴지 판단해 추정 위치·신뢰도·근거를 표시 |
| 접속 측정 | 버튼을 눌렀을 때만 실행. TCP 443·ping 지연으로 거리 반경 원을 그리고, HTTP 응답 헤더로 CDN 거점 도시를 확인 (Cloudflare `CF-RAY`, CloudFront `X-Amz-Cf-Pop`, Fastly `X-Served-By`) |
| 경로 추적 | `tracert` 결과를 홉마다 지도에 선으로 연결 |
| 프로그램 연결 | 이 PC에서 실행 중인 프로그램별 TCP 연결과 상대 IP의 위치 |
| 기록 | 조회 결과를 이 PC에 저장. 한 건 삭제·전체 삭제 |
| 내 위치 | 내 공인 IP 위치를 자동으로 쓰고, VPN 등으로 틀리면 지도에서 직접 지정 |
| 테마 | 시스템 설정 / 라이트 / 다크 |

## 요구 사항

- Windows 10/11 64비트
- [Microsoft Edge WebView2 런타임](https://developer.microsoft.com/microsoft-edge/webview2/) — Windows 11에는 기본으로 들어 있습니다. 없는 PC에서는 안내 창을 띄우고 기본 브라우저로 화면을 엽니다(안내 창을 닫으면 종료).
- 인터넷 연결 (위치 조회, 지도 타일)
- 지도 배경을 보려면 CARTO 키 ([지도 키 설정](#지도-키-설정-carto) 참고). 키가 없어도 마커·선·반경 원은 표시됩니다.

## 실행

### 실행 파일

`dist\getIP.exe`를 실행합니다. 처음 실행하면 `%APPDATA%\getIP\` 폴더와 기록 DB(`getip.db`)가 자동으로 만들어집니다.

- 한 파일 exe라 실행할 때마다 임시 폴더에 풀었다가 종료 시 지웁니다. 창이 뜨기까지 1~2초 걸립니다.
- 코드 서명을 하지 않은 exe라 인터넷에서 받은 파일이면 SmartScreen 경고가 뜰 수 있습니다. 직접 빌드한 파일인지 확인한 뒤 [추가 정보] → [실행]을 누르세요.
- 시작 메뉴 바로가기 만들기 (현재 사용자만, 관리자 권한 불필요):

  ```powershell
  powershell -ExecutionPolicy Bypass -File tools\install_shortcut.ps1
  ```

  지우려면 같은 명령 끝에 `-Remove`를 붙입니다. 바로가기는 저장소의 `dist\getIP.exe`를 가리키므로 저장소를 옮기면 다시 실행하세요.

### 소스에서 실행

Python 3.10 이상(3.10.11에서 개발·확인).

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python getip_app.py
```

| 명령 | 내용 |
|---|---|
| `python getip_app.py` | 지도 창 |
| `python -m getip.desktop --browser` | 전용 창 대신 기본 브라우저로 열기 (개발용) |
| `python ip_lookup.py` 또는 `python -m getip` | 대화형 콘솔 도구 |

## 지도 키 설정 (CARTO)

배경 지도는 CARTO 타일을 씁니다. CARTO는 키 없이는 타일을 주지 않으므로 키를 넣어야 배경이 보입니다.

1. CARTO에서 basemaps API 키를 발급받습니다. 무료 키는 개인·연구·교육·비영리 용도입니다.
2. 지도 창의 [설정]에 키를 입력하고 [저장]합니다. [키 삭제]로 지울 수 있습니다.

키는 `%APPDATA%\getIP\getip.db`에 **평문으로** 저장되며 소스 코드·git에는 들어가지 않습니다. 환경 변수 `GETIP_CARTO_KEY`가 있으면 저장된 키보다 우선합니다(개발용, 이때는 화면에서 수정 불가).

## 사용법

### 지도 창

1. 위쪽 입력 칸에 도메인·URL·IP를 넣고 [조회]를 누릅니다. [내 IP]는 내 공인 IP를 조회합니다.
2. 상세 패널에 추정 위치, 신뢰도, 근거 목록이 나옵니다.
3. **[접속 측정]** — 대상 서버에 직접 접속(TCP 443, ping, 80번 포트 HTTP 요청)해 지연과 CDN 거점을 확인하고 추정을 갱신합니다. 지도에 반경 원 두 개가 그려집니다.
   - 물리적 상한: 왕복 1ms당 100km (광섬유 속 빛의 속도). 대상은 이 원 밖에 있을 수 없습니다.
   - 현실 추정: 왕복 1ms당 65km (실측 기반). 대상은 대개 이 원 안에 있습니다.
4. **[경로 추적]** — `tracert`로 거치는 라우터를 홉마다 지도에 잇습니다. [추적 중지]로 멈추면 그때까지의 홉이 기록에 남습니다.
5. **[기록]** 탭 — 지난 조회를 다시 엽니다. `×`로 한 건, [전체 삭제]로 모두 지웁니다.
6. **[프로그램 연결]** 탭 — 이 PC의 프로그램별 TCP 연결과 상대 위치. [새로고침]으로 다시 모으고, [자동]을 켜면 탭을 연 동안 5초마다 새로 고칩니다.
7. **내 위치** — [내 IP] 화면의 [지도에서 내 위치 지정]을 누르고 지도를 클릭합니다. 반경 원의 중심이 이 위치가 됩니다. [자동 위치로 되돌리기]로 해제합니다.

### 콘솔 도구 (`ip_lookup.exe`)

| 입력 | 동작 |
|---|---|
| 도메인·URL·IP | 조회 (IP가 여러 개면 고르기) |
| `m` | 내 공인 IP 조회 |
| `l` | 마지막 조회 대상 접속 측정 (지연 + CDN 거점) |
| `t` | 경로 추적 |
| `h` | 조회 기록 보기 |
| `c` | 이 PC의 프로그램별 연결 보기 |
| `q` | 종료 |

## 결과 읽는 법

**신뢰도**는 추정 위치를 얼마나 믿을 수 있는지입니다: 높음 / 보통 / 낮음 / 모름.

| 상황 | 판단 |
|---|---|
| CDN 거점을 응답 헤더나 역방향 DNS로 확인 | 그 거점 도시, 신뢰도 높음. 원본 서버 위치가 아니라 **내가 접속한 거점**입니다 |
| CDN·애니캐스트인데 거점을 모름 | DB 위치는 버림(본사 주소이거나 의미 없음). 경로 추적의 마지막 홉이 있으면 보통, 없으면 반경 원만(낮음). [접속 측정]을 누르라는 안내가 나옵니다 |
| 일반 IP, DB 위치가 반경 안 | DB 위치 채택. 지연과 거리가 잘 맞으면 높음, 아니면 보통 |
| 일반 IP, DB 위치가 물리적 상한 밖 | DB 위치를 의심으로 표시하고 위와 같은 방식으로 대체 (애니캐스트 의심) |
| 측정 전 일반 IP | DB 위치를 쓰되 "지연으로 검증하지 않음"으로 표시, 신뢰도 보통 |

근거 목록의 표시: `[채택]` 추정에 쓴 근거, `[검증]` 확인용으로 쓴 근거, `[제외]` 버린 근거, `[참고]` 판단 정보.

## 개인정보와 주의

- **위치 조회는 [ip-api.com](https://ip-api.com) 무료판을 씁니다.** 평문 HTTP이고 비상업 용도 전용이며 분당 45회로 제한됩니다. 조회한 IP뿐 아니라 경로 추적의 홉 IP, 프로그램 연결의 상대 IP도 ip-api에 전달됩니다.
- **[접속 측정]과 [경로 추적]은 대상에 직접 패킷을 보냅니다.** 대상 서버 로그에 내 IP가 남을 수 있습니다. [조회]만 하면 대상에 접속하지 않습니다.
- 지도 타일은 CARTO 서버에서 받으므로 보고 있는 지역이 CARTO에 전달됩니다.
- 기록·설정·키는 이 PC의 `%APPDATA%\getIP\getip.db`에만 저장됩니다. 창 모드의 오류는 같은 폴더의 `desktop.log`에 남습니다. 모두 지우려면 앱을 닫고 이 폴더를 삭제하세요.
- 앱 내부 서버는 `127.0.0.1`에만 열리고, 실행마다 바뀌는 토큰이 없는 요청과 다른 사이트에서 온 요청은 거부합니다.

## 빌드와 테스트

```powershell
.venv\Scripts\python -m pytest
```

```powershell
.venv\Scripts\pyinstaller getip.spec --noconfirm
```

빌드하면 `dist\getIP.exe`(약 17MB)와 `dist\ip_lookup.exe`(약 9MB)가 만들어집니다. 두 파일 모두 파이썬 없이 실행됩니다.

| 도구 | 용도 |
|---|---|
| `tools\make_icon.py` | 앱 아이콘 `assets\getip.ico` 다시 그리기 |
| `tools\update_airports.py` | CDN 거점 코드 → 도시·좌표 표(`getip\cdn\data\airports.csv`) 갱신 |
| `tools\install_shortcut.ps1` | 시작 메뉴 바로가기 만들기·지우기 |

## 구조

```
getip_app.py        지도 창 진입점 (exe용)
ip_lookup.py        콘솔 도구 진입점
getip/
  desktop.py        로컬 서버 + pywebview 창 (WebView2 없으면 브라우저)
  web/              FastAPI 로컬 API와 화면(static: Leaflet, JS, CSS)
  cli/              콘솔 화면
  services/         조회·측정·연결 서비스
  geo/ net/ probe/  위치 공급자, 입력 검증·DNS, 지연·경로 측정
  cdn/ estimate/    CDN 판별·거점 확인, 위치 추정
  storage/          SQLite 기록·설정
tests/              pytest
```

## 라이선스와 출처

- 이 프로젝트: [MIT](LICENSE)
- [Leaflet](https://leafletjs.com) 1.9.4 — BSD-2-Clause (`getip/web/static/leaflet/LICENSE`)
- 지도 데이터 © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, 지도 타일 © [CARTO](https://carto.com/attributions)
- 위치 정보: [ip-api.com](https://ip-api.com)
- 공항 좌표: [OurAirports](https://ourairports.com/data/) (퍼블릭 도메인)
- exe에는 FastAPI, uvicorn, pywebview, pythonnet, psutil, requests 등이 들어 있으며 각 라이브러리의 라이선스를 따릅니다.
