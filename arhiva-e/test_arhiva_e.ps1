# Teste pentru arhiva_e.ps1, cu un gh imitat (test-only) si date sintetice. Ruleaza pe Windows PowerShell 5.1:  -Lucru D:\t
param([string]$Lucru = 'D:\t')
$ErrorActionPreference = 'Stop'; $Aici = $PSScriptRoot; $script:nr = 0; $script:rele = 0
New-Item -ItemType Directory -Force "$Lucru\bin", "$Lucru\prog" | Out-Null; Copy-Item "$Aici\*.py" "$Lucru\prog"
$Sursa = [IO.File]::ReadAllText("$Aici\arhiva_e.ps1"); $Prog = "$Lucru\prog\arhiva_e.ps1"      # programul probat este cel real; se schimba numai suma listei asteptate, fiindca lista este sintetica
Add-Type -OutputAssembly "$Lucru\bin\gh.exe" -OutputType ConsoleApplication -TypeDefinition @'
using System; using System.IO; using System.Text.RegularExpressions; using System.Threading;
class P { static int Main(string[] a) {
 string d = Environment.GetEnvironmentVariable("FALS"), t = string.Join(" ", a); Stream o = Console.OpenStandardOutput();
 for (int i = 0; i < 20; i++) try { File.AppendAllText(d + "\\apeluri.txt", t + "\n"); break; } catch (IOException) { Thread.Sleep(20); }
 if (t.Contains("per_page=")) { if (File.Exists(d + "\\cade")) return 1; byte[] j = File.ReadAllBytes(d + "\\lista.json"); if (!t.EndsWith("page=1")) j = System.Text.Encoding.UTF8.GetBytes("{\"total_count\":0,\"artifacts\":[]}"); o.Write(j, 0, j.Length); return 0; }
 string id = Regex.Match(t, "artifacts/([0-9]+)/zip").Groups[1].Value; byte[] b = File.ReadAllBytes(d + "\\" + id + ".zip"); string f = d + "\\" + id + ".mod", mod = File.Exists(f) ? File.ReadAllText(f).Trim() : "";
 int de = 0; Match r = Regex.Match(t, "bytes=([0-9]+)-"); if (r.Success && mod != "farareluare") de = int.Parse(r.Groups[1].Value);
 int pana = b.Length; if (mod.StartsWith("taie:")) { pana = Math.Min(b.Length, de + int.Parse(mod.Substring(5))); if (de > 0) pana = b.Length; }
 for (int k = de; k < pana; k += 65536) { o.Write(b, k, Math.Min(65536, pana - k)); if (mod == "incet") Thread.Sleep(150); if (mod == "potrivit") Thread.Sleep(15); }
 if (mod == "mare") o.Write(b, 0, 100); o.Flush(); return pana < b.Length ? 1 : 0; } }
'@
$env:PATH = "$Lucru\bin;$env:PATH"; Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
function Ok($ce, $da) { $script:nr++; if ($da) { Write-Host "OK   $ce" } else { $script:rele++; Write-Host "RAU  $ce"; if ($script:iesire) { $script:iesire | ForEach-Object { Write-Host "       | $_" } } } }
function Zip($p, $f) { $s = [IO.File]::Create($p); $z = New-Object IO.Compression.ZipArchive $s, ([IO.Compression.ZipArchiveMode]::Create); foreach ($q in $f) { $e = $z.CreateEntry($q[0], 'NoCompression').Open(); $e.Write($q[1], 0, $q[1].Length); $e.Close() }; $z.Dispose(); $s.Close() }
function B($t) { ,[Text.Encoding]::UTF8.GetBytes($t) }
function Suma([byte[]]$b) { ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)) -replace '-', '').ToLower() }
function Alt($n, $s) { $b = New-Object byte[] $n; (New-Object Random $s).NextBytes($b); ,$b }
function Nou($nume) { $script:Fals = "$Lucru\$nume.fals"; $script:Arh = "$Lucru\$nume arhiva"; New-Item -ItemType Directory -Force $Fals | Out-Null; $env:FALS = $Fals; $script:Lst = @(); $script:Ast = @() }
function Pune($id, $nume, $f, $expira = '2027-03-01T00:00:00Z', $expirat = $false, $dublura = $null, $pachet = $null) {
    Zip "$Fals\$id.zip" $f; $b = [IO.File]::ReadAllBytes("$Fals\$id.zip"); $script:Lst += [pscustomobject]@{ id = $id; name = $nume; size_in_bytes = $b.Length; digest = "sha256:$(Suma $b)"; expired = $expirat; created_at = '2026-12-25T10:00:00Z'; expires_at = $expira; workflow_run = @{ id = 7 } }
    if ($nume -ne 'github-pages') { $q = [ordered]@{ artefact = "$id"; sha256 = (Suma $b); nume = $nume; octeti = $b.Length; rulare = '7'; creat = '2026-12-25T10:00:00Z'; expira = $expira }; if ($dublura) { $q.dublura_a = "$dublura" }; if ($pachet) { $q.conservat_in = @{ artefact = "$($pachet[0])"; fisier = $pachet[1] } }; $script:Ast += [pscustomobject]$q }
    Lista }
