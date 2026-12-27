# Copiaza pe E: copiile din GitHub Actions si le verifica. Nu are nicio comanda de stergere, nici pentru calculator, nici pentru GitHub.
#   porneste.cmd                          aduce ce lipseste
#   porneste.cmd -NumaiInventar           numai citeste si arata; nu scrie nimic
#   porneste.cmd -Restaurare              dupa aducere, probeaza restaurarea copiilor complete (cere Python 3.14 si git)
#   porneste.cmd -Suport2 F:\NOWCAST_2    dupa aducere, face si verifica al doilea exemplar, pe alt disc
# Cod de iesire: 0 bine; 1 ceva nu e in regula sau lipseste; 2 partitie sau parametri; 3 lipseste gh; 4 GitHub; 5 legatura in arhiva; 6 registru stricat; 7 alta pornire
# in curs; 8 nu este loc nici pentru registru.
[CmdletBinding()]
param([string]$Dosar = 'E:\NOWCAST_ARHIVA', [string]$Depozit = 'Ionutbordeianu/harti-observatii', [switch]$NumaiInventar, [string]$NumaiNume = '', [string]$Suport2 = '', [switch]$Restaurare,
      [double]$Avertizare = 80e9, [double]$Curatare = 90e9, [double]$Limita = 100e9, [double]$Liber = 20e9)
