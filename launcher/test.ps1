# No Keil installation required. Only the executable built in this temporary directory runs.
$ErrorActionPreference = 'Stop'
$tempRoot = (Get-Item -LiteralPath ([IO.Path]::GetTempPath())).FullName
$work = Join-Path $tempRoot ("UV4 test " + [Guid]::NewGuid().ToString('N'))
$bin = Join-Path $work 'app folder'
$launcher = Join-Path $bin 'UV4_ZH.exe'
$fixture = Join-Path $bin 'UV4.exe'

function Test-LauncherExit([int]$Expected, [string]$CommandLine = '') {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $launcher
    $info.WorkingDirectory = $work
    $info.Arguments = $CommandLine
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardError = $true
    $child = [Diagnostics.Process]::Start($info)
    try {
        if (-not $child.WaitForExit(10000)) {
            $child.Kill()
            $child.WaitForExit()
            throw "Launcher timeout"
        }
        if ($child.ExitCode -ne $Expected) {
            throw "Expected $Expected, got $($child.ExitCode). $($child.StandardError.ReadToEnd())"
        }
        if ($Expected -in 2, 3 -and -not $child.StandardError.ReadToEnd()) {
            throw "Missing error message for exit code $Expected"
        }
    }
    finally { $child.Dispose() }
}

$null = New-Item -ItemType Directory -Path $work
try {
    & (Join-Path $PSScriptRoot 'build.ps1') -OutputDirectory $bin
    Test-LauncherExit 2
    [IO.File]::WriteAllText($fixture, 'invalid image')
    Test-LauncherExit 3

    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
    $source = Join-Path $PSScriptRoot 'TestDialog.cs'
    & $compiler /nologo /codepage:65001 /target:winexe /platform:x86 /warnaserror+ /reference:System.Windows.Forms.dll "/out:$fixture" $source
    if ($LASTEXITCODE -ne 0) { throw "Test fixture build failed" }
    Test-LauncherExit 40
    $project = ([char]0x4E2D).ToString() + ' demo.uvprojx'
    [IO.File]::WriteAllText((Join-Path $work $project), '')
    Test-LauncherExit 41 ('-b "' + $project + '" "" "a\\\"b" "c d\\"')
    Write-Output 'PASS: missing/invalid target, working directories, arguments, exit codes and dialog captions'
}
finally {
    $dir = Get-Item -LiteralPath $work -Force
    if ($dir.FullName -ne $work -or $dir.Name -notmatch '^UV4 test [a-f0-9]{32}$' -or
        ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Unexpected test directory: $($dir.FullName)"
    }
    Remove-Item -LiteralPath $dir.FullName -Recurse -Force
}
