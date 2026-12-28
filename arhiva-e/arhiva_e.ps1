# Copiaza pe D: (sau pe partitia data cu -Dosar) copiile din GitHub Actions si le verifica. Nu are nicio comanda de stergere, nici pentru calculator, nici pentru GitHub.
#   porneste.cmd                          aduce ce lipseste
#   porneste.cmd -NumaiInventar           numai citeste si arata; nu scrie nimic
#   porneste.cmd -Restaurare              dupa aducere, probeaza restaurarea copiilor complete (cere Python 3.14 si git)
#   porneste.cmd -Suport2 F:\NOWCAST_2    dupa aducere, face si verifica al doilea exemplar, pe alt disc FIZIC, si scrie DOVADA_STERGERE.json
# asteptate.json (cu suma fixata mai jos) spune ce trebuie sa existe. Ce lipseste si de aici, si de pe GitHub este un gol, nu se trece sub tacere.
# Programul isi controleaza numai scrierile proprii: alte programe pot ocupa discul, de aceea spatiul se masoara inaintea fiecarui bloc scris.
# Cod de iesire: 0 bine; 1 ceva nu e in regula sau lipseste; 2 partitie sau parametri; 3 lipseste gh; 4 GitHub; 5 legatura in arhiva; 6 registru sau lista stricata; 7 alta pornire
# in curs; 8 nu este loc nici pentru registru.
[CmdletBinding()]
param([string]$Dosar = 'D:\NOWCAST_ARHIVA', [string]$Depozit = 'Ionutbordeianu/harti-observatii', [switch]$NumaiInventar, [string]$NumaiNume = '', [string]$Suport2 = '', [switch]$Restaurare,
      [double]$Avertizare = 80e9, [double]$Curatare = 90e9, [double]$Limita = 100e9, [double]$Liber = 20e9)
