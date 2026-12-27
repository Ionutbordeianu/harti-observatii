# Teste pentru arhiva_e.ps1, cu un gh imitat (test-only) si date sintetice. Ruleaza pe Windows PowerShell 5.1:  -Lucru D:\t
param([string]$Lucru = 'D:\t')
$ErrorActionPreference = 'Stop'; $Aici = $PSScriptRoot; $script:n = 0; $script:rele = 0
New-Item -ItemType Directory -Force "$Lucru\bin" | Out-Null
Add-Type -OutputAssembly "$Lucru\bin\gh.exe" -OutputType ConsoleApplication -TypeDefinition @'
using System; using System.IO; using System.Text.RegularExpressions; using System.Threading;
class P { static int Main(string[] a) {
 string d = Environment.GetEnvironmentVariable("FALS"), t = string.Join(" ", a); Stream o = Console.OpenStandardOutput();
 for (int i = 0; i < 20; i++) try { File.AppendAllText(d + "\\apeluri.txt", t + "\n"); break; } catch (IOException) { Thread.Sleep(20); }
 if (t.Contains("per_page=")) { if (File.Exists(d + "\\cade")) return 1; byte[] j = File.ReadAllBytes(d + "\\lista.json"); if (!t.EndsWith("page=1")) j = System.Text.Encoding.UTF8.GetBytes("{\"artifacts\":[]}"); o.Write(j, 0, j.Length); return 0; }
 string id = Regex.Match(t, "artifacts/([0-9]+)/zip").Groups[1].Value; byte[] b = File.ReadAllBytes(d + "\\" + id + ".zip"); string f = d + "\\" + id + ".mod", mod = File.Exists(f) ? File.ReadAllText(f).Trim() : "";
 int de = 0; Match r = Regex.Match(t, "bytes=([0-9]+)-"); if (r.Success && mod != "farareluare") de = int.Parse(r.Groups[1].Value);
 int pana = b.Length; if (mod.StartsWith("taie:")) { pana = Math.Min(b.Length, de + int.Parse(mod.Substring(5))); if (de > 0) pana = b.Length; }
 for (int k = de; k < pana; k += 65536) { o.Write(b, k, Math.Min(65536, pana - k)); if (mod == "incet") Thread.Sleep(150); }
 if (mod == "mare") o.Write(b, 0, 100); o.Flush(); return pana < b.Length ? 1 : 0; } }
'@
$env:PATH = "$Lucru\bin;$env:PATH"; Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
function Ok($ce, $da) { $script:n++; if ($da) { Write-Host "OK   $ce" } else { $script:rele++; Write-Host "RAU  $ce"; if ($script:iesire) { $script:iesire | ForEach-Object { Write-Host "       | $_" } } } }
function Zip($p, $f) { $s = [IO.File]::Create($p); $z = New-Object IO.Compression.ZipArchive $s, ([IO.Compression.ZipArchiveMode]::Create); foreach ($q in $f) { $e = $z.CreateEntry($q[0], 'NoCompression').Open(); $e.Write($q[1], 0, $q[1].Length); $e.Close() }; $z.Dispose(); $s.Close() }
function B($t) { ,[Text.Encoding]::UTF8.GetBytes($t) }
function Suma([byte[]]$b) { ([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($b)) -replace '-', '').ToLower() }
function Alt($n, $s) { $b = New-Object byte[] $n; (New-Object Random $s).NextBytes($b); ,$b }
function Nou($nume) { $script:Fals = "$Lucru\$nume.fals"; $script:Arh = "$Lucru\$nume arhiva"; New-Item -ItemType Directory -Force $Fals | Out-Null; $env:FALS = $Fals; $script:Lst = @() }
function Pune($id, $nume, $f, $expira = '2027-03-01T00:00:00Z', $expirat = $false) {
    Zip "$Fals\$id.zip" $f; $b = [IO.File]::ReadAllBytes("$Fals\$id.zip"); $script:Lst += [pscustomobject]@{ id = $id; name = $nume; size_in_bytes = $b.Length; digest = "sha256:$(Suma $b)"; expired = $expirat; created_at = '2026-12-25T10:00:00Z'; expires_at = $expira; workflow_run = @{ id = 7 } }; Lista }
function Lista { [IO.File]::WriteAllText("$Fals\lista.json", (@{ artifacts = @($script:Lst) } | ConvertTo-Json -Depth 5)) }
function Ruleaza { $ErrorActionPreference = "Continue"; $script:iesire = @(& powershell -NoProfile -ExecutionPolicy Bypass -File "$Aici\arhiva_e.ps1" -Dosar $Arh @args 2>&1 | ForEach-Object { "$_" }); $script:cod = $LASTEXITCODE }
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
Ruleaza -Liber ($u - 4.5e7); $m = $cod; $script:Lst = @(); Pune 504 'b' @(, @('m', (Alt 20000000 3))); Ruleaza -Liber ((New-Object IO.DriveInfo $Lucru.Substring(0, 1)).AvailableFreeSpace - 4.5e7); Ok 'spatiu liber minim: transferul refuzat, registrul scris din rezerva' ($m -eq 0 -and $cod -eq 1 -and (Rand 504).local -eq 'lipseste' -and (Test-Path "$Arh\INVENTAR.csv"))
Nou 'praguri'; Pune 505 'a' $unu; $k = foreach ($q in @('-Limita', '2e11'), @('-Liber', '1e9'), @('-Curatare', '7e10'), @('-Avertizare', '0'), @('-Depozit', 'a/b&calc'), @('-Depozit', 'a')) { Ruleaza @q; $cod }; Ok 'praguri mai largi sau depozit nevalid: refuz' (($k -join ',') -eq '2,2,2,2,2,2' -and (Amprenta $Arh) -eq 'absent')

