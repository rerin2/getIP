# -*- mode: python ; coding: utf-8 -*-
# getIP 데스크톱 창(GUI) 빌드 설정. 콘솔 CLI는 ip_lookup.spec이 따로 담당한다.
# 빌드: .venv\Scripts\pyinstaller getip.spec --noconfirm  → dist\getIP\getIP.exe
# 한 파일(onefile) 대신 폴더(onedir)로 묶는다: 실행할 때마다 임시 폴더에 풀지 않아 창이 빨리 뜬다.

a = Analysis(
    ['getip_app.py'],  # 창 모드 진입점 (출력 대체 후 getip.desktop 실행)
    pathex=[],
    binaries=[],
    datas=[('getip/web/static', 'getip/web/static'),  # 화면 파일 (app.py가 패키지 옆 static/을 읽음)
           ('getip/cdn/data', 'getip/cdn/data')],  # CDN 거점 코드 → 좌표 표 (cdn/airports.py가 패키지 옆 data/를 읽음)
    hiddenimports=[],  # uvicorn·webview·clr은 pyinstaller-hooks-contrib 훅이 처리
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['pytest'],  # 테스트 도구는 넣지 않음
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # 라이브러리는 아래 COLLECT가 폴더에 둠
    name='getIP',  # dist\getIP\getIP.exe
    icon='assets/getip.ico',  # exe·바로가기·작업표시줄 아이콘 (pywebview 창도 exe 아이콘을 씀)
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX 압축은 백신 오탐을 늘리고 시작을 늦춰 끔
    console=False,  # 콘솔 창 없이 실행
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='getIP',  # 출력 폴더 이름
)
