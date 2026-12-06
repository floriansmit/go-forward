# Build a relocatable Windows x64 folder. Requires uv and the Windows .NET Framework compiler.
param([string]$Destination = (Join-Path $PSScriptRoot "../dist/Badlands-Studio"))
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (Test-Path -LiteralPath $Destination) { throw "Choose a new destination to avoid overwriting an existing build." }
$out = (New-Item -ItemType Directory -Path $Destination).FullName
$base = (uv python find --system --managed-python 3.12)
if ($LASTEXITCODE) { throw "Install the managed interpreter with uv python install 3.12 first." }
$runtime = Join-Path $out "runtime"
& robocopy (Split-Path $base) $runtime /E /XD site-packages __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "Failed to copy Python runtime." }
& uv pip install --python "$runtime/python.exe" --target "$runtime/Lib/site-packages" --link-mode copy -r "$PSScriptRoot/badlands-windows-requirements.txt"
if ($LASTEXITCODE) { throw "Dependency installation failed." }
foreach ($subdir in @("dashboard","scripts","standalone")) {
    New-Item -ItemType Directory "$out/$subdir" | Out-Null
}
Copy-Item "$root/dashboard/badlands*" "$out/dashboard"
Copy-Item "$root/dashboard/data" "$out/dashboard/data" -Recurse
Copy-Item "$root/scripts/*badlands*.py" "$out/scripts"
foreach ($file in @("grdecl_utils.py","grdecl_mesh.py","append_best_fit_tmap_to_grdecls.py","depth_preprocessing.py")) {
    Copy-Item "$root/scripts/$file" "$out/scripts"
}
Copy-Item "$root/standalone/badlands*.py" "$out/standalone"
Copy-Item "$root/LICENSE","$root/THIRD_PARTY_NOTICES.md" $out
$csc = Join-Path $env:WINDIR "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
& $csc /nologo /target:winexe "/out:$out/Badlands Studio.exe" (Join-Path $PSScriptRoot "BadlandsStudio.cs")
if ($LASTEXITCODE) { throw "Launcher compilation failed." }
Copy-Item (Join-Path $PSScriptRoot "Badlands Studio.cmd") $out
Copy-Item (Join-Path $root "docs/developer/badlands-studio.md") (Join-Path $out "README.md")
