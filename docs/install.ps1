# Installs the RawCheck command line and its skill for AI agents. For 64-bit Windows, no administrator rights needed.
#   irm https://paperchecker805.github.io/RawCheck/install.ps1 | iex
# Everything goes to %USERPROFILE%\.rawcheck\bin. The skill goes to .claude\skills (Claude Code) and .agents\skills (Codex and others).
# To remove it: delete those folders and take .rawcheck\bin out of your Path. Checked papers are kept in Documents\RawCheckData.
& {
    $ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'
    $version = '1.0.0'
    $sha256 = '9a91a53d3fbcdbb10ee264285f703d305b63ceebaa0ca6bf20268b211fdaf7e0'
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'RawCheck needs 64-bit Windows.' }
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $root = Join-Path $env:USERPROFILE '.rawcheck'; $bin = Join-Path $root 'bin'; $new = Join-Path $root 'new'; $zip = Join-Path $root 'download.zip'
    $from = if ($env:RAWCHECK_ZIP) { $env:RAWCHECK_ZIP } else { "https://github.com/PaperChecker805/RawCheck/releases/download/v$version/RawCheck-cli-$version.zip" }
    New-Item -ItemType Directory -Force $root | Out-Null
    Write-Host "Downloading RawCheck $version for the command line (about 86 MB) ..."
    if (Test-Path -LiteralPath $from) { Copy-Item -LiteralPath $from $zip -Force } else { Invoke-WebRequest -UseBasicParsing $from -OutFile $zip }
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) { Remove-Item $zip; throw 'The download is damaged or not the expected file. Nothing was installed.' }
    if (Test-Path $new) { Remove-Item $new -Recurse -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem; [IO.Compression.ZipFile]::ExtractToDirectory($zip, $new); Remove-Item $zip
    if (Test-Path (Join-Path $bin 'rawcheck.exe')) {
        try { & (Join-Path $bin 'rawcheck.exe') stop 2>$null | Out-Null } catch {}
        Start-Sleep 2
        try { Remove-Item $bin -Recurse -Force } catch { throw 'RawCheck is still running. Wait for it to finish, or close its window, then try again.' }
    }
    Move-Item (Join-Path $new 'rawcheck') $bin
    $skills = @(Join-Path $env:USERPROFILE '.agents\skills')
    if (Test-Path (Join-Path $env:USERPROFILE '.claude')) { $skills += Join-Path $env:USERPROFILE '.claude\skills' }
    foreach ($s in $skills) { $d = Join-Path $s 'rawcheck'; New-Item -ItemType Directory -Force $d | Out-Null; Copy-Item (Join-Path $new 'skill\*') $d -Recurse -Force }
    Remove-Item $new -Recurse -Force
    if (-not $env:RAWCHECK_NOPATH) {
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true); $path = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
        if (($path -split ';') -notcontains $bin) {
            $key.SetValue('Path', (@($path.TrimEnd(';'), $bin) | Where-Object { $_ }) -join ';', 'ExpandString')
            [Environment]::SetEnvironmentVariable('RAWCHECK_TMP', '1', 'User'); [Environment]::SetEnvironmentVariable('RAWCHECK_TMP', $null, 'User')    # tells Windows that Path has changed
        }
        $key.Close()
        if (($env:Path -split ';') -notcontains $bin) { $env:Path += ";$bin" }
    }
    Write-Host "Done: $(& (Join-Path $bin 'rawcheck.exe') version)"
    Write-Host "Skill: $($skills -join ', ')"
    Write-Host 'Try:  rawcheck check <PDF or folder>     or ask your AI to check a paper with RawCheck. Open a new terminal first.'
}
