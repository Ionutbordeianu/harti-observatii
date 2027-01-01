# Gaseste dosarul din care pornesc sarcinile programate si pune acolo programul nou. Nu atinge D:\Meteo_Arhiva si nu schimba sarcinile.
$ErrorActionPreference = 'Stop'
$aici = Split-Path -Parent $MyInvocation.MyCommand.Path
function Amprenta($p) { $s = [Security.Cryptography.SHA256]::Create(); try { [BitConverter]::ToString($s.ComputeHash([IO.File]::ReadAllBytes($p))) } finally { $s.Dispose() } }
$fis = 'colector_anm.py','colector_radar.py','masuri.py','copie.py','programeaza.py','verifica_actualizarea.py','surse.json','versiuni.json','masoara_compresia.py','pregateste.cmd','PORNESTE_COLECTOR.cmd','PORNESTE_RADAR.cmd','PROGRAMEAZA.cmd','OPRESTE.cmd','VEZI_RAPORT.cmd','COPIE.cmd','PROGRAMEAZA_COPIA.cmd','CITESTE.txt'
try {
  $dos = @()
  foreach ($n in 'Colector ANM Open Data','Colector radar si prognoze') {
    $t = Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
    if ($t) { $a = $t.Actions[0].Arguments; if ($a -match '^"([^"]+)"' -or $a -match '^(\S+)') { $dos += Split-Path -Parent $Matches[1] } }
  }
  $dos = @($dos | Sort-Object -Unique)
  if ($dos.Count -ne 1 -or -not (Test-Path $dos[0])) { Write-Host "Nu gasesc un singur dosar al colectorului in sarcinile programate (gasite: $($dos -join ', ')). Nu s-a schimbat nimic. Trimite o poza."; exit 2 }
  $d = $dos[0]; Write-Host "Colectorul este instalat in: $d"
  if ($env:COLECTOR_DOSAR_TXT) { [IO.File]::WriteAllText($env:COLECTOR_DOSAR_TXT, $d + "`r`n", [Text.Encoding]::Default) }
  foreach ($f in $fis) { if (-not (Test-Path (Join-Path $aici $f))) { Write-Host "Lipseste $f din dosarul nou. Dezarhiveaza din nou. Nu s-a schimbat nimic."; exit 9 } }
  if ((Resolve-Path $aici).Path -ne (Resolve-Path $d).Path) {
    $py = Join-Path $d 'mediu\Scripts\python.exe'; $stare = Join-Path $env:TEMP 'colector_inainte.json'; $cuPy = Test-Path $py
    if ($cuPy) { Write-Host 'Notez starea arhivei dinainte...'; & $py (Join-Path $aici 'verifica_actualizarea.py') inainte $stare; if ($LASTEXITCODE) { Write-Host 'Arhiva nu s-a putut citi. Nu s-a schimbat nimic. Trimite o poza.'; exit 5 } }
    $v = Join-Path $d ('varianta_veche_' + (Get-Date -Format 'yyyyMMdd_HHmmss')); New-Item -ItemType Directory $v | Out-Null
    foreach ($f in $fis) { $o = Join-Path $d $f; if (Test-Path $o) { Copy-Item $o $v } }
    foreach ($f in $fis) { Copy-Item (Join-Path $aici $f) (Join-Path $d "$f.nou") -Force }
    for ($i = 0; $i -lt 12; $i++) {      # fisierele se schimba numai cand nicio sarcina nu porneste in urmatoarele 20 s; una care lucreaza deja isi termina treaba cu programul vechi, incarcat in memorie
      $r = @('Colector ANM Open Data','Colector radar si prognoze' | ForEach-Object { Get-ScheduledTask -TaskName $_ -ErrorAction SilentlyContinue | Get-ScheduledTaskInfo } | Where-Object { $_.NextRunTime -and [Math]::Abs(($_.NextRunTime - (Get-Date)).TotalSeconds) -lt 20 -or $_.LastRunTime -and [Math]::Abs(((Get-Date) - $_.LastRunTime).TotalSeconds) -lt 10 })
      if (-not $r.Count) { break }; Start-Sleep 5
    }
    try { foreach ($f in $fis) { Move-Item (Join-Path $d "$f.nou") (Join-Path $d $f) -Force } }
    catch { foreach ($o in Get-ChildItem -LiteralPath $v -File) { Copy-Item $o.FullName $d -Force }; Write-Host "Schimbarea nu a reusit: $_. Programul vechi este pus la loc."; exit 5 }
    Write-Host "Varianta veche este pastrata in: $v ($(@(Get-ChildItem -LiteralPath $v).Count) fisiere)"
  }
  $rau = @($fis | Where-Object { (Amprenta (Join-Path $aici $_)) -ne (Amprenta (Join-Path $d $_)) })
  if ($rau.Count) { Write-Host "Nu s-au copiat corect: $($rau -join ', '). Trimite o poza."; exit 5 }
  Write-Host "ACTUALIZAT: $($fis.Count) fisiere verificate. Datele si sarcinile programate au ramas neatinse. Urmeaza raportul."
  if ($cuPy) { Write-Host 'Recitesc toata arhiva; poate dura cateva minute. Colectarea merge mai departe.'; & $py (Join-Path $d 'verifica_actualizarea.py') dupa $stare --veche $v; if ($LASTEXITCODE) { Write-Host 'Arhiva are fisiere cu probleme. Trimite o poza.' } }
} catch { Write-Host "Actualizarea nu a reusit: $_. Trimite o poza."; exit 5 }
& cmd /c "`"$d\VEZI_RAPORT.cmd`""
Write-Host ""; Write-Host "GATA. Colectorul lucreaza singur mai departe, din acelasi dosar."
exit 0
