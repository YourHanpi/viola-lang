# 280轮：Windows全量（重新生成 + 移出os_walk_deep + 2路并行分片26片）。
$env:PYTHONHASHSEED = "0"
$env:PYTHONIOENCODING = "utf-8"
$env:VIOLA_CC = "C:/Users/muche/AppData/Local/Microsoft/WinGet/Packages/zig.zig_Microsoft.Winget.Source_8wekyb3d8bbwe/zig-x86_64-windows-0.17.1/zig.exe cc"
$env:VIOLA_ZIG_SHARED_CACHE = "1"
Set-Location C:\Users\muche\PycharmProjects\viola\violac\whole_test
$py = "C:\Users\muche\PycharmProjects\viola\.venv\Scripts\python.exe"

& $py generate_test.py 8 *> "$env:TEMP\gen280.log"
Write-Output "GEN=$LASTEXITCODE"
New-Item -ItemType Directory -Force os_walk_deep_win_backup | Out-Null
Get-ChildItem template_projects -Directory | Where-Object Name -like 'os_walk_deep_*' |
    ForEach-Object { Move-Item $_.FullName os_walk_deep_win_backup\ -Force }
Write-Output "PROJECTS=$((Get-ChildItem template_projects -Directory).Count)"

$a = Start-Job -ScriptBlock {
    $env:PYTHONHASHSEED = "0"; $env:PYTHONIOENCODING = "utf-8"
    $env:VIOLA_CC = "C:/Users/muche/AppData/Local/Microsoft/WinGet/Packages/zig.zig_Microsoft.Winget.Source_8wekyb3d8bbwe/zig-x86_64-windows-0.17.1/zig.exe cc"
    $env:VIOLA_ZIG_SHARED_CACHE = "1"
    Set-Location C:\Users\muche\PycharmProjects\viola\violac\whole_test
    $py = "C:\Users\muche\PycharmProjects\viola\.venv\Scripts\python.exe"
    foreach ($s in @(0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360)) {
        & $py run_full_test.py $s ($s + 30) *> ("C:\Users\muche\AppData\Local\Temp\opencode\w280a$s.log")
        Write-Output "shard a$s exit=$LASTEXITCODE"
    }
}
$b = Start-Job -ScriptBlock {
    $env:PYTHONHASHSEED = "0"; $env:PYTHONIOENCODING = "utf-8"
    $env:VIOLA_CC = "C:/Users/muche/AppData/Local/Microsoft/WinGet/Packages/zig.zig_Microsoft.Winget.Source_8wekyb3d8bbwe/zig-x86_64-windows-0.17.1/zig.exe cc"
    $env:VIOLA_ZIG_SHARED_CACHE = "1"
    Set-Location C:\Users\muche\PycharmProjects\viola\violac\whole_test
    $py = "C:\Users\muche\PycharmProjects\viola\.venv\Scripts\python.exe"
    foreach ($s in @(390, 420, 450, 480, 510, 540, 570, 600, 630, 660, 690, 720, 750)) {
        & $py run_full_test.py $s ($s + 30) *> ("C:\Users\muche\AppData\Local\Temp\opencode\w280b$s.log")
        Write-Output "shard b$s exit=$LASTEXITCODE"
    }
}
Wait-Job $a, $b | Out-Null
Receive-Job $a
Receive-Job $b
Remove-Job $a, $b
Write-Output "WIN280-SHARDS-DONE"