Set-StrictMode -Version 2; $ErrorActionPreference = 'Stop'
$MB = 1048576; $Metadate = 32 * $MB                 # rezerva pentru registru si tabel: transferurile nu au voie s-o foloseasca
$UTF8 = New-Object Text.UTF8Encoding $false
# continut dovedit identic (fisier cu fisier) cu exemplarul din dreapta: se sar NUMAI daca acela este deja aici, bun
$Dubluri = @{ '17835077627' = '17834372778'; '17917533330' = '17917617132'; '17918866233' = '17917617132'; '17919248985' = '17919474778'; '17844053709' = '17848242488'; '17845452254' = '17848242488'; '17848466970' = '17848242488' }
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
function Iesi($cod, $text) { Write-Host $text; exit $cod }
function Acum { [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ') }
function Gb($x) { '{0:N2} GB' -f ($x / 1e9) }
function Data($x) { if ($x -is [DateTime]) { $x.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') } else { [string]$x } }

# --- parametrii: se pot numai inaspri
if (-not ($Avertizare -gt 0 -and $Avertizare -lt $Curatare -and $Curatare -lt $Limita -and $Limita -le 100e9 -and $Liber -ge 20e9)) { Iesi 2 'Praguri nepermise: avertizare < curatare < limita <= 100 GB, iar spatiul liber minim este cel putin 20 GB.' }
if ($Depozit -notmatch '\A[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}\z') { Iesi 2 'Nume de depozit nepermis.' }
function Radacina([string]$d) {
    if ($d -notmatch '\A[A-Za-z]:\\[^\\]') { Iesi 2 "Dosarul trebuie sa fie pe o partitie locala, de forma E:\NUME: $d" }
    $f = [IO.Path]::GetFullPath($d).TrimEnd('\'); if ($f.Length -lt 4) { Iesi 2 'Nu se lucreaza direct in radacina partitiei.' }
    $u = New-Object IO.DriveInfo $f.Substring(0, 3); if (-not $u.IsReady) { Iesi 2 "Partitia $($f.Substring(0, 3)) nu este disponibila. Nu s-a facut nimic." }
    if ($u.DriveType -eq 'Network') { Iesi 2 'Partitia este de retea, nu locala.' }
    $p = $f; while ($p.Length -gt 3) { if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { Iesi 5 "Dosarul trece printr-o legatura (junction sau symlink): $p" }; $p = [IO.Path]::GetDirectoryName($p) }
    $f
}
$Dosar = Radacina $Dosar; $Unitate = New-Object IO.DriveInfo $Dosar.Substring(0, 3)
if ($Suport2) { $Suport2 = Radacina $Suport2; if ($Suport2.Substring(0, 1) -eq $Dosar.Substring(0, 1)) { Iesi 2 'Al doilea suport trebuie sa fie pe alta partitie.' } }

# --- o singura pornire pe partitie, in orice sesiune Windows
$Blocaj = New-Object Threading.Mutex $false, ("Global\NOWCAST_ARHIVA_" + $Dosar.Substring(0, 1).ToUpper())
try { $al_meu = $Blocaj.WaitOne(0) } catch [Threading.AbandonedMutexException] { $al_meu = $true }
if (-not $al_meu) { Iesi 7 'Programul este deja pornit pentru aceasta partitie. Nu s-a facut nimic.' }

# --- spatiul: masurat din nou inaintea fiecarei scrieri si in timpul transferului
function Fisiere($d) {      # nu trece prin legaturi: se opreste la prima
    if (-not (Test-Path -LiteralPath $d)) { return }
    foreach ($x in (New-Object IO.DirectoryInfo $d).GetFileSystemInfos()) {
        if ($x.Attributes -band [IO.FileAttributes]::ReparsePoint) { Iesi 5 "Legatura (junction sau symlink) in arhiva: $($x.FullName). Nu s-a scris nimic prin ea." }
        if ($x -is [IO.DirectoryInfo]) { Fisiere $x.FullName } else { $x }
    }
}
function Ocupat { $s = [double]0; foreach ($x in @(Fisiere $Dosar)) { $s += [Math]::Ceiling($x.Length / 4096) * 4096 }; $s }
function Loc { [Math]::Min([double]($Limita - (Ocupat)), [double]($Unitate.AvailableFreeSpace - $Liber)) }

# --- registrul: pastreaza si ce nu mai exista pe GitHub; se inlocuieste atomic, cu varianta dinainte alaturi
$Reg = Join-Path $Dosar 'REGISTRU.json'; $R = @{}
function Citeste-Registru {
    if (-not (Test-Path -LiteralPath $Reg)) {
        if (Test-Path -LiteralPath "$Reg.precedent") { Iesi 6 'Lipseste REGISTRU.json, dar exista varianta precedenta. Verifica-le; nu s-a scris nimic.' }; return }
    try {
        $j = [IO.File]::ReadAllText($Reg, $UTF8) | ConvertFrom-Json; if ($j.schema -ne 1) { throw 'schema' }
        foreach ($x in @($j.artefacte)) { if ($x.cheie -ne "$($x.depozit)|$($x.artefact)|$($x.sha256)" -or $x.sha256 -notmatch '\A[0-9a-f]{64}\z' -or $R.ContainsKey($x.cheie)) { throw 'rand nevalid' }; $R[$x.cheie] = $x }
        if (@($j.artefacte).Count -ne $j.numar) { throw 'numar diferit' }
    } catch { Iesi 6 "REGISTRU.json este stricat ($($_.Exception.Message)). A ramas neatins; varianta dinainte este REGISTRU.json.precedent." }
}
function Scrie-Atomic([string]$p, [string]$t) {
    $b = $UTF8.GetBytes($t); if ((Loc) -lt $b.Length + 8192) { Iesi 8 "Nu este loc pentru $([IO.Path]::GetFileName($p)) fara a depasi limita. Fisierul dinainte a ramas neatins." }
    $f = New-Object IO.FileStream "$p.nou", ([IO.FileMode]::Create), ([IO.FileAccess]::Write), ([IO.FileShare]::None); try { $f.Write($b, 0, $b.Length); $f.Flush($true) } finally { $f.Close() }
    if (Test-Path -LiteralPath $p) { [IO.File]::Replace("$p.nou", $p, "$p.precedent") } else { [IO.File]::Move("$p.nou", $p) }
}
function Salveaza { $a = @($R.Values | Sort-Object cheie); Scrie-Atomic $Reg (@{ schema = 1; scris = (Acum); numar = $a.Count; artefacte = $a } | ConvertTo-Json -Depth 8) }
function Schimba($x, $camp, $v) { if ([string]$x.$camp -ne [string]$v) { $x.istoric = @(@($x.istoric) + ("{0} {1}: {2} -> {3}" -f (Acum), $camp, $x.$camp, $v) | Select-Object -Last 40) ; $x.$camp = $v } }

# --- verificari
function Sha($p) { $h = [Security.Cryptography.SHA256]::Create(); $f = New-Object IO.FileStream $p, ([IO.FileMode]::Open), ([IO.FileAccess]::Read), ([IO.FileShare]::Read), $MB; try { ([BitConverter]::ToString($h.ComputeHash($f)) -replace '-', '').ToLower() } finally { $f.Close(); $h.Dispose() } }
function Manifest-Intern($p) {      # spune numai daca fisierele din arhiva sunt cele din manifestul ei; NU inseamna ca s-a probat restaurarea
    try { $z = [IO.Compression.ZipFile]::OpenRead($p) } catch { return 'arhiva nu se deschide' }
    try {
        $Ent = @{}; foreach ($e in $z.Entries) { if ($e.FullName.EndsWith('/')) { continue }; if ($Ent.ContainsKey($e.FullName)) { return "nume repetat in arhiva: $($e.FullName)" }; $Ent[$e.FullName] = $e }
        if (-not $Ent.ContainsKey('SHA256SUMS.txt')) { return 'fara manifest intern' }
        $r = New-Object IO.StreamReader $Ent['SHA256SUMS.txt'].Open(), $UTF8; $t = $r.ReadToEnd(); $r.Close(); $linii = @($t -split "`r?`n" | Where-Object { $_ -ne '' }); if ($linii.Count -eq 0) { return 'manifest gol' }
        $Vaz = @{}; $h = [Security.Cryptography.SHA256]::Create()
        foreach ($lin in $linii) {
            if ($lin -notmatch '\A([0-9a-fA-F]{64}) [ *](.+)\z') { return 'manifest cu linii nevalide' }; $s = $Matches[1].ToLower(); $n = $Matches[2]; if ($n.StartsWith('./')) { $n = $n.Substring(2) }
            if ($n -match '(\A|[\\/])\.\.([\\/]|\z)|\A[\\/]|:') { return "manifest cu cale nepermisa: $n" }; if ($Vaz.ContainsKey($n)) { return "manifest cu nume repetat: $n" }; if (-not $Ent.ContainsKey($n)) { return "incomplet: lipseste $n" }
            $f = $Ent[$n].Open(); try { $q = ([BitConverter]::ToString($h.ComputeHash($f)) -replace '-', '').ToLower() } catch { return "nu se citeste $n" } finally { $f.Close() }; if ($q -ne $s) { return "nepotrivit: $n" }; $Vaz[$n] = 1
        }
        foreach ($n in $Ent.Keys) { if ($n -ne 'SHA256SUMS.txt' -and -not $Vaz.ContainsKey($n)) { return "incomplet: $n nu este in manifest" } }
        return "componente bune: $($Vaz.Count)"
    } finally { $z.Dispose() }
}

# --- GitHub, numai citire, fara cmd.exe; jetonul ramane in gh
$Gh = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $Gh) { Iesi 3 'Lipseste programul GitHub. Ruleaza:  winget install GitHub.cli   apoi:  gh auth login   si porneste din nou.' }
function Porneste-Gh([string]$arg) {
    $i = New-Object Diagnostics.ProcessStartInfo; $i.FileName = $Gh.Path; $i.Arguments = $arg; $i.UseShellExecute = $false; $i.RedirectStandardOutput = $true; $i.StandardOutputEncoding = $UTF8; [Diagnostics.Process]::Start($i)
}
function Lista-GitHub {
    $L = @(); $k = 1
    do {
        $p = Porneste-Gh "api --method GET repos/$Depozit/actions/artifacts?per_page=100&page=$k"; $t = $p.StandardOutput.ReadToEnd(); $p.WaitForExit(); if ($p.ExitCode -ne 0) { Iesi 4 'GitHub nu raspunde sau nu esti autentificat (gh auth login). Nu s-a scris nimic.' }
        try { $a = @(($t | ConvertFrom-Json).artifacts) } catch { Iesi 4 'Raspuns GitHub nevalid. Nu s-a scris nimic.' }; $L += $a; $k++
    } while ($a.Count -eq 100)
    $L
}
# Aduce in .part. Reia cu Range de la ce exista; numele .part contine ID-ul si suma asteptata, iar rezultatul se accepta numai dupa SHA-256 pe tot fisierul.
function Descarca($x, [string]$part) {
    $tot = [int64]$x.octeti; $are = [int64]0; if (Test-Path -LiteralPath $part) { $are = (New-Object IO.FileInfo $part).Length }; if ($are -ge $tot) { $are = 0 }
    if ((Loc) - $Metadate -lt $tot - $are) { return 'BLOCAT: ar depasi limita sau spatiul liber minim' }
    $c = ''; if ($are) { $c = "-H ""Range: bytes=$are-"" " }
    $f = New-Object IO.FileStream $part, ([IO.FileMode]::OpenOrCreate), ([IO.FileAccess]::Write), ([IO.FileShare]::Read)
    try {
        $f.SetLength($are); $f.Position = $are; if ($are) { Write-Host "  reiau de la octetul $are" }
        $p = Porneste-Gh "api --method GET ${c}repos/$Depozit/actions/artifacts/$($x.artefact)/zip"; $s = $p.StandardOutput.BaseStream; $b = New-Object byte[] $MB; $n = $are; $verif = $n; $rau = ''
        while ($true) {
            $a = $s.BeginRead($b, 0, $b.Length, $null, $null); if (-not $a.AsyncWaitHandle.WaitOne(180000)) { $rau = 'conexiune blocata'; break }; $q = $s.EndRead($a); if ($q -eq 0) { break }
            if ($n + $q -gt $tot) { $rau = 'raspuns mai mare decat anuntat'; break }
            if ($n - $verif -ge 64 * $MB) { $verif = $n; if ($Unitate.AvailableFreeSpace - $Liber - $Metadate -lt $q -or (Ocupat) + $Metadate + $q -gt $Limita) { $rau = 'BLOCAT in timpul transferului: spatiul s-a micsorat'; break } }
            $f.Write($b, 0, $q); $n += $q
        }
        if ($rau) { try { $p.Kill() } catch { } }; $p.WaitForExit(); $f.Flush($true)
        if ($rau -eq 'raspuns mai mare decat anuntat') { $f.SetLength(0) }      # reluarea nu a fost respectata: data viitoare de la zero
        if ($rau) { return $rau }; if ($p.ExitCode -ne 0) { return 'intrerupt' }
        if ($n -ne $tot) { return 'incomplet' }
    } finally { $f.Close() }
    if ((Sha $part) -ne $x.sha256) { $f = New-Object IO.FileStream $part, ([IO.FileMode]::Truncate); $f.Close(); return 'NEPOTRIVIT dupa descarcare' }
    ''
}

# ===== lucrul propriu-zis
if (Test-Path -LiteralPath $Dosar) { $inceput = Ocupat } else { $inceput = [double]0 }
Write-Host "Arhiva: $(Gb $inceput) ocupati; liber pe partitie: $(Gb $Unitate.AvailableFreeSpace); mai pot scrie: $(Gb ([Math]::Max([double]0, (Loc) - $Metadate)))"
Citeste-Registru; $L = @(Lista-GitHub); $vazute = @{}
foreach ($a in $L) {
    if ($a.name -eq 'github-pages') { continue }      # pachetul de publicare: expira in 24 h si se reface din ramura gh-pages
    $s = ([string]$a.digest) -replace '\Asha256:', ''; if ([string]$a.id -notmatch '\A[0-9]{1,18}\z' -or $s -notmatch '\A[0-9a-f]{64}\z' -or [int64]$a.size_in_bytes -le 0) { Write-Host "Artefact cu identitate nevalida, sarit: $($a.id)"; continue }
    $k = "$Depozit|$($a.id)|$s"; $vazute[$k] = 1; $st = if ($a.expired) { 'expirat' } else { 'disponibil' }
    if (-not $R.ContainsKey($k)) {
        $n = [string]$a.name; if ($n -notmatch '\A[A-Za-z0-9_][A-Za-z0-9._-]{0,79}\z' -or $n.EndsWith('.') -or $n -match '\A(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|\z)') { $n = '_alt_nume' }
        $R[$k] = [pscustomobject]@{ cheie = $k; depozit = $Depozit; artefact = [string]$a.id; sha256 = $s; nume = [string]$a.name; rulare = [string]$a.workflow_run.id; octeti = [int64]$a.size_in_bytes; creat = (Data $a.created_at); expira = (Data $a.expires_at)
            cale = "$n\$((Data $a.created_at) -replace '[^0-9]', '' -replace '\A(.{8}).*', '$1')_$($a.id).zip"; github = $st; local = 'lipseste'; sha256_verificat_la = ''; manifest_intern = ''; restaurare = 'neprobata'; suport2 = ''; istoric = @("$(Acum) vazut prima data, github: $st") }
    } else { Schimba $R[$k] 'github' $st }
}
foreach ($x in @($R.Values)) {      # si ce nu mai este pe GitHub ramane in registru si se verifica local
    if ($x.depozit -eq $Depozit -and -not $vazute.ContainsKey($x.cheie)) { Schimba $x 'github' 'disparut' }
    if ($x.cale -notmatch '\A[A-Za-z0-9_][A-Za-z0-9._-]*\\[0-9]{0,8}_[0-9]+\.zip\z') { Iesi 6 "Registru cu cale nepermisa: $($x.cale)" }
    $c = Join-Path $Dosar $x.cale
    if (Test-Path -LiteralPath $c -PathType Leaf) { if ((Sha $c) -eq $x.sha256) { Schimba $x 'local' 'sha bun'; $x.sha256_verificat_la = Acum } else { Schimba $x 'local' 'NEPOTRIVIT' } }
    elseif ($x.local -ne 'lipseste') { Schimba $x 'local' 'DISPARUT' }
}
if (-not $NumaiInventar) {
    if ((Loc) -lt $Metadate) { Iesi 8 'Nu este loc nici pentru registru. Nu s-a scris nimic.' }
    if (-not (Test-Path -LiteralPath $Dosar)) { [void](New-Item -ItemType Directory -Path $Dosar) }; Salveaza
    $bun = { param($id) @($R.Values | Where-Object { $_.artefact -eq $id -and $_.local -eq 'sha bun' }).Count -gt 0 }
    # intai ce expira mai devreme; dublurile dovedite la urma, dupa exemplarul lor
    $deAdus = @($R.Values | Where-Object { $_.github -eq 'disponibil' -and @('lipseste', 'DISPARUT') -contains $_.local -and ($NumaiNume -eq '' -or $_.nume -eq $NumaiNume) } | Sort-Object @{ e = { $Dubluri.ContainsKey($_.artefact) } }, expira, artefact)
    foreach ($x in $deAdus) {
        if ($Dubluri.ContainsKey($x.artefact) -and (& $bun $Dubluri[$x.artefact])) { continue }
        $c = Join-Path $Dosar $x.cale; $d = [IO.Path]::GetDirectoryName($c); $part = "$c.$($x.sha256.Substring(0, 12)).part"; $m = ''
        if ((Loc) - $Metadate -lt 8192) { $m = 'BLOCAT: ar depasi limita sau spatiul liber minim' }
        else {
            if (-not (Test-Path -LiteralPath $d)) { [void](New-Item -ItemType Directory -Path $d) }
            for ($i = 1; $i -le 3; $i++) { Write-Host "aduc $($x.nume) $($x.artefact) $(Gb $x.octeti) (incercarea $i)"; $m = Descarca $x $part; if ($m -eq '' -or $m -like 'BLOCAT*') { break }; Write-Host "  $m" }
        }
        if ($m -eq '') { [IO.File]::Move($part, $c); Schimba $x 'local' 'sha bun'; $x.sha256_verificat_la = Acum } else { $x.istoric = @(@($x.istoric) + "$(Acum) $m" | Select-Object -Last 40); Write-Host "  $($x.nume) $($x.artefact): $m" }
        Salveaza
    }
}
foreach ($x in @($R.Values | Where-Object { $_.local -eq 'sha bun' -and $_.manifest_intern -eq '' })) { $x.manifest_intern = Manifest-Intern (Join-Path $Dosar $x.cale) }
if ($Restaurare -and -not $NumaiInventar) {
    foreach ($x in @($R.Values | Where-Object { $_.nume -eq 'copie_completa' -and $_.local -eq 'sha bun' -and $_.restaurare -notlike 'restaurata*' })) {
        Write-Host "probez restaurarea $($x.artefact)"; $o = @(& python (Join-Path $PSScriptRoot 'proba_restaurare.py') (Join-Path $Dosar $x.cale) $x.sha256); $cod = $LASTEXITCODE; $o | Write-Host
        Schimba $x 'restaurare' $(if ($cod -eq 0) { "restaurata, probata aici la $(Acum)" } else { 'ESUATA' })
    }
}
if ($Suport2 -and -not $NumaiInventar) {
    $u2 = New-Object IO.DriveInfo $Suport2.Substring(0, 3)
    foreach ($x in @($R.Values | Where-Object { $_.local -eq 'sha bun' })) {
        $c = Join-Path $Dosar $x.cale; $c2 = Join-Path $Suport2 $x.cale; [void](Radacina ([IO.Path]::GetDirectoryName($c2)))
        if (-not (Test-Path -LiteralPath $c2)) {
            if ($u2.AvailableFreeSpace -lt $x.octeti + 1e9) { Schimba $x 'suport2' 'fara loc'; continue }
            [void](New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($c2))); [IO.File]::Copy($c, "$c2.part", $true); if ((Sha "$c2.part") -eq $x.sha256) { [IO.File]::Move("$c2.part", $c2) }
        }
        Schimba $x 'suport2' $(if ((Test-Path -LiteralPath $c2) -and (Sha $c2) -eq $x.sha256) { "bun: $c2" } else { 'NEPOTRIVIT' })
    }
}
$T = @($R.Values | Sort-Object nume, creat); $rau = 0; $goluri = 0
foreach ($x in $T) {
    $sarit = $Dubluri.ContainsKey($x.artefact) -and (@($T | Where-Object { $_.artefact -eq $Dubluri[$x.artefact] -and $_.local -eq 'sha bun' }).Count -gt 0)
    if ($x.local -ne 'sha bun' -and -not $sarit) { if ($x.github -ne 'disponibil') { $goluri++; Write-Host "GOL: $($x.nume) $($x.artefact), $($x.github) pe GitHub, $($x.local) aici" } elseif ($NumaiNume -eq '' -or $x.nume -eq $NumaiNume -or $x.local -ne 'lipseste') { $rau++ } }
    elseif ($x.local -eq 'sha bun' -and $x.manifest_intern -notmatch '\A(componente bune|fara manifest)') { $rau++; Write-Host "$($x.nume) $($x.artefact): $($x.manifest_intern)" }
}
if (-not $NumaiInventar) {
    Salveaza; $q = { param($v) $v = [string]$v; if ($v -match '\A[=+@-]') { $v = "'" + $v }; '"' + $v.Replace('"', '""') + '"' }; $K = 'artefact', 'rulare', 'nume', 'creat', 'expira', 'octeti', 'sha256', 'cale', 'github', 'local', 'sha256_verificat_la', 'manifest_intern', 'restaurare', 'suport2'
    Scrie-Atomic (Join-Path $Dosar 'INVENTAR.csv') ([char]0xFEFF + ($K -join ',') + "`r`n" + (($T | ForEach-Object { $x = $_; ($K | ForEach-Object { & $q $x.$_ }) -join ',' }) -join "`r`n") + "`r`n")
}
$ale = @{}; foreach ($x in $T) { $ale[(Join-Path $Dosar $x.cale)] = 1; $ale[(Join-Path $Dosar $x.cale) + ".$($x.sha256.Substring(0, 12)).part"] = 1 }; foreach ($n in 'REGISTRU.json', 'REGISTRU.json.precedent', 'REGISTRU.json.nou', 'INVENTAR.csv', 'INVENTAR.csv.precedent', 'INVENTAR.csv.nou') { $ale[(Join-Path $Dosar $n)] = 1 }
$straine = @(Fisiere $Dosar | Where-Object { -not $ale.ContainsKey($_.FullName) }).Count; $acum = Ocupat
$nivel = if ((Loc) -le $Metadate) { 'BLOCARE' } elseif ($acum -ge $Curatare) { 'CURATARE CONTROLATA' } elseif ($acum -ge $Avertizare) { 'AVERTIZARE' } else { 'normal' }
Write-Host ''; $T | Group-Object nume, github, local | ForEach-Object { Write-Host ('{0,4}  {1}' -f $_.Count, $_.Name) }
Write-Host "Ocupat inainte: $(Gb $inceput); acum: $(Gb $acum); liber pe partitie: $(Gb $Unitate.AvailableFreeSpace); nivel: $nivel; goluri: $goluri; fisiere straine, neatinse: $straine"
if ($NumaiInventar) { Write-Host 'Numai inventar: nu s-a scris nimic.' }
if ($rau -or $goluri) { Iesi 1 "ATENTIE: $rau lipsesc sau nu sunt in regula, $goluri goluri. Nu se sterge nimic de pe GitHub." }
Iesi 0 'Terminat: toate exemplarele cerute sunt aici, cu SHA-256 bun. Restaurarea se probeaza separat, cu -Restaurare.'
