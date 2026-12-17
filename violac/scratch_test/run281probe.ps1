# 281 probe runner: compile and run one probe dir, print errors and run output.
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [string]$Entry = "main.vla"
)
$env:PYTHONIOENCODING = 'utf-8'
if (-not $env:VIOLA_CC) { $env:VIOLA_CC = 'zig cc' }
$dir = "violac/scratch_test/$Name"
$out = "$dir/out"
$log = "$dir/probe.log"
python violac/src/main.py run $dir "-i=$dir/$Entry" "-o=$out" -j=1 --clear-cache --clear-output --clear-log | Out-File -FilePath $log -Encoding utf8
$code = $LASTEXITCODE
$lines = Get-Content $log -Encoding UTF8
$errLines = @()
$inErr = $false
foreach ($l in $lines) {
    if ($l -match '\[ERROR\]|CompilerException|InternalCompilerException|Critical error|undefined reference|error:') { $inErr = $true; continue }
    if ($inErr) {
        if ($l -match '^\[(DEBUG|INFO)\]') { continue }
        $errLines += $l
        if ($errLines.Count -gt 14) { break }
    }
}
if ($errLines.Count -gt 0) {
    Write-Output "===== [$Name] FAILED (exit=$code) ====="
    $errLines | Select-Object -First 14 | ForEach-Object { Write-Output $_ }
} else {
    Write-Output "===== [$Name] OK (exit=$code) ====="
    $start = -1
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match 'output') { $start = $i } }
    if ($start -ge 0) {
        $end = [Math]::Min($start + 10, $lines.Count - 1)
        $lines[$start..$end] | ForEach-Object { Write-Output $_ }
    } else {
        Write-Output "(no output marker found)"
    }
}
