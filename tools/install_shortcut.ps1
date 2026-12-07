# getIP 시작 메뉴 바로가기를 만들거나(기본) 지운다(-Remove).
# 선행: .venv\Scripts\pyinstaller getip.spec --noconfirm 로 dist\getIP.exe 빌드 (한 파일 exe)
# 실행: powershell -ExecutionPolicy Bypass -File tools\install_shortcut.ps1 [-Remove]
# 현재 사용자 시작 메뉴에만 만든다(관리자 권한 불필요).

param(
    [switch]$Remove  # 지정하면 바로가기 삭제
)

$ErrorActionPreference = 'Stop'  # 오류가 나면 바로 멈춤

$root = Split-Path -Parent $PSScriptRoot  # 저장소 폴더 (tools의 상위)
$exe = Join-Path $root 'dist\getIP.exe'  # 빌드된 GUI 실행 파일 (6단계부터 한 파일)
$programs = [Environment]::GetFolderPath('Programs')  # 현재 사용자 시작 메뉴\프로그램 폴더
$link = Join-Path $programs 'getIP.lnk'  # 만들 바로가기 경로

if ($Remove) {  # 삭제 모드
    if (Test-Path $link) {  # 있으면
        Remove-Item $link  # 바로가기 파일만 지움 (앱·기록은 그대로)
        Write-Output "삭제: $link"
    } else {
        Write-Output "바로가기가 없습니다: $link"
    }
    exit 0
}

if (-not (Test-Path $exe)) {  # 빌드 전이면
    Write-Error "실행 파일이 없습니다: $exe`n먼저 빌드하세요: .venv\Scripts\pyinstaller getip.spec --noconfirm"
}

$shell = New-Object -ComObject WScript.Shell  # Windows 바로가기 생성 도구
$shortcut = $shell.CreateShortcut($link)  # 바로가기 객체 (이미 있으면 덮어씀)
$shortcut.TargetPath = $exe  # 실행 대상
$shortcut.WorkingDirectory = Split-Path -Parent $exe  # 실행 폴더
$shortcut.IconLocation = "$exe,0"  # exe에 박힌 아이콘 사용
$shortcut.Description = 'IP 위치 조회 지도'  # 마우스를 올렸을 때 설명
$shortcut.Save()  # 저장
Write-Output "생성: $link"
