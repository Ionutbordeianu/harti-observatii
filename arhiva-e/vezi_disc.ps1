# Numai citeste: spatiul de pe partitie, discul fizic si ce dosare sunt pe ea. Nu scrie si nu sterge nimic; nu deschide continutul fisierelor.
param([string]$Partitie = 'D')
$ErrorActionPreference = 'Stop'; if ($Partitie -notmatch '\A[A-Za-z]:?\\?\z') { Write-Host 'Litera nepermisa.'; exit 2 }; $l = $Partitie.Substring(0, 1).ToUpper()
$u = New-Object IO.DriveInfo "${l}:\"; if (-not $u.IsReady) { Write-Host "Partitia ${l}: nu este disponibila."; exit 2 }
$g = { param($x) '{0:N1} GB' -f ($x / 1e9) }
Write-Host "Partitia ${l}: ($($u.DriveFormat)): total $(& $g $u.TotalSize), liber $(& $g $u.AvailableFreeSpace); raman pentru arhiva, cu 20 GB liberi: $(& $g ([Math]::Max([double]0, $u.AvailableFreeSpace - 20e9)))"
try { $d = Get-Partition -DriveLetter $l | Get-Disk; Write-Host "Disc fizic: $($d.FriendlyName), $($d.BusType), stare $($d.HealthStatus)" } catch { Write-Host 'Discul fizic nu poate fi identificat.' }
Write-Host ''; Write-Host '   Marime   Fisiere  Necitite  Cel mai nou   Dosar'
foreach ($x in @(Get-ChildItem -LiteralPath "${l}:\" -Directory -Force -ErrorAction SilentlyContinue | Sort-Object Name)) {
    if ($x.Name -in '$RECYCLE.BIN', 'System Volume Information') { continue }
    if ($x.Attributes -band [IO.FileAttributes]::ReparsePoint) { Write-Host ('{0,9} {1,9} {2,9}  {3,-12}  {4}' -f '-', '-', '-', 'legatura', $x.Name); continue }
    $e = @(); $f = @(Get-ChildItem -LiteralPath $x.FullName -Recurse -File -Force -ErrorAction SilentlyContinue -ErrorVariable e); $s = [double]0; $n = [DateTime]::MinValue
    foreach ($q in $f) { $s += $q.Length; if ($q.LastWriteTime -gt $n) { $n = $q.LastWriteTime } }
    Write-Host ('{0,9} {1,9} {2,9}  {3,-12}  {4}' -f (& $g $s), $f.Count, @($e).Count, $(if ($f.Count) { $n.ToString('yyyy-MM-dd') } else { '-' }), $x.Name)
}
Write-Host ''; Write-Host 'Nu s-a scris si nu s-a sters nimic.'
