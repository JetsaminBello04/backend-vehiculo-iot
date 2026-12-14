<#
.SYNOPSIS
    Actualizacion opcional de subdominio DuckDNS en Windows Server (Task Scheduler).
    Si tu instancia AWS EC2 utiliza Elastic IP fija, este script es opcional.
.DESCRIPTION
    Lee DUCKDNS_DOMAIN y DUCKDNS_TOKEN desde variables de entorno del sistema
    (nunca hardcodees credenciales en este archivo).
#>

$domain = $env:DUCKDNS_DOMAIN
$token = $env:DUCKDNS_TOKEN

if ([string]::IsNullOrWhiteSpace($domain) -or [string]::IsNullOrWhiteSpace($token)) {
    Write-Error "Configura las variables de entorno DUCKDNS_DOMAIN y DUCKDNS_TOKEN antes de ejecutar este script."
    exit 1
}

$uri = "https://www.duckdns.org/update?domains=$domain&token=$token&ip="
try {
    $response = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 15
    Write-Output ("[{0}] DuckDNS ({1}): {2}" -f (Get-Date -Format "s"), $domain, $response)
} catch {
    Write-Error ("Error actualizando DuckDNS: {0}" -f $_.Exception.Message)
    exit 1
}
