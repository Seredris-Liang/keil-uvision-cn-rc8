# Build with the C# compiler included in .NET Framework 4 on Windows.
[CmdletBinding()]
param([string]$OutputDirectory = (Join-Path $PSScriptRoot 'bin'))

$ErrorActionPreference = 'Stop'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler -PathType Leaf)) {
    throw "Missing .NET Framework 4 C# compiler at $compiler"
}

$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$out = Join-Path (Get-Item -LiteralPath $OutputDirectory).FullName 'UV4_ZH.exe'
$source = Join-Path $PSScriptRoot 'UV4_ZH_Launcher.cs'
& $compiler /nologo /codepage:65001 /target:winexe /optimize+ /warnaserror+ /reference:System.Windows.Forms.dll "/out:$out" $source
if ($LASTEXITCODE -ne 0) { throw "Launcher build failed ($LASTEXITCODE)" }
Write-Output $out