Set-StrictMode -Version 2; $ErrorActionPreference = 'Stop'
$MB = 1048576; $Metadate = 32 * $MB                 # rezerva pentru registru si tabel: transferurile nu au voie s-o foloseasca
$UTF8 = New-Object Text.UTF8Encoding $false
$Liber2 = 5e9; $BLOC = $MB                    # al doilea suport pastreaza minimum 5 GB liberi; un bloc scris are cel mult 1 MB
$SumaAsteptate = '85486dbb701dd4736557d7bd557f6fd22d253040acb6ba6949ff0af898da1b69'
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
function Iesi($cod, $text) { Write-Host $text; exit $cod }
function Acum { [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ') }
function Gb($x) { '{0:N2} GB' -f ($x / 1e9) }
function Text-Data($x) { if ($x -is [DateTime]) { $x.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') } else { [string]$x } }

# --- parametrii: se pot numai inaspri
if (-not ($Avertizare -gt 0 -and $Avertizare -lt $Curatare -and $Curatare -lt $Limita -and $Avertizare -le 80e9 -and $Curatare -le 90e9 -and $Limita -le 100e9 -and $Liber -ge 20e9)) { Iesi 2 'Praguri nepermise: cel mult 80, 90 si 100 GB, in ordine crescatoare, si cel putin 20 GB liberi. Se pot numai inaspri.' }
if ($NumaiInventar -and ($Restaurare -or $Suport2)) { Iesi 2 '-NumaiInventar nu se combina cu -Restaurare sau -Suport2.' }
if ($Depozit -notmatch '\A[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}\z') { Iesi 2 'Nume de depozit nepermis.' }
function Radacina([string]$d) {
    if ($d -notmatch '\A[A-Za-z]:\\[^\\]') { Iesi 2 "Dosarul trebuie sa fie pe o partitie locala, de forma D:\NUME: $d" }
    $f = [IO.Path]::GetFullPath($d).TrimEnd('\'); if ($f.Length -lt 4) { Iesi 2 'Nu se lucreaza direct in radacina partitiei.' }
    $u = New-Object IO.DriveInfo $f.Substring(0, 3); if (-not $u.IsReady) { Iesi 2 "Partitia $($f.Substring(0, 3)) nu este disponibila. Nu s-a facut nimic." }
    if ($u.DriveType -ne 'Fixed' -and $u.DriveType -ne 'Removable') { Iesi 2 'Partitia nu este pe un disc local.' }
    $p = $f; while ($p.Length -gt 3) { if ((Test-Path -LiteralPath $p) -and ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { Iesi 5 "Dosarul trece printr-o legatura (junction sau symlink): $p" }; $p = [IO.Path]::GetDirectoryName($p) }
    $f
}
$Dosar = Radacina $Dosar; $Unitate = New-Object IO.DriveInfo $Dosar.Substring(0, 3); if ($Suport2) { $Suport2 = Radacina $Suport2 }

# --- discul FIZIC al unei partitii; $null daca nu se poate dovedi (partitie virtuala, subst, retea, disc fara identitate)
function Disc-Fizic([string]$litera) {
    try { $p = @(Get-Partition -DriveLetter $litera -ErrorAction Stop); if ($p.Count -ne 1) { return $null }; $q = @(Get-Disk -Number $p[0].DiskNumber -ErrorAction Stop); if ($q.Count -ne 1) { return $null } } catch { return $null }
    if (@('File Backed Virtual', 'Storage Spaces', 'Spaces', 'iSCSI', 'Unknown', '') -contains [string]$q[0].BusType) { return $null }
    $u = ([string]$q[0].UniqueId) -replace '[^A-Za-z0-9._-]', ''; $w = ([string]$q[0].SerialNumber) -replace '[^A-Za-z0-9._-]', ''; if ($u.Length -lt 8 -or $u -match '\A[0._-]+\z') { return $null }
    [pscustomobject]@{ numar = [int]$p[0].DiskNumber; unic = $u; serie = $w; tip = [string]$q[0].BusType; id = "disc:$u" }
}
function De-Ce-Nu-Sunt-Distincte($a, $b) {      # '' numai daca sunt sigur doua discuri fizice
    if (-not $a -or -not $b) { return 'identitatea fizica a unuia dintre discuri nu se poate dovedi' }
    if ($a.numar -eq $b.numar -or $a.unic -eq $b.unic -or ($a.serie -and $a.serie -eq $b.serie)) { return 'sunt partitii ale aceluiasi disc fizic' }
    ''
}
$DiscE = $null; $DiscS = $null
if ($Suport2) {
    if ($Suport2.Substring(0, 1) -eq $Dosar.Substring(0, 1)) { Iesi 2 'Al doilea suport este pe aceeasi partitie.' }
    $DiscE = Disc-Fizic $Dosar.Substring(0, 1); $DiscS = Disc-Fizic $Suport2.Substring(0, 1); $m = De-Ce-Nu-Sunt-Distincte $DiscE $DiscS; if ($m) { Iesi 2 "Al doilea suport nu este acceptat: $m. Nu s-a scris nimic." }
}

# --- o singura pornire pe partitie, in orice sesiune Windows
$Blocaje = @()      # si pentru al doilea suport; mereu in ordine alfabetica, ca doua porniri sa nu se astepte una pe alta
foreach ($k in @(@($Dosar, $Suport2) | Where-Object { $_ } | ForEach-Object { $_.Substring(0, 1).ToUpper() } | Sort-Object -Unique)) {
    $b = New-Object Threading.Mutex $false, "Global\NOWCAST_ARHIVA_$k"; try { $al_meu = $b.WaitOne(0) } catch [Threading.AbandonedMutexException] { $al_meu = $true }
    if (-not $al_meu) { Iesi 7 "Programul este deja pornit pentru partitia ${k}:. Nu s-a facut nimic." }; $Blocaje += $b
}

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
        $j = [IO.File]::ReadAllText($Reg, $UTF8) | ConvertFrom-Json; if ($j.schema -ne 2) { throw 'schema' }
        foreach ($x in @($j.artefacte)) { if ($x.cheie -ne "$($x.depozit)|$($x.artefact)|$($x.sha256)" -or $x.sha256 -notmatch '\A[0-9a-f]{64}\z' -or $R.ContainsKey($x.cheie)) { throw 'rand nevalid' }; $R[$x.cheie] = $x }
        if (@($j.artefacte).Count -ne $j.numar) { throw 'numar diferit' }
    } catch { Iesi 6 "REGISTRU.json este stricat ($($_.Exception.Message)). A ramas neatins; varianta dinainte este REGISTRU.json.precedent." }
}
function Scrie-Atomic([string]$p, [string]$t) {
    $b = $UTF8.GetBytes($t); if ((Loc) -lt $b.Length + 8192) { Iesi 8 "Nu este loc pentru $([IO.Path]::GetFileName($p)) fara a depasi limita. Fisierul dinainte a ramas neatins." }
    $f = New-Object IO.FileStream "$p.nou", ([IO.FileMode]::Create), ([IO.FileAccess]::Write), ([IO.FileShare]::None); try { $f.Write($b, 0, $b.Length); $f.Flush($true) } finally { $f.Close() }
    if (Test-Path -LiteralPath $p) { [IO.File]::Replace("$p.nou", $p, "$p.precedent") } else { [IO.File]::Move("$p.nou", $p) }
}
function Salveaza { $a = @($R.Values | Sort-Object cheie); Scrie-Atomic $Reg (@{ schema = 2; scris = (Acum); numar = $a.Count; artefacte = $a } | ConvertTo-Json -Depth 8) }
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
function Lista-GitHub {      # completa si cu identitati valide, sau deloc
    for ($t = 1; $t -le 3; $t++) {
        $L = @(); $k = 1; $tot = $null; $rau = ''
        do {
            $p = Porneste-Gh "api --method GET repos/$Depozit/actions/artifacts?per_page=100&page=$k"; $j = $p.StandardOutput.ReadToEnd(); $p.WaitForExit(); if ($p.ExitCode -ne 0) { Iesi 4 'GitHub nu raspunde sau nu esti autentificat (gh auth login). Nu s-a scris nimic.' }
            try { $q = $j | ConvertFrom-Json; $n = $q.total_count; $a = $q.artifacts } catch { $rau = 'raspuns nevalid'; break }
            if (($n -isnot [int] -and $n -isnot [long]) -or $n -lt 0 -or $a -isnot [array]) { $rau = 'raspuns fara numar total sau fara lista'; break }
            if ($null -ne $tot -and $tot -ne $n) { $rau = 'numarul total s-a schimbat intre pagini'; break }; $tot = $n; $L += $a; $k++
        } while ($a.Count -eq 100 -and $k -le 50)
        if (-not $rau -and $L.Count -ne $tot) { $rau = "lista incompleta: $($L.Count) din $tot" }
        if (-not $rau -and @($L | ForEach-Object { [string]$_.id } | Sort-Object -Unique).Count -ne $L.Count) { $rau = 'acelasi ID de doua ori' }
        if (-not $rau) { return $L }; Start-Sleep 1
    }
    Iesi 4 "Inventarul GitHub nu este sigur ($rau). Nu s-a scris nimic si nimic nu a fost declarat disparut."
}
function Identitate-Buna($x) {      # randul de pe GitHub sau din asteptate.json, adus la aceeasi forma
    $x.artefact -match '\A[1-9][0-9]{0,17}\z' -and $x.sha256 -cmatch '\A[0-9a-f]{64}\z' -and $x.nume -is [string] -and $x.nume.Trim() -and $x.octeti -gt 0 -and $x.rulare -match '\A[1-9][0-9]*\z' -and $x.creat -match '\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\z' -and $x.expira -match '\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\z'
}
function Intrare($x, $st) {
    $n = $x.nume; if ($n -notmatch '\A[A-Za-z0-9_][A-Za-z0-9._-]{0,79}\z' -or $n.EndsWith('.') -or $n -match '\A(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|\z)') { $n = '_alt_nume' }
    [pscustomobject]@{ cheie = "$Depozit|$($x.artefact)|$($x.sha256)"; depozit = $Depozit; artefact = $x.artefact; sha256 = $x.sha256; nume = $x.nume; rulare = $x.rulare; octeti = [int64]$x.octeti; creat = $x.creat; expira = $x.expira
        cale = "$n\$($x.creat.Substring(0, 10) -replace '-', '')_$($x.artefact).zip"; github = $st; local = 'lipseste'; sha256_verificat_la = ''; manifest_intern = ''; restaurare = 'neprobata'; restaurare_la = ''; suport2 = 'neverificat'; suport2_disc = ''; suport2_la = ''; acoperire = ''; istoric = @("$(Acum) inscris, github: $st") }
}

# Aduce in .part. Reia cu Range de la ce exista; numele .part contine ID-ul si suma asteptata, iar rezultatul se accepta numai dupa SHA-256 pe tot fisierul.
function Descarca($x, [string]$part) {
    $tot = [int64]$x.octeti; $are = [int64]0; if (Test-Path -LiteralPath $part) { $are = (New-Object IO.FileInfo $part).Length }; if ($are -ge $tot) { $are = 0 }
    if ((Loc) - $Metadate -lt $tot - $are) { return 'BLOCAT: ar depasi limita sau spatiul liber minim' }
    $c = ''; if ($are) { $c = "-H ""Range: bytes=$are-"" " }
    $f = New-Object IO.FileStream $part, ([IO.FileMode]::OpenOrCreate), ([IO.FileAccess]::Write), ([IO.FileShare]::Read)
    try {
        $f.SetLength($are); $f.Position = $are; if ($are) { Write-Host "  reiau de la octetul $are" }
        $p = Porneste-Gh "api --method GET ${c}repos/$Depozit/actions/artifacts/$($x.artefact)/zip"; $s = $p.StandardOutput.BaseStream; $b = New-Object byte[] $BLOC; $n = $are; $masurat = $n; $baza = Ocupat; $rau = ''
        while ($true) {
            $a = $s.BeginRead($b, 0, $b.Length, $null, $null); if (-not $a.AsyncWaitHandle.WaitOne(180000)) { $rau = 'conexiune blocata'; break }; $q = $s.EndRead($a); if ($q -eq 0) { break }
            if ($n + $q -gt $tot) { $rau = 'raspuns mai mare decat anuntat'; break }
            if ($n - $masurat -ge 64 * $MB) { $f.Flush(); $masurat = $n; $baza = Ocupat }      # dosarul intreg se remasoara la 64 MB; intre timp se adauga ce scriem noi
            if ($Unitate.AvailableFreeSpace - $q - 8192 -lt $Liber + $Metadate -or $baza + ($n - $masurat) + $q + 8192 -gt $Limita - $Metadate) { $rau = 'BLOCAT in timpul transferului: spatiul s-a micsorat'; break }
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

# Copie pe al doilea suport, bloc cu bloc, citita inapoi. Un fisier existent diferit nu se atinge.
function Copiaza-Pe-Suport2($x) {
    $c = Join-Path $Dosar $x.cale; $c2 = Join-Path $Suport2 $x.cale; $u2 = New-Object IO.DriveInfo $Suport2.Substring(0, 3)
    try {
        if (-not (Test-Path -LiteralPath $c2)) {
            $d2 = Radacina ([IO.Path]::GetDirectoryName($c2)); if ($u2.AvailableFreeSpace - $x.octeti - $Metadate -lt $Liber2) { return 'fara loc' }; if (-not (Test-Path -LiteralPath $d2)) { [void](New-Item -ItemType Directory -Force -Path $d2) }
            $f = New-Object IO.FileStream $c, ([IO.FileMode]::Open), ([IO.FileAccess]::Read), ([IO.FileShare]::Read); $g = New-Object IO.FileStream "$c2.part", ([IO.FileMode]::Create), ([IO.FileAccess]::Write), ([IO.FileShare]::None); $b = New-Object byte[] $BLOC
            try { while (($q = $f.Read($b, 0, $b.Length)) -gt 0) { if ($u2.AvailableFreeSpace - $q - 8192 -lt $Liber2) { return 'fara loc in timpul copierii' }; $g.Write($b, 0, $q) }; $g.Flush($true) } finally { $g.Close(); $f.Close() }
            if ((Sha "$c2.part") -ne $x.sha256) { return 'NEPOTRIVIT dupa copiere' }; [IO.File]::Move("$c2.part", $c2)
        }
        if ((Sha $c2) -eq $x.sha256) { 'bun' } else { 'NEPOTRIVIT' }
    } catch { "EROARE: $($_.Exception.Message)" }
}
# suma fisierului din pachetul de conservare, din manifestul lui; pachetul are deja SHA exterior si componentele verificate in aceasta rulare
function Suma-Din-Pachet($zip, $fisier) {
    $z = [IO.Compression.ZipFile]::OpenRead($zip); try { $r = New-Object IO.StreamReader $z.GetEntry('SHA256SUMS.txt').Open(), $UTF8; $t = $r.ReadToEnd(); $r.Close() } finally { $z.Dispose() }
    foreach ($l in ($t -split "`r?`n")) { if ($l.Length -gt 66 -and $l.Substring(66) -ceq $fisier) { return $l.Substring(0, 64).ToLower() } }; ''
}
# unde se afla continutul unui artefact, dovedit in aceasta rulare; '' daca nicaieri
function Acoperire($x) {
    if ($x.local -eq 'sha bun') { return 'aici' }; $a = $As[$x.artefact]; if (-not $a -or $a.sha256 -ne $x.sha256) { return '' }
    if ($a.conservat_in) { $p = $R["$Depozit|$($a.conservat_in.artefact)|$($As[$a.conservat_in.artefact].sha256)"]; if ($p -and $p.local -eq 'sha bun' -and $p.manifest_intern -like 'componente bune*' -and (Suma-Din-Pachet (Join-Path $Dosar $p.cale) $a.conservat_in.fisier) -eq $x.sha256) { return "in pachetul $($p.artefact): $($a.conservat_in.fisier)" } }
    if ($a.dublura_a) { $p = $R["$Depozit|$($a.dublura_a)|$($As[$a.dublura_a].sha256)"]; if ($p -and (Acoperire $p)) { return "continut identic cu $($p.artefact)" } }
    ''
}

# ===== lucrul propriu-zis
if (Test-Path -LiteralPath $Dosar) { $inceput = Ocupat } else { $inceput = [double]0 }
Write-Host "Arhiva: $(Gb $inceput) ocupati; liber pe partitie: $(Gb $Unitate.AvailableFreeSpace); mai pot scrie: $(Gb ([Math]::Max([double]0, (Loc) - $Metadate)))"
# lista asteptata: suma fixata, apoi fiecare identitate si fiecare legatura
$As = @{}; $c = Join-Path $PSScriptRoot 'asteptate.json'
try {
    if ((Sha $c) -ne $SumaAsteptate) { throw 'suma fisierului difera' }; $j = [IO.File]::ReadAllText($c, $UTF8) | ConvertFrom-Json; if ($j.schema -ne 1 -or $j.depozit -ne $Depozit -or @($j.artefacte).Count -ne $j.numar) { throw 'antet' }
    foreach ($q in @($j.artefacte)) { $a = $q | Select-Object artefact, sha256, nume, octeti, rulare, creat, expira, dublura_a, conservat_in; $a.creat = Text-Data $a.creat; $a.expira = Text-Data $a.expira; if (-not (Identitate-Buna $a) -or $As.ContainsKey($a.artefact)) { throw "identitate nevalida: $($a.artefact)" }; $As[$a.artefact] = $a }
    foreach ($a in $As.Values) { if ($a.dublura_a) { $p = $As[$a.dublura_a]; if (-not $p -or $p.dublura_a -or $p.nume -ne $a.nume) { throw "legatura nevalida: $($a.artefact)" } }; if ($a.conservat_in -and (-not $As[$a.conservat_in.artefact] -or -not $a.conservat_in.fisier)) { throw "pachet necunoscut: $($a.artefact)" } }
} catch { Iesi 6 "asteptate.json nu este cel verificat ($($_.Exception.Message)). Nu s-a scris nimic." }
Citeste-Registru; $L = @(Lista-GitHub); $vazute = @{}
foreach ($x in $R.Values) { if ($As.ContainsKey($x.artefact) -and $x.depozit -eq $Depozit -and $As[$x.artefact].sha256 -ne $x.sha256) { Iesi 6 "Registrul are alta suma pentru $($x.artefact) decat lista verificata." } }
$dupaId = @{}; foreach ($x in $R.Values) { if ($x.depozit -eq $Depozit) { $dupaId[$x.artefact] = $x } }; foreach ($a in $As.Values) { if (-not $dupaId.ContainsKey($a.artefact)) { $dupaId[$a.artefact] = $a } }; $noi = @()
foreach ($q in $L) {      # intai se valideaza tot, apoi se schimba registrul
    try { $n = $q.name; $i = $q.id } catch { Iesi 4 'Artefact fara nume sau fara ID in raspunsul GitHub. Nu s-a scris nimic.' }
    if ($n -ceq 'github-pages') { continue }      # pachetul de publicare: expira in 24 h si se reface din ramura gh-pages
    try { $a = [pscustomobject]@{ artefact = [string]$q.id; sha256 = $(if ([string]$q.digest -cmatch '\Asha256:[0-9a-f]{64}\z') { ([string]$q.digest).Substring(7) } else { '' }); nume = $q.name; octeti = [int64]$q.size_in_bytes; rulare = [string]$q.workflow_run.id; creat = (Text-Data $q.created_at); expira = (Text-Data $q.expires_at) }; $bun = (Identitate-Buna $a) -and $q.expired -is [bool] } catch { $bun = $false }
    if (-not $bun) { Iesi 4 "Artefact cu identitate nevalida pe GitHub: $i. Inventarul este refuzat; nu s-a scris nimic." }
    $p = $dupaId[$a.artefact]; if ($p -and ($p.sha256 -ne $a.sha256 -or $p.nume -cne $a.nume -or [int64]$p.octeti -ne $a.octeti)) { Iesi 4 "Artefactul $($a.artefact) are pe GitHub alta identitate decat cea cunoscuta. Nu s-a scris nimic." }
    $noi += , @($a, $(if ($q.expired) { 'expirat' } else { 'disponibil' }))
}
foreach ($q in $noi) { $a = $q[0]; $k = "$Depozit|$($a.artefact)|$($a.sha256)"; $vazute[$k] = 1; if ($R.ContainsKey($k)) { Schimba $R[$k] 'github' $q[1] } else { $R[$k] = Intrare $a $q[1] } }
foreach ($a in $As.Values) { $k = "$Depozit|$($a.artefact)|$($a.sha256)"; if (-not $R.ContainsKey($k)) { $R[$k] = Intrare $a 'disparut' } }
foreach ($x in @($R.Values)) {      # si ce nu mai este pe GitHub ramane in registru si se verifica local
    if ($x.depozit -eq $Depozit -and -not $vazute.ContainsKey($x.cheie)) { Schimba $x 'github' 'disparut' }
    if ($x.cale -notmatch '\A[A-Za-z0-9_][A-Za-z0-9._-]*\\[0-9]{0,8}_[0-9]+\.zip\z') { Iesi 6 "Registru cu cale nepermisa: $($x.cale)" }
    $c = Join-Path $Dosar $x.cale
    if (Test-Path -LiteralPath $c -PathType Leaf) { if ((Sha $c) -eq $x.sha256) { Schimba $x 'local' 'sha bun'; $x.sha256_verificat_la = Acum } else { Schimba $x 'local' 'NEPOTRIVIT' } }
    elseif ($x.local -ne 'lipseste') { Schimba $x 'local' 'DISPARUT' }
    if ($x.suport2 -eq 'bun') { Schimba $x 'suport2' 'neverificat acum' }; if ($x.restaurare -eq 'restaurata') { Schimba $x 'restaurare' 'probata intr-o rulare mai veche' }      # confirmarile sunt valabile numai in rularea care le-a facut
}
$Dovada = Join-Path $Dosar 'DOVADA_STERGERE.json'; $cereri = @()
if (-not $NumaiInventar) {
    if ((Loc) -lt $Metadate) { Iesi 8 'Nu este loc nici pentru registru. Nu s-a scris nimic.' }
    if (-not (Test-Path -LiteralPath $Dosar)) { [void](New-Item -ItemType Directory -Path $Dosar) }; Salveaza
    if (Test-Path -LiteralPath $Dovada) { Scrie-Atomic $Dovada (@{ schema = 1; stare = 'ANULATA de o pornire mai noua'; la = (Acum) } | ConvertTo-Json) }
    # intai orele si pachetul de conservare, apoi ce expira mai devreme, apoi copiile complete; dublurile dovedite la urma
    $deAdus = @($R.Values | Where-Object { $_.github -eq 'disponibil' -and @('lipseste', 'DISPARUT') -contains $_.local -and ($NumaiNume -eq '' -or $_.nume -eq $NumaiNume) } | Sort-Object @{ e = { if ($As[$_.artefact] -and $As[$_.artefact].dublura_a) { 3 } elseif ($_.nume -eq 'copie_completa') { 2 } elseif (@('arhiva_ore', 'exemplare_pastrate') -contains $_.nume) { 0 } else { 1 } } }, expira, artefact)
    foreach ($x in $deAdus) {
        if ($As[$x.artefact] -and $As[$x.artefact].dublura_a -and (Acoperire $x)) { continue }
        $c = Join-Path $Dosar $x.cale; $d = [IO.Path]::GetDirectoryName($c); $part = "$c.$($x.sha256.Substring(0, 12)).part"; $m = ''
        if ((Loc) - $Metadate -lt 8192) { $m = 'BLOCAT: ar depasi limita sau spatiul liber minim' }
        else {
            if (-not (Test-Path -LiteralPath $d)) { [void](New-Item -ItemType Directory -Path $d) }
            for ($i = 1; $i -le 3; $i++) { Write-Host "aduc $($x.nume) $($x.artefact) $(Gb $x.octeti) (incercarea $i)"; $m = Descarca $x $part; if ($m -eq '' -or $m -like 'BLOCAT*') { break }; Write-Host "  $m" }
        }
        if ($m -eq '') { [IO.File]::Move($part, $c); Schimba $x 'local' 'sha bun'; $x.sha256_verificat_la = Acum; $x.manifest_intern = '' } else { $x.istoric = @(@($x.istoric) + "$(Acum) $m" | Select-Object -Last 40); Write-Host "  $($x.nume) $($x.artefact): $m" }
        Salveaza
    }
}
foreach ($x in @($R.Values | Where-Object { $_.local -eq 'sha bun' -and ($_.manifest_intern -eq '' -or $_.nume -eq 'exemplare_pastrate') })) { $x.manifest_intern = Manifest-Intern (Join-Path $Dosar $x.cale) }
foreach ($x in $R.Values) { $x.acoperire = Acoperire $x }
if ($Restaurare) {
    $C = @($R.Values | Where-Object { $_.nume -eq 'copie_completa' }); if (-not $C.Count) { $cereri += 'restaurare: nicio copie completa in inventar' }
    $tmp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()); $minim = 2e9; $loc = $true; if ($tmp.Substring(0, 1) -eq $Dosar.Substring(0, 1)) { $minim = $Liber + $Metadate; $loc = (Loc) - $Metadate -ge 500 * $MB }      # temporarele pe aceeasi partitie intra in aceeasi rezerva
    $py = Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    foreach ($x in $C) {
        $st = 'ESUATA'
        if ($x.local -ne 'sha bun') { $st = 'neprobata: copia nu este aici, buna' } elseif (-not $py) { $st = 'neprobata: lipseste Python 3.14' } elseif (-not $loc) { $st = 'neprobata: nu este loc pentru temporare' }
        else { Write-Host "probez restaurarea $($x.artefact)"; $o = @(& $py.Path -I (Join-Path $PSScriptRoot 'proba_restaurare.py') (Join-Path $Dosar $x.cale) $x.sha256 $tmp ([string][int64]$minim)); $cod = $LASTEXITCODE; $o | Write-Host; if ($cod -eq 0 -and $o -ccontains "RESTAURARE BUNA $($x.sha256)") { $st = 'restaurata' } }
        Schimba $x 'restaurare' $st; if ($st -eq 'restaurata') { $x.restaurare_la = Acum } else { $cereri += "restaurare $($x.artefact): $st" }
    }
    Salveaza
}
if ($Suport2) {
    $B = @($R.Values | Where-Object { $_.local -eq 'sha bun' }); if (-not $B.Count) { $cereri += 'al doilea suport: nu este nimic de copiat' }
    [void]@(Fisiere $Suport2)      # fara legaturi in destinatie
    foreach ($x in @($B | Sort-Object @{ e = { $_.nume -eq 'copie_completa' } }, expira)) { $st = Copiaza-Pe-Suport2 $x; Schimba $x 'suport2' $st; if ($st -eq 'bun') { $x.suport2_disc = $DiscS.id; $x.suport2_la = Acum } else { $cereri += "al doilea suport $($x.artefact): $st" } }
    Salveaza
    # dovada pentru stergere: totul se citeste inca o data, acum, de pe ambele discuri. NU este o autorizare.
    $V = @(); $m = De-Ce-Nu-Sunt-Distincte (Disc-Fizic $Dosar.Substring(0, 1)) (Disc-Fizic $Suport2.Substring(0, 1))
    foreach ($a in @($As.Values | Where-Object { $_.dublura_a } | Sort-Object artefact)) {
        $k = $As[$a.dublura_a]; $x = $R["$Depozit|$($k.artefact)|$($k.sha256)"]; $p = $x; if ($x.local -ne 'sha bun' -and $x.acoperire -like 'in pachetul*') { $p = $R["$Depozit|$($k.conservat_in.artefact)|$($As[$k.conservat_in.artefact].sha256)"] }
        $e = $m; if (-not $e) { try { if ((Sha (Join-Path $Dosar $p.cale)) -ne $p.sha256) { $e = 'exemplarul de aici nu mai este bun' } elseif ((Sha (Join-Path $Suport2 $p.cale)) -ne $p.sha256) { $e = 'exemplarul de pe al doilea suport nu mai este bun' } elseif (-not (Acoperire $x)) { $e = 'continutul nu este dovedit' } } catch { $e = "nu se citeste: $($_.Exception.Message)" } }
        $V += [pscustomobject]@{ depozit = $Depozit; artefact = $a.artefact; sha256 = $a.sha256; pastrat = $k.artefact; pastrat_sha256 = $k.sha256; fisier = $p.cale; fisier_sha256 = $p.sha256; indeplinita = -not $e; motiv = $e }; if ($e) { $cereri += "dovada pentru $($a.artefact): $e" }
    }
    $acum2 = [DateTime]::UtcNow; Scrie-Atomic $Dovada (@{ schema = 1; stare = $(if (@($V | Where-Object { -not $_.indeplinita }).Count) { 'NEINDEPLINITA' } else { 'indeplinita' }); nota = 'Nu este o autorizare de stergere. Este valabila numai pana la termenul scris si numai daca nu a mai pornit programul.'; la = $acum2.ToString('yyyy-MM-ddTHH:mm:ssZ'); valabila_pana_la = $acum2.AddHours(24).ToString('yyyy-MM-ddTHH:mm:ssZ'); disc_arhiva = $DiscE; disc_suport2 = $DiscS; conditii = $V } | ConvertTo-Json -Depth 6)
}
$T = @($R.Values | Sort-Object nume, creat); $rau = 0; $goluri = 0
foreach ($x in $T) {
    if (-not $x.acoperire) { if ($x.github -ne 'disponibil') { $goluri++; Write-Host "GOL: $($x.nume) $($x.artefact), $($x.github) pe GitHub, $($x.local) aici" } else { $rau++; Write-Host "lipseste: $($x.nume) $($x.artefact), $($x.local)" } }
    elseif ($x.local -eq 'NEPOTRIVIT') { $rau++; Write-Host "$($x.nume) $($x.artefact): fisierul de aici este stricat, desi continutul exista $($x.acoperire)" }
    elseif ($x.local -eq 'sha bun' -and $x.manifest_intern -notmatch '\A(componente bune|fara manifest)') { $rau++; Write-Host "$($x.nume) $($x.artefact): $($x.manifest_intern)" }
}
if (-not $NumaiInventar) {
    Salveaza; $q = { param($v) $v = [string]$v; if ($v -match '\A[=+@-]') { $v = "'" + $v }; '"' + $v.Replace('"', '""') + '"' }; $K = 'depozit', 'artefact', 'rulare', 'nume', 'creat', 'expira', 'octeti', 'sha256', 'cale', 'github', 'local', 'sha256_verificat_la', 'acoperire', 'manifest_intern', 'restaurare', 'restaurare_la', 'suport2', 'suport2_disc', 'suport2_la'
    Scrie-Atomic (Join-Path $Dosar 'INVENTAR.csv') ([char]0xFEFF + ($K -join ',') + "`r`n" + (($T | ForEach-Object { $x = $_; ($K | ForEach-Object { & $q $x.$_ }) -join ',' }) -join "`r`n") + "`r`n")
}
$ale = @{}; foreach ($x in $T) { $ale[(Join-Path $Dosar $x.cale)] = 1; $ale[(Join-Path $Dosar $x.cale) + ".$($x.sha256.Substring(0, 12)).part"] = 1 }; foreach ($n in 'REGISTRU.json', 'INVENTAR.csv', 'DOVADA_STERGERE.json') { foreach ($e in '', '.precedent', '.nou') { $ale[(Join-Path $Dosar $n) + $e] = 1 } }
$straine = @(Fisiere $Dosar | Where-Object { -not $ale.ContainsKey($_.FullName) }).Count; $acum = Ocupat
$nivel = if ((Loc) -le $Metadate) { 'BLOCARE' } elseif ($acum -ge $Curatare) { 'CURATARE CONTROLATA' } elseif ($acum -ge $Avertizare) { 'AVERTIZARE' } else { 'normal' }
Write-Host ''; $T | Group-Object nume, github, local | ForEach-Object { Write-Host ('{0,4}  {1}' -f $_.Count, $_.Name) }
Write-Host "Ocupat inainte: $(Gb $inceput); acum: $(Gb $acum); liber pe partitie: $(Gb $Unitate.AvailableFreeSpace); nivel: $nivel; goluri: $goluri; fisiere straine, neatinse: $straine"
if ($NumaiInventar) { Write-Host 'Numai inventar: nu s-a scris nimic.' }
$cereri | ForEach-Object { Write-Host "NEINDEPLINIT: $_" }
if ($rau -or $goluri -or $cereri.Count) { Iesi 1 "ATENTIE: $rau lipsesc sau nu sunt in regula, $goluri goluri, $($cereri.Count) cereri neindeplinite. Nu se sterge nimic de pe GitHub." }
$t = "Terminat: continutul tuturor celor $($T.Count) artefacte cunoscute este aici, cu SHA-256 verificat acum."; if ($Restaurare) { $t += ' Copiile complete au fost restaurate de proba.' }; if ($Suport2) { $t += ' Al doilea exemplar este pe alt disc fizic, verificat.' } else { $t += ' Al doilea exemplar NU a fost verificat in aceasta rulare.' }; Iesi 0 $t
