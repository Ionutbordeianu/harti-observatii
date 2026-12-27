# Copiaza pe E: copiile de siguranta din GitHub Actions si le verifica. NU sterge nimic, nici pe calculator, nici pe GitHub.
#   pornire: dublu clic pe porneste.cmd (sau: powershell -ExecutionPolicy Bypass -File arhiva_e.ps1 -NumaiInventar)
# Se uita numai in dosarul dat de -Dosar. Jetonul GitHub ramane in programul gh de pe acest calculator; nu se citeste si nu se scrie aici.
param([string]$Dosar = 'E:\NOWCAST_ARHIVA', [string]$Depozit = 'Ionutbordeianu/harti-observatii', [switch]$NumaiInventar, [string]$NumaiNume = '',
      [double]$Avertizare = 80e9, [double]$Curatare = 90e9, [double]$Limita = 100e9, [double]$Liber = 20e9)
$ErrorActionPreference = 'Stop'
# copii cu continut identic altei copii pastrate si capturi de ecran: nu se aduc
$Fara = 17835077627, 17917533330, 17918866233, 17919248985
$FaraNume = 'github-pages', 'meteograma-desktop-mobil', 'poze'
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Gb($x) { '{0:N2} GB' -f ($x / 1e9) }
function Disc { New-Object IO.DriveInfo ([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Dosar))) }
function Ocupat { $s = [double]0; Get-ChildItem -LiteralPath $Dosar -Recurse -File -Force | ForEach-Object { $s += $_.Length }; $s }      # cu tot cu fisierele .part
function Loc { [Math]::Max([double]0, [Math]::Min([double]($Limita - (Ocupat)), [double]((Disc).AvailableFreeSpace - $Liber))) }
function Sha($p) { (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash.ToLower() }
function Intern($p) {      # sumele din interiorul arhivei
    $z = [IO.Compression.ZipFile]::OpenRead($p)
    try {
        $e = $z.GetEntry('SHA256SUMS.txt'); if (-not $e) { return 'fara manifest intern' }
        $r = New-Object IO.StreamReader ($e.Open()); $t = $r.ReadToEnd(); $r.Close(); $n = 0; $h = [Security.Cryptography.SHA256]::Create()
        foreach ($l in ($t -split "`n")) {
            if ($l.Trim() -eq '') { continue }
            $v = $l.Substring(0, 64); $f = $l.Substring(64).Trim().TrimStart('*'); if ($f.StartsWith('./')) { $f = $f.Substring(2) }; $x = $z.GetEntry($f); if (-not $x) { return "lipseste $f" }
            $s = $x.Open(); $q = ([BitConverter]::ToString($h.ComputeHash($s)) -replace '-', '').ToLower(); $s.Close(); if ($q -ne $v) { return "nepotrivit $f" }; $n++
        }
        return "bun, $n fisiere"
    } finally { $z.Dispose() }
}

if (-not (Disc).IsReady) { Write-Host "Partitia pentru $Dosar nu este disponibila. Nu s-a facut nimic."; exit 2 }
if (-not (Test-Path -LiteralPath $Dosar)) { New-Item -ItemType Directory -Path $Dosar | Out-Null }
$inceput = Ocupat; Write-Host "Arhiva: $(Gb $inceput) ocupati; liber pe partitie: $(Gb (Disc).AvailableFreeSpace); mai pot scrie: $(Gb (Loc))"
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Write-Host 'Lipseste programul GitHub. Ruleaza:  winget install GitHub.cli   apoi:  gh auth login   si porneste din nou.'; exit 3 }
$L = @(); $k = 1
do {
    $j = (& gh api "repos/$Depozit/actions/artifacts?per_page=100&page=$k") -join "`n"; if ($LASTEXITCODE -ne 0) { Write-Host 'GitHub nu raspunde sau nu esti autentificat (gh auth login).'; exit 4 }
    $a = @(($j | ConvertFrom-Json).artifacts); $L += $a; $k++
} while ($a.Count -eq 100)
$L = @($L | Where-Object { -not $_.expired -and $FaraNume -notcontains $_.name -and $Fara -notcontains $_.id -and ($NumaiNume -eq '' -or $_.name -eq $NumaiNume) } | Sort-Object created_at)
$T = @(); $rau = 0
foreach ($a in $L) {
    $d = Join-Path $Dosar $a.name; $c = Join-Path $d ('{0}_{1}.zip' -f ([string]$a.created_at -replace '[^0-9]', '').Substring(0, 8), $a.id); $vrea = ([string]$a.digest) -replace '^sha256:', ''; $st = ''; $int = ''; $h = ''
    if (Test-Path -LiteralPath $c) { $h = Sha $c; $st = if ($h -eq $vrea) { 'bun' } else { 'NEPOTRIVIT: fisierul existent a ramas neatins' } }
    elseif ($NumaiInventar) { $st = 'lipseste' }
    elseif ((Loc) -lt $a.size_in_bytes) { $st = 'BLOCAT: ar depasi limita sau spatiul liber minim' }
    else {
        New-Item -ItemType Directory -Force -Path $d | Out-Null; $p = "$c.part"; $st = 'ESEC la descarcare'
        for ($i = 1; $i -le 3; $i++) {
            Write-Host "aduc $($a.name) $($a.id) $(Gb $a.size_in_bytes) (incercarea $i)"
            & cmd /c "gh api repos/$Depozit/actions/artifacts/$($a.id)/zip > `"$p`""
            if ((Test-Path -LiteralPath $p) -and (Get-Item -LiteralPath $p).Length -eq $a.size_in_bytes) { $h = Sha $p; if ($h -eq $vrea) { Move-Item -LiteralPath $p -Destination $c; $st = 'bun'; break } else { $st = 'NEPOTRIVIT dupa descarcare' } }
        }
    }
    if ($st -eq 'bun') { $int = Intern $c }
    if (($st -ne 'bun' -and $st -ne 'lipseste') -or $int -match '^(lipseste|nepotrivit)') { $rau++ }
    $T += [pscustomobject]@{ artefact = $a.id; rulare = $a.workflow_run.id; nume = $a.name; creat = $a.created_at; expira = $a.expires_at; octeti = $a.size_in_bytes; cale = $c; sha256_github = $vrea; sha256_local = $h; stare = $st; manifest_intern = $int }
}
$T | Export-Csv -LiteralPath (Join-Path $Dosar 'INVENTAR.csv') -NoTypeInformation -Encoding UTF8
$cunoscute = @($T | ForEach-Object { $_.cale }) + (Join-Path $Dosar 'INVENTAR.csv')
$alte = @(Get-ChildItem -LiteralPath $Dosar -Recurse -File -Force | Where-Object { $cunoscute -notcontains $_.FullName }); $acum = Ocupat
$nivel = if ((Loc) -le 0) { 'BLOCARE' } elseif ($acum -ge $Curatare) { 'CURATARE CONTROLATA' } elseif ($acum -ge $Avertizare) { 'AVERTIZARE' } else { 'normal' }
Write-Host ''; $T | Group-Object nume, stare | ForEach-Object { Write-Host ('{0,4}  {1}' -f $_.Count, $_.Name) }
Write-Host "Ocupat inainte: $(Gb $inceput); acum: $(Gb $acum); liber pe partitie: $(Gb (Disc).AvailableFreeSpace); nivel: $nivel"
Write-Host "Alte fisiere in dosar, neatinse: $($alte.Count). Tabelul: $(Join-Path $Dosar 'INVENTAR.csv')"
if ($rau) { Write-Host "ATENTIE: $rau copii nu sunt in regula. Nu se sterge nimic de pe GitHub."; exit 1 }
Write-Host 'Terminat.'
