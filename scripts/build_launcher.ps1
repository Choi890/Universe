$ErrorActionPreference = "Stop"
$ProjectPath = Split-Path -Parent $PSScriptRoot
$Compiler = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path -LiteralPath $Compiler)) {
    throw "The .NET Framework 4.x C# compiler is required."
}
$Output = Join-Path $ProjectPath "Universe.exe"
$Source = Join-Path $PSScriptRoot "UniverseLauncher.cs"
& $Compiler /nologo /target:winexe /platform:x64 /optimize+ /reference:System.Windows.Forms.dll "/out:$Output" $Source
if ($LASTEXITCODE -ne 0) {
    throw "The Windows launcher failed to build."
}
Write-Output $Output