function Lista { [IO.File]::WriteAllText("$Fals\lista.json", (@{ total_count = @($script:Lst).Count; artifacts = @($script:Lst) } | ConvertTo-Json -Depth 5)); Asteapta }
function Asteapta { $b = [Text.Encoding]::UTF8.GetBytes((@{ schema = 1; depozit = 'Ionutbordeianu/harti-observatii'; numar = @($script:Ast).Count; artefacte = @($script:Ast) } | ConvertTo-Json -Depth 5)); [IO.File]::WriteAllBytes("$Lucru\prog\asteptate.json", $b); [IO.File]::WriteAllText($Prog, ($Sursa -replace "SumaAsteptate = '[0-9a-f]{64}'", "SumaAsteptate = '$(Suma $b)'")) }
function Ruleaza { $ErrorActionPreference = "Continue"; $script:iesire = @(& powershell -NoProfile -ExecutionPolicy Bypass -File $Prog -Dosar $Arh @args 2>&1 | ForEach-Object { "$_" }); $script:cod = $LASTEXITCODE }
function Registru { if (-not (Test-Path "$Arh\REGISTRU.json")) { return @() }; (Get-Content -Raw -Encoding UTF8 "$Arh\REGISTRU.json" | ConvertFrom-Json).artefacte }
function Rand($id) { @(Registru | Where-Object { $_.artefact -eq "$id" })[0] }
function Mani($f) { $t = (($f | ForEach-Object { "$(Suma $_[1])  $($_[0])" }) -join "`n") + "`n"; ,@(, @('SHA256SUMS.txt', (B $t))) }
function Amprenta($d) { if (Test-Path $d) { (Get-ChildItem $d -Recurse -Force | Sort-Object FullName | ForEach-Object { "$($_.FullName)|$($_.Length)|$($_.LastWriteTimeUtc.Ticks)" }) -join "`n" } else { 'absent' } }
$unu = @(, @('a.txt', (B 'unu'))); $doi = @(@('a.txt', (B 'unu')), @('d/b.txt', (B 'doi')))

$ErrorActionPreference = 'Continue'
Nou 'baza'; Pune 101 'copie_evaluare' ($doi + (Mani $doi)); Pune 102 'poze' $unu '2027-01-08T00:00:00Z'; Pune 103 'github-pages' $unu
Ruleaza -NumaiInventar; Ok 'NumaiInventar nu creeaza nimic' ((Amprenta $Arh) -eq 'absent' -and $cod -eq 1 -and ($iesire -join ' ') -match 'Numai inventar: nu s-a scris')
Ruleaza; $x = Rand 101; Ok 'aduce tot, verifica, iese cu 0' ($cod -eq 0 -and $x.local -eq 'sha bun' -and $x.manifest_intern -eq 'componente bune: 2' -and $x.restaurare -eq 'neprobata' -and @(Registru).Count -eq 2)
Ok 'expira mai devreme, vine primul; pozele nu sunt excluse' (((Get-Content "$Fals\apeluri.txt" | Select-String '/zip')[0] -match '/102/') -and (Rand 102).local -eq 'sha bun')
Ok 'fara manifest intern: marcat exact, nu "bun"' ((Rand 102).manifest_intern -eq 'fara manifest intern')
$i = Amprenta $Arh; Ruleaza -NumaiInventar; Ok 'NumaiInventar nu schimba nimic intr-o arhiva existenta' ((Amprenta $Arh) -eq $i -and $cod -eq 0)
Set-Content "$Arh\al_meu.txt" 'personal'; $z = @(Get-Content "$Fals\apeluri.txt" | Select-String '/zip').Count; Ruleaza; Ok 'a doua oara nu mai descarca; fisierul strain ramane' (@(Get-Content "$Fals\apeluri.txt" | Select-String '/zip').Count -eq $z -and (Get-Content "$Arh\al_meu.txt") -eq 'personal' -and ($iesire -join ' ') -match 'straine, neatinse: 1')
$script:Lst = @($script:Lst | Where-Object { $_.id -ne 102 }); $script:Lst[0].expired = $true; Lista; Ruleaza -NumaiNume 'altceva'; $x = Rand 102; $c = Import-Csv "$Arh\INVENTAR.csv"
Ok 'disparut si expirat pe GitHub, rulare cu filtru: dovada ramane' ($cod -eq 0 -and $x.github -eq 'disparut' -and $x.local -eq 'sha bun' -and (Rand 101).github -eq 'expirat' -and @($c).Count -eq 2 -and @($x.istoric).Count -ge 3)
$p = "$Arh\$($x.cale)"; $b = [IO.File]::ReadAllBytes($p); $b[20] = $b[20] -bxor 1; [IO.File]::WriteAllBytes($p, $b); Ruleaza; Ok 'fisier local stricat, disparut de pe GitHub: GOL, fisierul neatins' ($cod -eq 1 -and (Rand 102).local -eq 'NEPOTRIVIT' -and (Suma ([IO.File]::ReadAllBytes($p))) -eq (Suma $b) -and ($iesire -join ' ') -match 'GOL: poze 102')
$r = [IO.File]::ReadAllBytes("$Arh\REGISTRU.json"); [IO.File]::WriteAllText("$Arh\REGISTRU.json", '{"schema":1,'); $i = Amprenta $Arh; Ruleaza; Ok 'registru stricat: se opreste, nimic scris' ($cod -eq 6 -and (Amprenta $Arh) -eq $i)
$j = [Text.Encoding]::UTF8.GetString($r) | ConvertFrom-Json; $j.artefacte = @($j.artefacte)[0..0]; [IO.File]::WriteAllText("$Arh\REGISTRU.json", ($j | ConvertTo-Json -Depth 8)); Ruleaza; Ok 'registru cu randuri pierdute: se opreste' ($cod -eq 6)
$j = [Text.Encoding]::UTF8.GetString($r) | ConvertFrom-Json; $j.artefacte[0].cale = '..\..\x_1.zip'; [IO.File]::WriteAllText("$Arh\REGISTRU.json", ($j | ConvertTo-Json -Depth 8)); Ruleaza; Ok 'registru cu cale in afara arhivei: se opreste' ($cod -eq 6)
[IO.File]::WriteAllBytes("$Arh\REGISTRU.json", $r); New-Item -ItemType File "$Fals\cade" | Out-Null; $i = Amprenta $Arh; Ruleaza; Ok 'GitHub nu raspunde: nimic scris, nimic declarat disparut' ($cod -eq 4 -and (Amprenta $Arh) -eq $i)

