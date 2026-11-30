[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Runtime,
    [switch] $RestartTunnel
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$runtimePath = [IO.Path]::GetFullPath($Runtime)
if (($runtimePath.TrimEnd('\') + '\').StartsWith($repo.TrimEnd('\') + '\',
        [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Use uma pasta de execução fora do repositório.'
}
$node = [IO.DirectoryInfo]::new($runtimePath)
while ($node) {
    if (Test-Path -LiteralPath (Join-Path $node.FullName '.git')) {
        throw 'O diretório de execução está dentro de um repositório Git.'
    }
    $node = $node.Parent
}
$sshPort = 22266
$dbPort = 17066
$dbInternal = 27017
$ssh = Join-Path $env:WINDIR 'System32\OpenSSH\ssh.exe'
$keygen = Join-Path $env:WINDIR 'System32\OpenSSH\ssh-keygen.exe'
$null = New-Item -ItemType Directory -Force -Path $runtimePath
$key = Join-Path $runtimePath 'client_ed25519'
$known = Join-Path $runtimePath 'known_hosts'
$config = Join-Path $runtimePath 'stack.env'
$pidFile = Join-Path $runtimePath 'tunnel.pid'
$sshLog = Join-Path $runtimePath 'tunnel.log'
$composeFile = Join-Path $repo 'compose.yaml'

if (!(Test-Path -LiteralPath $key)) {
    $info = [Diagnostics.ProcessStartInfo]::new($keygen)
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    foreach ($arg in @('-q','-t','ed25519','-N','','-C','portfolio-bi-loopback','-f',$key)) {
        $info.ArgumentList.Add($arg)
    }
    $generation = [Diagnostics.Process]::Start($info)
    $generation.WaitForExit()
    if ($generation.ExitCode -or !(Test-Path -LiteralPath "$key.pub")) { throw 'Falha ao gerar a chave SSH.' }
}
$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
function Protect-File([string] $Path) {
    & icacls.exe $Path /inheritance:r /grant:r ('*' + $sid + ':F') '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE) { throw 'Não foi possível restringir a ACL do arquivo local.' }
}
Protect-File $key
if (!(Test-Path -LiteralPath $config)) {
    $lines = @('ANALYTICS_SSH_CLIENT_PUBLIC=' + (($key + '.pub') -replace '\\','/'))
    foreach ($name in @('DB_ROOT_PASSWORD','DB_DEMO_LOADER','DB_DEMO_READER','DB_TAKEOUT_LOADER','DB_TAKEOUT_READER')) {
        $entropy = [byte[]]::new(24)
        [Security.Cryptography.RandomNumberGenerator]::Fill($entropy)
        $lines += $name + '=' + [Convert]::ToHexString($entropy).ToLowerInvariant()
    }
    [IO.File]::WriteAllLines($config, $lines)
}
Protect-File $config

$compose = @('compose','--project-directory',$repo,'--env-file',$config,'-f',$composeFile)
& docker @compose up -d --wait --wait-timeout 180
if ($LASTEXITCODE) { throw 'O Docker não preparou o banco e o gateway SSH.' }
$public = (& docker @compose exec -T gateway cat /hostkeys/ssh_host_ed25519_key.pub | Select-Object -First 1).Trim()
if ($LASTEXITCODE -or $public -notmatch '^ssh-ed25519 [A-Za-z0-9+/=]+(?: .*)?$') {
    throw 'Chave do gateway não pôde ser verificada pelo Docker.'
}
$pin = "[127.0.0.1]:$sshPort " + ($public -split ' ')[0] + ' ' + ($public -split ' ')[1]
if (Test-Path -LiteralPath $known) {
    if ((Get-Content -LiteralPath $known -Raw).Trim() -ne $pin) {
        throw 'A chave do gateway diverge da chave registrada. Verifique o volume antes de reinicializar a confiança.'
    }
} else {
    Set-Content -LiteralPath $known -Value $pin -Encoding ascii
}
if (Test-Path -LiteralPath $pidFile) {
    $oldId = [int](Get-Content -LiteralPath $pidFile -Raw)
    $old = Get-CimInstance Win32_Process -Filter "ProcessId=$oldId" -ErrorAction SilentlyContinue
    if ($old -and $old.Name -eq 'ssh.exe' -and $old.CommandLine -like "*$key*" -and
            $old.CommandLine -like "*127.0.0.1:$dbPort*") {
        if (!$RestartTunnel) {
            Write-Output "Banco disponível pelo túnel SSH em 127.0.0.1:$dbPort"
            return
        }
        Stop-Process -Id $oldId -ErrorAction Stop
        Wait-Process -Id $oldId -Timeout 5 -ErrorAction SilentlyContinue
    }
}
$opts = @(
    '-N','-T','-p',"$sshPort",'-i',('"' + $key + '"'),
    '-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
    '-o',('UserKnownHostsFile="' + $known + '"'),'-o','ExitOnForwardFailure=yes',
    '-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3','-L',
    "127.0.0.1:$($dbPort):database:$dbInternal",'analyst@127.0.0.1'
)
$proc = Start-Process -FilePath $ssh -ArgumentList $opts -RedirectStandardError $sshLog -WindowStyle Hidden -PassThru
Start-Sleep -Milliseconds 800
$proc.Refresh()
if ($proc.HasExited) { throw "O túnel SSH não abriu. Consulte $sshLog." }
Set-Content -LiteralPath $pidFile -Value $proc.Id -Encoding ascii
Write-Output "Banco disponível pelo túnel SSH em 127.0.0.1:$dbPort"
