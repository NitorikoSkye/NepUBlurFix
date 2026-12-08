# Neptunia U: Action Unleashed - supersampling toggle (F1 key, on by default)
# Usage: put this file and Install.bat next to Neptunia.exe, then double-click Install.bat.
# Makes a backup (Neptunia.exe.bak) and only patches the known Steam exe version.
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $dir "Neptunia.exe"
$bak = "$exe.bak"
$origHash = "7E16EA278B289BBC9D9013436F51FED13FAFC613765AD7DE462A11378E0CF3FC"
$newHash  = "00FD30E5CA5D981B30150CEEFC5B931DDF88C271D13C72DD1797E22BE70942D3"
function HexBytes([string]$h) { $b = New-Object byte[] ($h.Length / 2); for ($i = 0; $i -lt $b.Length; $i++) { $b[$i] = [Convert]::ToByte($h.Substring($i * 2, 2), 16) }; return ,$b }
try {
  if (-not (Test-Path $exe)) { throw "Neptunia.exe not found next to this script." }
  $h = (Get-FileHash $exe -Algorithm SHA256).Hash
  if ($h -eq $newHash) { Write-Host "Already patched. Nothing to do."; return }
  if ($h -ne $origHash) { throw "Unrecognized Neptunia.exe (SHA256 $h). Verify game files in Steam and try again." }
  $d = [IO.File]::ReadAllBytes($exe)
  $patches = @(
    @(342, "05", "06"),
    @(417, "c0", "d0"),
    @(430, "40", "00"),
    @(784, "0000000000", "2e73736161"),
    @(793, "00", "10"),
    @(797, "000000", "c02801"),
    @(801, "00", "10"),
    @(805, "0000", "f441"),
    @(820, "00", "60"),
    @(823, "00", "e0"),
    @(169975, "250d0000", "2f1d2601"),
    @(171277, "cf711700", "34192601"),
    @(171837, "ff66fdff", "d4152601"),
    @(171843, "e966fdff", "b9152601"),
    @(171916, "b066fdff", "85152601"),
    @(171922, "9a66fdff", "6a152601"),
    @(172305, "fb6a1700", "91142601"),
    @(1712912, "a1ecee8f006a008b086a006a006a0050ff5144", "e893930e019090909090909090909090909090"),
    @(1738037, "c7054cef8f0001000000", "e850310e019090909090")
  )
  foreach ($p in $patches) {
    $o = HexBytes $p[1]; $n = HexBytes $p[2]
    for ($i = 0; $i -lt $o.Length; $i++) { if ($d[$p[0] + $i] -ne $o[$i]) { throw "Byte mismatch at offset $($p[0] + $i)." } ; $d[$p[0] + $i] = $n[$i] }
  }
  $sec = New-Object byte[] 4096
  $code = HexBytes "01000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000803d01c06801007406a104c06801c3a144c47a00c3803d01c06801007406a108c06801c3a140c47a00c3817c2408000100007516837c240c70750ff7442410000000407505e805000000e9d1efd9fe60833d54697b0000754b833df83f9200017442e899ffffff89c6e8a7ffffff89c7803500c0680101b940c06801e84f56f1fe893540c06801893d44c06801a1f83f9200a354c068016840c06801e88fe8d9fe83c40461c35689cea10cc0680185c07410508b10ff5208c7050cc06801000000008b06a304c068018b4604a308c06801c60501c0680100c7054cef8f0001000000803d00c06801007452837e1401744c813d04c06801001000007740813d08c0680100100000773431c98b048e89048d24c068014183f90772f0d12524c06801d12528c06801be24c06801c60501c0680101c7054cef8f000300000089f15ee9cb55f1fe890d04c06801891508c06801c60501c0680100803d00c06801007424803d6cef8f0001741b81f900100000771381fa00100000770bd1e1d1e2c60501c0680101e95658f1fec7054cef8f0001000000803d01c0680100740ac7054cef8f0003000000c353568b35ecee8f00803d01c06801000f84ec000000c70514c0680100000000c70518c0680100000000a104c06801a31cc06801a108c06801a320c06801833d0cc068010075386a00680cc068016a006a006a00ff353cef8f00ff3508c06801ff3504c06801568b06ff507085c0790fc7050cc0680100000000e983000000c70510c06801000000006810c068016a006a006a00568b06ff504885c078646a026a00ff350cc068016a00ff3510c06801568b06ff908800000089c385db78206a006814c06801ff3510c068016a00ff350cc06801568b06ff908800000089c3a110c06801508b10ff520885db78146a006a006a006814c06801568b06ff50445e5bc36a006a006a006a00568b06ff50445e5bc3"
  [Array]::Copy($code, 0, $sec, 0, $code.Length)
  $outBytes = New-Object byte[] ($d.Length + $sec.Length)
  [Array]::Copy($d, 0, $outBytes, 0, $d.Length)
  [Array]::Copy($sec, 0, $outBytes, $d.Length, $sec.Length)
  $tmp = "$exe.tmp"
  [IO.File]::WriteAllBytes($tmp, $outBytes)
  if ((Get-FileHash $tmp -Algorithm SHA256).Hash -ne $newHash) { Remove-Item $tmp; throw "Patched file failed verification; original left untouched." }
  Copy-Item $exe $bak -Force
  Move-Item $tmp $exe -Force
  Write-Host "Done. Supersampling is on by default; press F1 in-game to toggle it (Windowed or Borderless mode). Backup saved as Neptunia.exe.bak"
} catch {
  Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
  if ("$($_.Exception)" -match "denied|UnauthorizedAccess") { Write-Host "Access denied: right-click Install.bat and choose Run as administrator." -ForegroundColor Yellow }
}
finally { Write-Host ""; Read-Host "Press Enter to close" | Out-Null }