Nou 'manifest'; $v = B 'unu'
Pune 201 'gol' ($unu + , @('SHA256SUMS.txt', (B "`n"))); Pune 202 'lipsa' ($unu + (Mani $doi)); Pune 203 'inplus' ($doi + (Mani $unu)); Pune 204 'gresit' (@(, @('a.txt', (B 'alt'))) + (Mani $unu)); Pune 205 'repetat' ($unu + , @('SHA256SUMS.txt', (B "$(Suma $v)  a.txt`n$(Suma $v)  a.txt`n")))
Pune 206 'linie' ($unu + , @('SHA256SUMS.txt', (B "$(Suma $v)  a.txt`nabc`n"))); Pune 207 'cale' ($unu + , @('SHA256SUMS.txt', (B "$(Suma $v)  ../a.txt`n"))); Pune 208 'dublu_in_zip' (@(@('a.txt', $v), @('a.txt', $v)) + (Mani $unu))
Ruleaza; $m = 201..208 | ForEach-Object { (Rand $_).manifest_intern }; $script:iesire += $m; Ok 'manifest gol, incomplet, in plus, nepotrivit, repetat, nevalid, cale straina, nume repetat' ($cod -eq 1 -and $m[0] -eq 'manifest gol' -and $m[1] -like 'incomplet: lipseste*' -and $m[2] -like 'incomplet:*nu este in manifest' -and $m[3] -like 'nepotrivit*' -and $m[4] -like 'manifest cu nume repetat*' -and $m[5] -eq 'manifest cu linii nevalide' -and $m[6] -like 'manifest cu cale nepermisa*' -and $m[7] -like 'nume repetat in arhiva*')

Nou 'nume'; Pune 301 '..\..\afara' $unu; Pune 302 'CON' $unu; Pune 303 'a b&calc' $unu; Pune 304 'punct.' $unu; Ruleaza; Ok 'nume neobisnuite: raman in arhiva' ($cod -eq 0 -and @(Get-ChildItem "$Arh\_alt_nume" -Filter *.zip).Count -eq 4 -and @(Get-ChildItem $Arh -Directory).Count -eq 1)

