# build_ccs_all.ps1 -- Build all 4 TMS320C6416 DSK firmware modes (Release -o3) using TI cl6x v7.4.18
param(
    [int]$DefaultL = 64
)

$ErrorActionPreference = "Stop"
$root    = Split-Path -Parent $PSScriptRoot
$cl6x    = "C:\ti\ccsv6\tools\compiler\c6000_7.4.18\bin\cl6x.exe"
$cg_inc  = "C:\ti\ccsv6\tools\compiler\c6000_7.4.18\include"
$cg_lib  = "C:\ti\ccsv6\tools\compiler\c6000_7.4.18\lib"
$brd_inc = "C:\Users\USER\workspace_v6_2\workspace_v6_2\board\include"
$brd_lib = "C:\Users\USER\workspace_v6_2\workspace_v6_2\board\lib"
$proj    = Join-Path $root "ccs_project\DSP_Kelompok_B_DSK6416"
$out_dir = Join-Path $root "ccs_project\build_release"

# Keep CCS project synced with c_src/
Copy-Item (Join-Path $root "c_src\q15.h"),
          (Join-Path $root "c_src\nlms.h"),
          (Join-Path $root "c_src\nlms_plain.c"),
          (Join-Path $root "c_src\nlms_intr.c") $proj -Force

$modes = @(
    @{Name="mode1_talkthrough"; Val=1},
    @{Name="mode2_qlive";       Val=2},
    @{Name="mode3_benchmark";   Val=3},
    @{Name="mode4_qdig";        Val=4}
)

foreach ($m in $modes) {
    $mdir = Join-Path $out_dir $m.Name
    New-Item -ItemType Directory -Force -Path $mdir | Out-Null
    Write-Host "=== Building $($m.Name) (APP_MODE=$($m.Val), DEFAULT_L=$DefaultL) ==="
    $defMode = "-DAPP_MODE=" + $m.Val
    $defL    = "-DDEFAULT_L=" + $DefaultL
    & $cl6x -mv6400 "--abi=coffabi" -o3 -Dc6416 -DCHIP_6416 $defMode $defL `
        "--include_path=$cg_inc" "--include_path=$brd_inc" "--include_path=$proj" `
        "--obj_directory=$mdir" `
        "$proj\nlms_plain.c" "$proj\nlms_intr.c" "$proj\dsk_audio.c" "$proj\main_dsk6416.c" `
        -z "--reread_libs" "--stack_size=0x1000" "--heap_size=0x1000" `
        "-i$cg_lib" "-i$brd_lib" `
        "-ldsk6416bsl.lib" "-lcsl6416.lib" "-llibc.a" `
        "$proj\C6416_nlms.cmd" `
        "-m$mdir\$($m.Name).map" "-o$mdir\$($m.Name).out"
    if ($LASTEXITCODE -ne 0) { throw "Build failed for $($m.Name)" }
}
Write-Host "All 4 DSK6416 Release (-o3) images built successfully in $out_dir"
