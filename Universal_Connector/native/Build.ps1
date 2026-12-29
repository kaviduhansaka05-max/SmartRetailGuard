$ErrorActionPreference = 'Stop'
try {
    $csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
    if (!(Test-Path -LiteralPath $csc)) { throw 'Windows .NET Framework C# compiler is missing.' }
    $source = Join-Path $PSScriptRoot 'NativeWorker.cs'
    $exe = Join-Path $PSScriptRoot 'SRGNativeWorker.exe'
    # Build a new 32-bit diagnostic executable locally. No vendor files are changed.
    & $csc /nologo /target:exe /platform:x86 /optimize+ "/out:$exe" $source
    if ($LASTEXITCODE -ne 0) { throw "Compiler returned $LASTEXITCODE" }
    $image = [IO.File]::ReadAllBytes($exe)
    if ([BitConverter]::ToUInt16($image,0) -ne 0x5a4d) { throw 'Invalid DOS header.' }
    $pe = [BitConverter]::ToInt32($image,0x3c)
    if ($pe -lt 0 -or $pe+120 -gt $image.Length) { throw 'Invalid PE offset.' }
    if ([BitConverter]::ToUInt32($image,$pe) -ne 0x4550 -or [BitConverter]::ToUInt16($image,$pe+4) -ne 0x14c) { throw 'Compiler did not produce x86 PE.' }
    $opt = $pe+24
    if ([BitConverter]::ToUInt16($image,$opt) -ne 0x10b -or [BitConverter]::ToUInt16($image,$pe+20) -lt 80) { throw 'Not a PE32 optional header.' }
    # PE32 optional-header SizeOfStackReserve and SizeOfStackCommit, in bytes.
    # This modifies ONLY the executable compiled above, never a vendor DLL or Windows.
    [Array]::Copy([BitConverter]::GetBytes([uint32]8388608),0,$image,$opt+72,4)
    [Array]::Copy([BitConverter]::GetBytes([uint32]65536),0,$image,$opt+76,4)
    [IO.File]::WriteAllBytes($exe,$image)
    $check=[IO.File]::ReadAllBytes($exe)
    if ([BitConverter]::ToUInt32($check,$opt+72) -ne 8388608 -or [BitConverter]::ToUInt32($check,$opt+76) -ne 65536) { throw 'Stack size verification failed.' }
    Write-Host 'Built x86 test executable: stack reserve = 8 MiB; initial commit = 64 KiB.'
    exit 0
} catch {
    Write-Host ('Native worker build error: '+$_.Exception.Message) -ForegroundColor Red
    exit 1
}