Nou 'reluare'; $mare = @(, @('m.bin', (Alt 3000000 1))); Pune 401 'm' $mare; [IO.File]::WriteAllText("$Fals\401.mod", 'taie:1000000'); Ruleaza; $ap = Get-Content "$Fals\apeluri.txt" | Select-String '/zip'
Ok 'intrerupere: reia cu Range de la octetul ajuns' ($cod -eq 0 -and $ap.Count -eq 2 -and $ap[1] -match 'bytes=1000000-' -and (Rand 401).local -eq 'sha bun' -and @(Get-ChildItem $Arh -Recurse -Filter *.part).Count -eq 0)
foreach ($t in @(@('farareluare', 'Range ignorat'), @('', 'inceput stricat'))) {
    Nou "part$($t[0])"; Pune 402 'm' $mare; if ($t[0]) { [IO.File]::WriteAllText("$Fals\402.mod", $t[0]) }; $s = $script:Lst[0].digest.Substring(7); New-Item -ItemType Directory "$Arh\m" | Out-Null; $o = [IO.File]::ReadAllBytes("$Fals\402.zip"); $q = New-Object byte[] 500000; if ($t[0]) { [Array]::Copy($o, $q, 500000) }
    [IO.File]::WriteAllBytes("$Arh\m\20261225_402.zip.$($s.Substring(0, 12)).part", $q); Ruleaza; Ok "$($t[1]): o ia de la zero si termina corect" ($cod -eq 0 -and (Rand 402).local -eq 'sha bun' -and (Suma ([IO.File]::ReadAllBytes("$Arh\m\20261225_402.zip"))) -eq $s) }
Nou 'preamare'; Pune 403 'm' $mare; [IO.File]::WriteAllText("$Fals\403.mod", 'mare'); Ruleaza; Ok 'raspuns mai mare decat anuntat: oprit, nimic acceptat' ($cod -eq 1 -and (Rand 403).local -eq 'lipseste' -and (Get-ChildItem $Arh -Recurse -Filter *.part).Length -eq 0)

Nou 'limita'; Pune 501 'a' @(, @('m', (Alt 20000000 1))) '2027-01-01T00:00:00Z'; Pune 502 'b' @(, @('m', (Alt 20000000 2))) '2027-02-01T00:00:00Z'; Ruleaza -Limita 6e7 -Curatare 4e7 -Avertizare 1e7
$o = (Get-ChildItem $Arh -Recurse -File | Measure-Object Length -Sum).Sum; Ok 'limita totala, cu metadate cu tot' ($cod -eq 1 -and (Rand 501).local -eq 'sha bun' -and (Rand 502).local -eq 'lipseste' -and $o -le 6e7 -and ($iesire -join ' ') -match 'BLOCAT')
Nou 'plin'; Pune 503 'a' $unu; $u = (New-Object IO.DriveInfo $Lucru.Substring(0, 1)).AvailableFreeSpace; Ruleaza -Liber ($u - 5e6); Ok 'disc aproape plin: nici dosar, nici registru, nici tabel' ($cod -eq 8 -and (Amprenta $Arh) -eq 'absent')
Ruleaza -Liber ($u - 4.5e7); $m = $cod; $script:Lst = @(); $script:Ast = @(); Pune 504 'b' @(, @('m', (Alt 20000000 3))); Ruleaza -Liber ((New-Object IO.DriveInfo $Lucru.Substring(0, 1)).AvailableFreeSpace - 4.5e7); Ok 'spatiu liber minim: transferul refuzat, registrul scris din rezerva' ($m -eq 0 -and $cod -eq 1 -and (Rand 504).local -eq 'lipseste' -and (Test-Path "$Arh\INVENTAR.csv"))
Nou 'praguri'; Pune 505 'a' $unu; $k = foreach ($q in @('-Limita', '2e11'), @('-Liber', '1e9'), @('-Curatare', '7e10'), @('-Curatare', '9.5e10'), @('-Avertizare', '8.5e10'), @('-Avertizare', '0'), @('-Depozit', 'a/b&calc'), @('-Depozit', 'a')) { Ruleaza @q; $cod }; Ok 'praguri mai largi sau depozit nevalid: refuz' (($k -join ',') -eq '2,2,2,2,2,2,2,2' -and (Amprenta $Arh) -eq 'absent')

Nou 'doua'; Pune 601 'a' @(, @('m', (Alt 4000000 1))); [IO.File]::WriteAllText("$Fals\601.mod", 'incet'); $a1 = $Arh
$p1 = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Prog"" -Dosar ""$a1"""; $h = $p1.Handle; for ($q = 0; $q -lt 200 -and -not (Test-Path "$a1\a"); $q++) { Start-Sleep -Milliseconds 100 }
Ruleaza; $c1 = $cod; $Arh = "$Lucru\alta arhiva"; Ruleaza; $c2 = $cod; $p1.WaitForExit(); $Arh = $a1; Ok 'doua porniri: a doua refuza, si pentru alt dosar de pe aceeasi partitie' ($c1 -eq 7 -and $c2 -eq 7 -and $p1.ExitCode -eq 0 -and (Rand 601).local -eq 'sha bun' -and -not (Test-Path "$Lucru\alta arhiva"))
[IO.File]::WriteAllText("$Fals\601.mod", 'incet'); $Arh = "$Lucru\omorata"; $p1 = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Prog"" -Dosar ""$Arh"""; for ($q = 0; $q -lt 200 -and -not (Test-Path "$Arh\a"); $q++) { Start-Sleep -Milliseconds 100 }; Start-Sleep 3; & taskkill /T /F /PID $p1.Id | Out-Null
Start-Sleep 1; Ruleaza; Ok 'proces omorat la mijloc: urmatorul reia si termina' ($cod -eq 0 -and (Rand 601).local -eq 'sha bun' -and ($iesire -join ' ') -match 'reiau de la octetul')

