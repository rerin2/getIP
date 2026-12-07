# -*- mode: python ; coding: utf-8 -*-
# getIP 배포 빌드 설정 (6단계). 한 번 빌드로 실행 파일 두 개를 만든다.
#   dist\getIP.exe      지도 창 (콘솔 없음)  ← 진입점 getip_app.py
#   dist\ip_lookup.exe  대화형 CLI (콘솔)    ← 진입점 ip_lookup.py
# 빌드: .venv\Scripts\pyinstaller getip.spec --noconfirm
# 둘 다 한 파일(onefile): 파일 하나만 복사하면 되게. 실행마다 임시 폴더에 풀어 폴더 방식보다 약 0.6초 늦게 뜬다(실측 1.8초 / 1.2초).

ICON = 'assets/getip.ico'  # exe·바로가기·작업표시줄 아이콘 (pywebview 창도 exe 아이콘을 씀)
CDN_DATA = ('getip/cdn/data', 'getip/cdn/data')  # CDN 거점 코드 → 좌표 표 (cdn/airports.py가 패키지 옆 data/를 읽음)


def onefile(analysis, name, console):
    """분석 결과 하나를 한 파일 exe로 묶는다."""
    pyz = PYZ(analysis.pure)  # 파이썬 모듈 묶음
    return EXE(
        pyz,
        analysis.scripts,
        analysis.binaries,  # 라이브러리를 exe 안에 넣음 (onefile)
        analysis.datas,  # 데이터 파일도 exe 안에
        [],
        name=name,  # 출력 파일 이름
        icon=ICON,  # 아이콘
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,  # UPX 압축은 백신 오탐을 늘리고 시작을 늦춰 끔
        runtime_tmpdir=None,  # 기본 임시 폴더(%TEMP%\_MEI…)에 풀었다가 종료 시 지움
        console=console,  # 콘솔 창 여부
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )


gui = Analysis(
    ['getip_app.py'],  # 창 모드 진입점 (출력 대체 후 getip.desktop 실행)
    datas=[('getip/web/static', 'getip/web/static'), CDN_DATA],  # 화면 파일 + 거점 표
    hiddenimports=[],  # uvicorn·webview·clr은 pyinstaller-hooks-contrib 훅이 처리
    excludes=['pytest'],  # 테스트 도구는 넣지 않음
    noarchive=False,
    optimize=0,
)
cli = Analysis(
    ['ip_lookup.py'],  # 대화형 CLI 진입점 (기존 실행 방식 유지)
    datas=[CDN_DATA],  # 거점 표만 (화면 파일은 필요 없음)
    hiddenimports=[],
    excludes=['pytest', 'webview', 'fastapi', 'uvicorn'],  # CLI는 창·웹 서버를 쓰지 않음 (용량 절약)
    noarchive=False,
    optimize=0,
)

gui_exe = onefile(gui, 'getIP', console=False)  # 지도 창
cli_exe = onefile(cli, 'ip_lookup', console=True)  # 콘솔 CLI
