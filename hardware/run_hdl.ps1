param(
    [switch]$Synthesis,
    [string]$Iverilog = '',
    [string]$Vvp = '',
    [string]$Yosys = '',
    [string]$IvlLib = ''
)
$ErrorActionPreference = 'Stop'
function Resolve-Tool([string]$explicit, [string]$name, [string]$fallback) {
    if ($explicit) { return $explicit }
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found) { return $found.Source }
    if (Test-Path $fallback) { return (Resolve-Path $fallback).Path }
    throw "Cannot find $name; install it on PATH or specify its path."
}
$ivl = Resolve-Tool $Iverilog 'iverilog' '.work-tools/Library/bin/iverilog.exe'
$vvpTool = Resolve-Tool $Vvp 'vvp' '.work-tools/Library/bin/vvp.exe'
$ivlArgs = @()
if ($IvlLib) { $ivlArgs = @('-B', $IvlLib) }
elseif (-not $Iverilog -and $ivl -like '*work-tools*' -and (Test-Path '.work-tools/Library/lib/ivl')) {
    $ivlArgs = @('-B', (Resolve-Path '.work-tools/Library/lib/ivl').Path)
}
New-Item -ItemType Directory -Force hardware/out | Out-Null
& $ivl @ivlArgs -g2012 -s tb_bridge -o hardware/out/tb_bridge.vvp hardware/acia_bridge.v hardware/tb_bridge.v
if ($LASTEXITCODE -ne 0) { throw 'RTL compilation failed' }
& $vvpTool hardware/out/tb_bridge.vvp
if ($LASTEXITCODE -ne 0) { throw 'RTL simulation failed' }
if ($Synthesis) {
    $yosysTool = $Yosys
    if (-not $yosysTool) {
        $found = Get-Command yosys -ErrorAction SilentlyContinue
        if ($found) { $yosysTool = $found.Source }
    }
    if (-not $yosysTool) {
        if (-not (Test-Path '.work-tools/yosys-unpacked')) { throw 'Cannot find yosys or the local YoWASP fallback.' }
        $env:PYTHONPATH = (Resolve-Path '.work-tools/yosys-unpacked').Path
        $env:YOWASP_CACHE_DIR = Join-Path (Get-Location).Path '.work-tools/yosys-cache'
    }
    foreach ($mode in 0,1) {
        if ($yosysTool) {
            $script = "read_verilog hardware/acia_bridge.v; chparam -set FAST_CPU $mode acia_bridge; synth -top acia_bridge -noabc; check -assert; write_verilog -noattr hardware/out/gate_$mode.v"
            & $yosysTool -p $script
        } else {
            & python hardware/synth.py $mode
        }
        if ($LASTEXITCODE -ne 0) { throw "Synthesis $mode failed" }
        & $ivl @ivlArgs -g2012 -DGATE_LEVEL "-DFAST_MODE=$mode" -s tb_bridge -o "hardware/out/gate_$mode.vvp" "hardware/out/gate_$mode.v" hardware/tb_bridge.v
        if ($LASTEXITCODE -ne 0) { throw "Gate compilation $mode failed" }
        & $vvpTool "hardware/out/gate_$mode.vvp"
        if ($LASTEXITCODE -ne 0) { throw "Gate simulation $mode failed" }
    }
}