Nou 'doua'; Pune 601 'a' @(, @('m', (Alt 4000000 1))); [IO.File]::WriteAllText("$Fals\601.mod", 'incet'); $a1 = $Arh
$p1 = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Aici\arhiva_e.ps1"" -Dosar ""$a1"""; $h = $p1.Handle; for ($q = 0; $q -lt 200 -and -not (Test-Path "$a1\a"); $q++) { Start-Sleep -Milliseconds 100 }
Ruleaza; $c1 = $cod; $Arh = "$Lucru\alta arhiva"; Ruleaza; $c2 = $cod; $p1.WaitForExit(); $Arh = $a1; Ok 'doua porniri: a doua refuza, si pentru alt dosar de pe aceeasi partitie' ($c1 -eq 7 -and $c2 -eq 7 -and $p1.ExitCode -eq 0 -and (Rand 601).local -eq 'sha bun' -and -not (Test-Path "$Lucru\alta arhiva"))
[IO.File]::WriteAllText("$Fals\601.mod", 'incet'); $Arh = "$Lucru\omorata"; $p1 = Start-Process powershell -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File ""$Aici\arhiva_e.ps1"" -Dosar ""$Arh"""; for ($q = 0; $q -lt 200 -and -not (Test-Path "$Arh\a"); $q++) { Start-Sleep -Milliseconds 100 }; Start-Sleep 3; & taskkill /T /F /PID $p1.Id | Out-Null
Start-Sleep 1; Ruleaza; Ok 'proces omorat la mijloc: urmatorul reia si termina' ($cod -eq 0 -and (Rand 601).local -eq 'sha bun' -and ($iesire -join ' ') -match 'reiau de la octetul')

Nou 'legatura'; Pune 701 'a' $unu; New-Item -ItemType Directory "$Lucru\tinta" -Force | Out-Null; New-Item -ItemType Directory $Arh | Out-Null; & cmd /c mklink /J "$Arh\a" "$Lucru\tinta" | Out-Null; Ruleaza; $c1 = $cod; Ok 'junction in arhiva: refuz, nimic scris prin ea' ($c1 -eq 5 -and @(Get-ChildItem "$Lucru\tinta").Count -eq 0)
$Arh = "$Arh\a\sub"; Ruleaza; Ok 'arhiva pusa printr-un junction: refuz' ($cod -eq 5); $Arh = "$Lucru\..\$($Lucru.Substring(3))\canonic\..\canonic2"; Ruleaza; Ok 'cale necanonica: folosita forma canonica' ($cod -eq 0 -and (Test-Path "$Lucru\canonic2\REGISTRU.json")); $Arh = $Lucru.Substring(0, 3); Ruleaza; Ok 'radacina partitiei: refuz' ($cod -eq 2)

Nou 'dubluri'; Pune 17834372778 'copie_evaluare' $unu; Pune 17835077627 'copie_evaluare' $unu '2027-01-01T00:00:00Z'; Ruleaza; Ok 'dublura dovedita se sare numai dupa exemplarul ei' ($cod -eq 0 -and (Rand 17834372778).local -eq 'sha bun' -and (Rand 17835077627).local -eq 'lipseste')
Nou 'dubluri2'; Pune 17834372778 'copie_evaluare' $unu; [IO.File]::WriteAllText("$Fals\17834372778.zip", 'stricat'); Pune 17835077627 'copie_evaluare' $unu; [IO.File]::WriteAllText("$Fals\17834372778.zip", 'stricat'); Ruleaza; Ok 'exemplarul pastrat lipseste: dublura se aduce' ($cod -eq 1 -and (Rand 17835077627).local -eq 'sha bun')
if (Test-Path 'C:\') { $A2 = "C:\suport2_$PID"; Nou 'suport'; Pune 801 'a' $unu; Ruleaza -Suport2 $A2; Ok 'al doilea suport: copie verificata' ((Rand 801).suport2 -like "bun: $A2*"); Ruleaza -Suport2 "$Lucru\alt"; Ok 'al doilea suport pe aceeasi partitie: refuz' ($cod -eq 2) }
$t = Get-Content -Raw "$Aici\arhiva_e.ps1"; Ok 'nicio comanda de stergere in program' ($t -notmatch '(?i)Remove-Item|\.Delete\(|\brmdir\b|\bdel\b|\berase\b|-X\s*DELETE|--method (?!GET)|Clear-Content')
Write-Host "REZULTAT: $script:n teste, $script:rele rele"; exit [int]($script:rele -gt 0)