Nou 'legatura'; Pune 701 'a' $unu; New-Item -ItemType Directory "$Lucru\tinta" -Force | Out-Null; New-Item -ItemType Directory $Arh | Out-Null; & cmd /c mklink /J "$Arh\a" "$Lucru\tinta" | Out-Null; Ruleaza; $c1 = $cod; Ok 'junction in arhiva: refuz, nimic scris prin ea' ($c1 -eq 5 -and @(Get-ChildItem "$Lucru\tinta").Count -eq 0)
$Arh = "$Arh\a\sub"; Ruleaza; Ok 'arhiva pusa printr-un junction: refuz' ($cod -eq 5); $Arh = "$Lucru\..\$($Lucru.Substring(3))\canonic\..\canonic2"; Ruleaza; Ok 'cale necanonica: folosita forma canonica' ($cod -eq 0 -and (Test-Path "$Lucru\canonic2\REGISTRU.json")); $Arh = $Lucru.Substring(0, 3); Ruleaza; Ok 'radacina partitiei: refuz' ($cod -eq 2)

Nou 'dubluri'; Pune 17834372778 'copie_evaluare' $unu; Pune 17835077627 'copie_evaluare' $unu '2027-01-01T00:00:00Z' $false 17834372778; Ruleaza; Ok 'dublura dovedita se sare numai dupa exemplarul ei' ($cod -eq 0 -and (Rand 17834372778).local -eq 'sha bun' -and (Rand 17835077627).local -eq 'lipseste')
Nou 'dubluri2'; Pune 17834372778 'copie_evaluare' $unu; [IO.File]::WriteAllText("$Fals\17834372778.zip", 'stricat'); Pune 17835077627 'copie_evaluare' $unu '2027-03-01T00:00:00Z' $false 17834372778; [IO.File]::WriteAllText("$Fals\17834372778.zip", 'stricat'); Ruleaza; Ok 'exemplarul pastrat lipseste: dublura se aduce' ($cod -eq 1 -and (Rand 17835077627).local -eq 'sha bun')

