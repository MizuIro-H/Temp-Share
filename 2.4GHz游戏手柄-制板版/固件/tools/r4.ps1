[CmdletBinding()]
param(
    [ValidateSet('build', 'flash', 'probes')]
    [string]$Action = 'build',
    [ValidateSet('gamepad', 'receiver')]
    [string]$Board = 'gamepad',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$root = Split-Path $PSScriptRoot -Parent

if ($Action -eq 'build') {
    $gccDir = Join-Path $env:USERPROFILE 'Applications/Arm-GNU-Toolchain/bin'
    $makeDir = Join-Path $env:USERPROFILE 'Applications/mingw64/bin'
    $gcc = Join-Path $gccDir 'arm-none-eabi-gcc.exe'
    $command = Join-Path $makeDir 'mingw32-make.exe'
    $gitRoot = Join-Path $env:ProgramFiles 'Git'
    $gitBin = Join-Path $gitRoot 'bin'
    $gitUsrBin = Join-Path $gitRoot 'usr/bin'
    $bash = Join-Path $gitBin 'bash.exe'
    $mkdir = Join-Path $gitUsrBin 'mkdir.exe'
    $rm = Join-Path $gitUsrBin 'rm.exe'
    foreach ($tool in @($gcc, $command, $bash, $mkdir, $rm)) {
        if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) {
            throw "Required build tool not found: $tool"
        }
    }
    # VS Code starts with Windows PATH; Make can launch coreutils directly,
    # bypassing SHELL even when Git Bash was explicitly selected.
    $env:PATH = "$gccDir;$makeDir;$gitUsrBin;$gitBin;$env:PATH"
    $commandArgs = @('-C', (Join-Path $root $Board), '-B', "SHELL=$bash")
    Write-Output "GCC: $gcc"
} else {
    # Resolve the bundled CLI dynamically so extension updates do not break tasks.
    $extensions = Join-Path $env:USERPROFILE '.vscode/extensions'
    $command = Get-ChildItem -LiteralPath $extensions -Directory -Filter 'arm.vscode-cmsis-debugger-*' |
        Sort-Object LastWriteTime -Descending |
        ForEach-Object { Join-Path $_.FullName 'tools/pyocd/pyocd.exe' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    if (-not $command) {
        throw 'Bundled pyOCD not found. Install Arm CMSIS Debugger in Windows VS Code.'
    }
    if ($Action -eq 'probes') {
        $commandArgs = @('list', '--no-config', '--probes')
    } else {
        # Reuse the vendor pack cached by Arm tools, without a global index download.
        $packCache = Join-Path $env:LOCALAPPDATA 'Arm/Packs/.Download'
        $pack = Get-ChildItem -LiteralPath $packCache -Filter 'Keil.STM32F1xx_DFP.*.pack' -File |
            Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $pack) {
            throw 'Keil STM32F1xx_DFP .pack archive not found in the Arm pack cache.'
        }
        $hex = Join-Path $root "$Board/build/r4_$Board.hex"
        if (-not (Test-Path -LiteralPath $hex -PathType Leaf)) {
            throw "Firmware not found; build $Board first: $hex"
        }
        $commandArgs = @('flash', '--no-config', '--no-wait', '--target', 'stm32f103c8',
            '--pack', $pack.FullName, '--frequency', '1000000', '--connect', 'halt',
            '--erase', 'sector', '-O', 'auto_unlock=false', $hex)
    }
}

if ($DryRun) {
    [pscustomobject]@{ executable = $command; arguments = $commandArgs } |
        ConvertTo-Json -Compress
    exit 0
}
& $command @commandArgs
exit $LASTEXITCODE
