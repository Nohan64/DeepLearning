# Installe l'environnement d'entrainement READBACK sous Windows (GPU NVIDIA).
# Lance par windows\installer.bat. Ecrit un resume dans windows\setup.log.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Log = Join-Path $PSScriptRoot "setup.log"
"=== Installation READBACK $(Get-Date -Format s)" | Set-Content $Log -Encoding UTF8
function Log($msg) { Write-Host $msg -ForegroundColor Cyan; Add-Content $Log $msg -Encoding UTF8 }
function Fail($msg) { Write-Host $msg -ForegroundColor Red; Add-Content $Log "ECHEC: $msg" -Encoding UTF8; Read-Host "Appuie sur Entree pour fermer"; exit 1 }
$env:PYTHONUTF8 = "1"

# 1. Carte graphique et pilote NVIDIA
$DriverCuda = $null
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $smi = (& nvidia-smi) | Out-String
    $gpu = (& nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader) | Out-String
    Log "GPU: $($gpu.Trim())"
    if ($smi -match "CUDA Version:\s*(\d+)\.(\d+)") { $DriverCuda = [double]("$($Matches[1]).$($Matches[2])"); Log "CUDA max du pilote: $DriverCuda" }
} else {
    Fail "nvidia-smi introuvable : installe ou mets a jour le pilote NVIDIA (application NVIDIA), puis relance."
}

# 2. Python 3.12 (ou 3.11 / 3.13 deja installe), sinon installation par winget
$Py = $null
foreach ($v in @("3.12", "3.11", "3.13")) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $exe = (& py "-$v" -c "import sys; print(sys.executable)" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $exe) { $Py = $exe.Trim(); break }
    }
}
if (-not $Py) {
    Log "Python 3.12 absent : installation avec winget"
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail "winget introuvable : installe Python 3.12 depuis python.org puis relance." }
    & winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    foreach ($cand in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:ProgramFiles\Python312\python.exe")) {
        if (Test-Path $cand) { $Py = $cand; break }
    }
    if (-not $Py) { Fail "Python 3.12 installe mais introuvable : ferme cette fenetre et relance installer.bat." }
}
Log "Python: $Py"

# 3. Environnement virtuel du projet (.venv)
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $Py -m venv .venv }
$VPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VPy)) { Fail "creation de .venv impossible" }
& $VPy -m pip install --upgrade pip --quiet
Log "Environnement virtuel: $VPy"

# 4. PyTorch avec CUDA : la version la plus recente que le pilote accepte (RTX 50 : CUDA 12.8 minimum)
$cudaOk = $false
& $VPy -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" 2>$null
if ($LASTEXITCODE -eq 0) { $cudaOk = $true; Log "PyTorch CUDA deja installe" }
$Builds = @(@{tag="cu132"; v=13.2}, @{tag="cu130"; v=13.0}, @{tag="cu129"; v=12.9}, @{tag="cu128"; v=12.8})
foreach ($b in $Builds) {
    if ($cudaOk) { break }
    if ($DriverCuda -and $b.v -gt $DriverCuda) { continue }
    Log "Essai de PyTorch $($b.tag) (environ 3 Go a telecharger)"
    & $VPy -m pip install --upgrade torch --index-url "https://download.pytorch.org/whl/$($b.tag)"
    if ($LASTEXITCODE -ne 0) { Log "  $($b.tag) indisponible"; continue }
    & $VPy -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $cudaOk = $true; Log "  PyTorch $($b.tag) installe, GPU detecte" }
    else { Log "  $($b.tag) installe mais GPU non detecte, essai suivant"; & $VPy -m pip uninstall -y torch }
}
if (-not $cudaOk) { Fail "Aucun PyTorch CUDA ne fonctionne. Mets a jour le pilote NVIDIA (CUDA 12.8 minimum) puis relance." }

# 5. Bibliotheques du projet
& $VPy -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "pip install -r requirements.txt a echoue" }
Log "Bibliotheques du projet installees"

# 6. ffmpeg (lecture des enregistrements de telephone en m4a), facultatif
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue) -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    & winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
    Log "ffmpeg: installation tentee (visible apres redemarrage du terminal)"
}

# 7. Verifications : GPU vu par PyTorch, jeu de base, roberta-base telecharge
& $VPy -c "import torch, transformers, sklearn; print('torch', torch.__version__, '| cuda', torch.version.cuda, '| GPU', torch.cuda.get_device_name(0), '| transformers', transformers.__version__, '| sklearn', sklearn.__version__)" | Tee-Object -Variable info
Log "Verif: $info"
& $VPy src/get_base.py
if ($LASTEXITCODE -ne 0) { Fail "src/get_base.py a echoue" }
& $VPy -c "from transformers import AutoTokenizer, AutoModel; AutoTokenizer.from_pretrained('roberta-base'); AutoModel.from_pretrained('roberta-base'); print('roberta-base pret')"
if ($LASTEXITCODE -ne 0) { Fail "telechargement de roberta-base impossible" }
Log "roberta-base telecharge"
Log "TOUT EST PRET. Prochaine etape : double-clic sur windows\essai_rapide.bat"
Read-Host "Appuie sur Entree pour fermer"