# ===== B44-P5: discuri fizice, confirmari, coduri de iesire
$ast = [Management.Automation.Language.Parser]::ParseInput($Sursa, [ref]$null, [ref]$null); foreach ($n in 'Disc-Fizic', 'De-Ce-Nu-Sunt-Distincte') { Invoke-Expression $ast.Find({ param($q) $q -is [Management.Automation.Language.FunctionDefinitionAst] -and $q.Name -eq $n }, $true).Extent.Text }
$lit = $Lucru.Substring(0, 1); $dD = Disc-Fizic $lit; $dC = Disc-Fizic 'C'; Write-Host "discuri reale: $lit = $($dD | ConvertTo-Json -Compress); C = $($dC | ConvertTo-Json -Compress)"; $real = (De-Ce-Nu-Sunt-Distincte $dD $dC) -eq ''
& {      # numai aici, cu Get-Partition si Get-Disk imitate: alcatuiri pe care rulatorul nu le are
    $script:P = @{ E = 1; F = 1; G = 2; H = 3; I = 4; J = 5; K = 6; L = 7 }; $script:Q = @{ 1 = @('NVMe', 'eui.0025388B', 'S1'); 2 = @('USB', '50014EE2B', 'S2'); 3 = @('File Backed Virtual', '600224801', 'S3'); 4 = @('USB', '', 'S4'); 5 = @('USB', '0000000000', 'S5'); 6 = @('USB', '50014EE2C', 'S1'); 7 = @('USB', '50014EE2B', 'S7') }
    function Get-Partition { param($DriveLetter, $ErrorAction) if (-not $script:P.ContainsKey([string]$DriveLetter)) { throw 'nu exista' }; [pscustomobject]@{ DiskNumber = $script:P[[string]$DriveLetter] } }
    function Get-Disk { param($Number, $ErrorAction) $q = $script:Q[[int]$Number]; [pscustomobject]@{ BusType = $q[0]; UniqueId = $q[1]; SerialNumber = $q[2] } }
    $v = foreach ($q in 'F', 'G', 'H', 'I', 'J', 'K', 'Z') { [int]((De-Ce-Nu-Sunt-Distincte (Disc-Fizic 'E') (Disc-Fizic $q)) -eq '') }; $script:iesire = @("$v"); Ok 'numai alt disc fizic este al doilea suport: nu aceeasi partitie, disc virtual, fara identitate, aceeasi serie, litera inexistenta' (($v -join '') -eq '0100000' -and (De-Ce-Nu-Sunt-Distincte (Disc-Fizic 'G') (Disc-Fizic 'L')) -ne '')
}
Nou 'disc virtual'; Pune 801 'a' $unu; $vhd = "$Lucru\v.vhdx"; [IO.File]::WriteAllText("$Lucru\d.txt", "create vdisk file=""$vhd"" maximum=300 type=expandable`nselect vdisk file=""$vhd""`nattach vdisk`ncreate partition primary`nformat fs=ntfs quick`nassign letter=V`n"); & diskpart /s "$Lucru\d.txt" | Out-Null
if (Test-Path 'V:\') { Ruleaza -Suport2 'V:\s'; Ok 'disc virtual aflat chiar pe discul arhivei: refuzat, nimic scris' ($cod -eq 2 -and (Amprenta $Arh) -eq 'absent' -and -not (Test-Path 'V:\s')) } else { Ok 'discul virtual de proba s-a creat' $false }
Ruleaza -Suport2 "$Lucru\alt"; Ok 'al doilea suport pe aceeasi partitie: refuz' ($cod -eq 2 -and (Amprenta $Arh) -eq 'absent')
$S2 = "C:\suport2_$PID"; $k = @(, @('k', (B 'pastrat')))
Nou 'suport'; Pune 802 'copie_evaluare' $k; Pune 803 'copie_evaluare' $k '2027-01-01T00:00:00Z' $false 802; Ruleaza -Suport2 $S2; function Dovada { Get-Content -Raw "$Arh\DOVADA_STERGERE.json" | ConvertFrom-Json }
if (-not $real) { Ok 'rulatorul nu are doua discuri fizice dovedite: al doilea suport este refuzat' ($cod -eq 2) } else {
    Ok 'al doilea suport bun: dovada indeplinita, cu ambele discuri' ($cod -eq 0 -and (Rand 802).suport2 -eq 'bun' -and (Dovada).stare -eq 'indeplinita' -and (Dovada).disc_arhiva.unic -ne (Dovada).disc_suport2.unic -and @((Dovada).conditii)[0].pastrat -eq '802')
    Ruleaza; Ok 'o pornire fara al doilea suport nu pastreaza confirmarea veche si anuleaza dovada' ($cod -eq 0 -and (Rand 802).suport2 -eq 'neverificat acum' -and (Dovada).stare -like 'ANULATA*' -and ($iesire -join ' ') -match 'Al doilea exemplar NU a fost verificat')
    $p = "$S2\$((Rand 802).cale)"; [IO.File]::WriteAllText($p, 'stricat'); Ruleaza -Suport2 $S2; Ok 'exemplar stricat pe al doilea suport: cod 1, dovada neindeplinita, fisierul neatins' ($cod -eq 1 -and (Rand 802).suport2 -eq 'NEPOTRIVIT' -and (Dovada).stare -eq 'NEINDEPLINITA' -and [IO.File]::ReadAllText($p) -eq 'stricat')
    New-Item -ItemType Directory "$Lucru\tinta2" -Force | Out-Null; $S3 = "C:\suport3_$PID"; New-Item -ItemType Directory $S3 | Out-Null; & cmd /c mklink /J "$S3\copie_evaluare" "$Lucru\tinta2" | Out-Null; Ruleaza -Suport2 $S3; Ok 'legatura pe al doilea suport: refuz, nimic scris prin ea' ($cod -eq 5 -and @(Get-ChildItem "$Lucru\tinta2").Count -eq 0)
    Nou 'blocaj2'; Pune 804 'a' @(, @('m', (Alt 4000000 1))); [IO.File]::WriteAllText("$Fals\804.mod", 'incet'); $a1 = $Arh; $p1 = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Prog"" -Dosar ""$a1"" -Suport2 ""$S2 b"""; $h = $p1.Handle; for ($q = 0; $q -lt 200 -and -not (Test-Path "$a1\a"); $q++) { Start-Sleep -Milliseconds 100 }
    $Arh = "C:\arhiva_$PID"; Ruleaza; $c1 = $cod; $p1.WaitForExit(); Ok 'al doilea suport este blocat cat timp se scrie: alta pornire pe el refuza' ($c1 -eq 7 -and $p1.ExitCode -eq 0 -and -not (Test-Path $Arh)); $Arh = $a1 }
Nou 'restaurare'; Pune 805 'copie_completa' ($unu + , (Mani $unu)[0]); Ruleaza -Restaurare; Ok 'restaurare esuata: cod 1, nu succes' ($cod -eq 1 -and (Rand 805).restaurare -eq 'ESUATA' -and ($iesire -join ' ') -match 'NEINDEPLINIT: restaurare 805')
Nou 'restaurare0'; Pune 806 'a' $unu; Ruleaza -Restaurare; Ok 'restaurare ceruta, dar fara nicio copie completa: cod 1' ($cod -eq 1); $z = $env:PATH; $env:PATH = "$Lucru\bin;C:\Windows\System32;C:\Windows\System32\WindowsPowerShell\v1.0"; Nou 'restaurare1'; Pune 807 'copie_completa' $unu; Ruleaza -Restaurare; $env:PATH = $z; Ok 'fara Python: neprobata, cod 1' ($cod -eq 1 -and (Rand 807).restaurare -like 'neprobata*')

# ===== B44-P6: spatiul scade in timpul descarcarii
Nou 'scade'; Pune 901 'm' @(, @('m', (Alt 60000000 9))); [IO.File]::WriteAllText("$Fals\901.mod", 'potrivit'); $u = (New-Object IO.DriveInfo $lit).AvailableFreeSpace; $prag = $u - 33554432 - 75000000
$p1 = Start-Process powershell -PassThru -WindowStyle Hidden -RedirectStandardOutput "$Lucru\scade.txt" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Prog"" -Dosar ""$Arh"" -Liber $prag"; $h = $p1.Handle; $f = $null; for ($q = 0; $q -lt 600 -and -not ($f -and $f.Length -gt 4000000); $q++) { Start-Sleep -Milliseconds 50; $f = Get-ChildItem $Arh -Recurse -Filter *.part -ErrorAction SilentlyContinue | Select-Object -First 1; if ($f) { $f = New-Object IO.FileInfo $f.FullName } }
& fsutil file createnew "$Lucru\altprogram.bin" 40000000 | Out-Null; $p1.WaitForExit(); $script:iesire = @(Get-Content "$Lucru\scade.txt"); $f = Get-ChildItem $Arh -Recurse -Filter *.part; $l1 = (New-Object IO.DriveInfo $lit).AvailableFreeSpace; $script:iesire += "part $($f.Length); liber $l1; prag $prag"
Ok 'spatiul scade in timpul descarcarii: oprit la primul bloc, rezerva neatinsa, .part pastrat' ($p1.ExitCode -eq 1 -and ($iesire -join ' ') -match 'BLOCAT in timpul transferului' -and $f.Length -gt 4000000 -and $f.Length -lt 45000000 -and $l1 -ge $prag -and (Rand 901).local -eq 'lipseste')
Remove-Item "$Lucru\altprogram.bin"; $n0 = $f.Length; Ruleaza; Ok 'dupa ce se elibereaza loc, reia si termina' ($cod -eq 0 -and ($iesire -join ' ') -match "reiau de la octetul $n0")

# ===== B44-P7: inventar incomplet, identitati nevalide, provenienta
function Refuzat($ce, $schimba, $c = 4) { Nou "inv$script:nr"; Pune 951 'a' $unu; Pune 952 'b' $unu; Ruleaza; $i = Amprenta $Arh; $j = [IO.File]::ReadAllText("$Fals\lista.json") | ConvertFrom-Json; & $schimba $j; [IO.File]::WriteAllText("$Fals\lista.json", ($j | ConvertTo-Json -Depth 6)); Ruleaza; Ok "inventar refuzat, nimic scris: $ce" ($cod -eq $c -and (Amprenta $Arh) -eq $i) }
Refuzat 'numarul total nu se potriveste' { param($j) $j.total_count = 3 }; Refuzat 'fara numar total' { param($j) $j.PSObject.Properties.Remove('total_count') }; Refuzat 'numar total text' { param($j) $j.total_count = '2' }; Refuzat 'fara lista' { param($j) $j.artifacts = $null }
Refuzat 'acelasi ID de doua ori' { param($j) $j.artifacts[1] = $j.artifacts[0] }; Refuzat 'fara suma' { param($j) $j.artifacts[0].digest = $null }; Refuzat 'suma scurta' { param($j) $j.artifacts[0].digest = 'sha256:abc' }; Refuzat 'marime zero' { param($j) $j.artifacts[0].size_in_bytes = 0 }
Refuzat 'ID nevalid' { param($j) $j.artifacts[0].id = '../5' }; Refuzat 'fara nume' { param($j) $j.artifacts[0].PSObject.Properties.Remove('name') }; Refuzat 'fara rulare' { param($j) $j.artifacts[0].workflow_run = $null }; Refuzat 'stare de expirare necunoscuta' { param($j) $j.artifacts[0].expired = 'nu' }
Refuzat 'acelasi ID, alta suma' { param($j) $j.artifacts[0].digest = 'sha256:' + ('a' * 64) }; Refuzat 'acelasi ID, alt nume' { param($j) $j.artifacts[0].name = 'altul' }
Nou 'lista'; Pune 953 'a' $unu; [IO.File]::AppendAllText("$Lucru\prog\asteptate.json", ' '); Ruleaza; Ok 'asteptate.json modificat: refuz' ($cod -eq 6 -and (Amprenta $Arh) -eq 'absent')
Nou 'gol'; Pune 954 'a' $unu; Pune 955 'b' $unu; $script:Lst = @($script:Lst[0]); Lista; Ruleaza; Ok 'asteptat, dar disparut inainte de prima pornire: GOL, nu succes' ($cod -eq 1 -and (Rand 955).github -eq 'disparut' -and ($iesire -join ' ') -match 'GOL: b 955')
Nou 'dublura falsa'; Pune 956 'copie_evaluare' $unu; Pune 957 'copie_evaluare' $unu '2027-01-01T00:00:00Z' $false 956; $script:Lst[1].digest = 'sha256:' + ('b' * 64); Lista; Ruleaza; Ok 'ID de dublura cu alta suma: refuz, nu se sare' ($cod -eq 4 -and (Amprenta $Arh) -eq 'absent')
foreach ($t in 'bun', 'alt continut', 'pachet lipsa') {      # originalul a expirat inainte de prima pornire; exista numai in pachet
    Nou "pachet $t"; $r = "$Fals\r.zip"; Zip $r $k; $b = [IO.File]::ReadAllBytes($r); $in = @(, @('captura_961.zip', $(if ($t -eq 'alt continut') { B 'altceva' } else { $b }))); Pune 960 'exemplare_pastrate' ($in + , (Mani $in)[0]); Pune 961 'captura' $k '2026-12-28T00:00:00Z' $false $null @(960, 'captura_961.zip'); Pune 962 'captura' $k '2026-12-28T00:00:00Z' $false 961
    if ($t -eq 'pachet lipsa') { $script:Lst = @() } else { $script:Lst = @($script:Lst[0]) }; Lista; Ruleaza; $x = Rand 961
    if ($t -eq 'bun') { Ok 'original expirat, dovedit in pachet, cu provenienta' ($cod -eq 0 -and $x.github -eq 'disparut' -and $x.local -eq 'lipseste' -and $x.acoperire -eq 'in pachetul 960: captura_961.zip' -and (Rand 962).acoperire -eq 'continut identic cu 961' -and (Import-Csv "$Arh\INVENTAR.csv" | Where-Object { $_.artefact -eq '961' }).acoperire -like 'in pachetul*') }
    else { Ok "pachet: $t => GOL, cod 1" ($cod -eq 1 -and $x.acoperire -eq '' -and ($iesire -join ' ') -match 'GOL: captura 961') } }
[IO.File]::WriteAllText("$Lucru\d.txt", "select vdisk file=""$vhd""`ndetach vdisk`n"); & diskpart /s "$Lucru\d.txt" | Out-Null
foreach ($q in 'arhiva_e.ps1', 'vezi_disc.ps1') { $w = Get-Content -Raw "$Aici\$q"; Ok "${q}: nimic nu sterge" ($w -notmatch '(?i)Remove-Item|\.Delete\(|\brmdir\b|\bdel\b|\berase\b') }
$w = Get-Content -Raw "$Aici\vezi_disc.ps1"; Ok 'vezi_disc nu scrie nimic' ($w -notmatch '(?i)Set-Content|Out-File|Add-Content|New-Item|WriteAll|Copy-Item|Move-Item|Tee-Object|>\s*[\$"]'); $x0 = Get-ChildItem "$Lucru" -Recurse -File | Measure-Object Length -Sum; $z = & powershell -NoProfile -ExecutionPolicy Bypass -File "$Aici\vezi_disc.ps1" -Partitie $Lucru.Substring(0, 1); $script:iesire = @($z); $x1 = Get-ChildItem "$Lucru" -Recurse -File | Measure-Object Length -Sum; Ok 'vezi_disc: arata spatiul si dosarele, nimic schimbat' ($LASTEXITCODE -eq 0 -and ($z -join ' ') -match 'liber .* GB' -and ($z -join ' ') -match 'Nu s-a scris' -and $x0.Count -eq $x1.Count -and $x0.Sum -eq $x1.Sum); $z | ForEach-Object { Write-Host "VD| $_" }
$t = Get-Content -Raw "$Aici\arhiva_e.ps1"; Ok 'nicio comanda de stergere in program' ($t -notmatch '(?i)Remove-Item|\.Delete\(|\brmdir\b|\bdel\b|\berase\b|-X\s*DELETE|--method (?!GET)|Clear-Content')
Write-Host "REZULTAT: $script:nr teste, $script:rele rele"; exit [int]($script:rele -gt 0)
