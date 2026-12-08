# 278轮Windows/zig全量分片跑板（2路并行；每片30工程、单片超时7200秒）。
# 用法：powershell -File run_shards_win.ps1
# zig用完整路径（winget安装、不在PATH）；共享zig缓存按277.txt口径。
$ErrorActionPreference = "Continue"
$env:PYTHONHASHSEED = "0"
$env:PYTHONIOENCODING = "utf-8"
$env:VIOLA_CC = "C:/Users/muche/AppData/Local/Microsoft/WinGet/Packages/zig.zig_Microsoft.Winget.Source_8wekyb3d8bbwe/zig-x86_64-windows-0.17.1/zig.exe cc"
$env:VIOLA_ZIG_SHARED_CACHE = "1"
Set-Location C:\Users\muche\PycharmProjects\viola\violac\whole_test
$py = "C:\Users\muche\PycharmProjects\viola\.venv\Scripts\python.exe"

function Run-Shard([int]$start, [int]$end, [string]$tag) {
    & $py run_full_test.py $start $end *> ("C:\Users\muche\AppData\Local\Temp\opencode\winsh_$tag.log")
    Write-Output "shard $tag exit=$LASTEXITCODE"
}

$a = Start-Job -ScriptBlock {
    $env:PYTHONHASHSEED = "0"; $env:PYTHONIOENCODING = "utf-8"
    $env:VIOLA_CC = "C:/Users/muche/AppData/Local/Microsoft/WinGet/Packages/zig.zig_Microsoft.Winget.Source_8wekyb3d8bbwe/zig-x86_64-windows-0.17.1/zig.exe cc"
    $env:VIOLA_ZIG_SHARED_CACHE = "1"
    Set-Location C:\Users\muche\PycharmProjects\viola\violac\whole_test
    $py = "C:\Users\muche\PycharmProjects\viola\.venv\Scripts\python.exe"
    foreach ($s in @(0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330, 360)) {
        & $py run_full_test.py $s ($s + 30) *> ("C:\Users\muche\AppData\Local\Temp\opencode\winsh_a$s.log")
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
        & $py run_full_test.py $s ($s + 30) *> ("C:\Users\muche\AppData\Local\Temp\opencode\winsh_b$s.log")
        Write-Output "shard b$s exit=$LASTEXITCODE"
    }
}
Wait-Job $a, $b | Out-Null
Receive-Job $a
Receive-Job $b
Remove-Job $a, $b
Write-Output "ALL-WIN-SHARDS-DONE"
