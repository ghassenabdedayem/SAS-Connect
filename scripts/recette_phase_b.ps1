# Recette phase B — parcours HTTP contre le serveur local (PowerShell 5.1+).
# Prérequis : `make up`, `make migrate`, super admin `admin` créé (CLI), client de démonstration créé
# (`make dev-customer author=admin first_name=Amine last_name="Ben Salah" phone=20123456 plate="123 TU 4567" make=Peugeot model=208`),
# API lancée (`make dev`). Usage : `$env:E2E_CUSTOMER_ID='<id client>'; .\scripts\recette_phase_b.ps1`
# Les limites de rate limiting sont volontairement dépassées : attendre 15 minutes (ou purger otp_attempt) avant de rejouer.
$ErrorActionPreference = 'Continue'
$base = if ($env:API_URL) { "$($env:API_URL)/api/v1" } else { 'http://127.0.0.1:8000/api/v1' }
$adminPassword = if ($env:SASCONNECT_SUPERADMIN_PASSWORD) { $env:SASCONNECT_SUPERADMIN_PASSWORD } else { 'Admin-Demo-2026!' }
$agentPassword = 'MotDePasse-Solide-2026'
$plate = '123 TU 4567'
$phone = '20 123 456'

function Call($method, $path, $body, $headers) {
    $json = $null
    if ($null -ne $body) { $json = $body | ConvertTo-Json -Compress -Depth 5 }
    try {
        $r = Invoke-WebRequest -Uri "$base$path" -Method $method -Body $json -ContentType 'application/json' -Headers $headers -UseBasicParsing
        return @{ status = [int]$r.StatusCode; body = [string]$r.Content; headers = $r.Headers }
    } catch {
        $resp = $_.Exception.Response
        if ($null -eq $resp) { return @{ status = -1; body = $_.Exception.Message; headers = @{} } }
        $content = if ($_.ErrorDetails -and $_.ErrorDetails.Message) { $_.ErrorDetails.Message } else { '' }
        return @{ status = [int]$resp.StatusCode; body = [string]$content; headers = $resp.Headers }
    }
}
function Strip($body) {
    if (-not $body) { return '' }
    $o = $body | ConvertFrom-Json
    $o.PSObject.Properties.Remove('request_id')
    return ($o | ConvertTo-Json -Compress)
}
function Line($label, $r) {
    $text = ([string]$r.body) -replace '\s+', ' '
    if ($text.Length -gt 110) { $text = $text.Substring(0, 110) + '…' }
    "{0,-52} HTTP {1}  {2}" -f $label, $r.status, $text
}

Line 'health' (Call GET '/health' $null @{})

$reg = Call POST '/auth/staff/register' @{ username = 'agent1'; password = $agentPassword; full_name = 'Agent Un' } @{}
Line 'register agent1' $reg
$agentId = ($reg.body | ConvertFrom-Json).id

Line 'login agent1 AVANT validation (attendu 403)' (Call POST '/auth/staff/login' @{ username = 'agent1'; password = $agentPassword } @{})

$adminLogin = Call POST '/auth/staff/login' @{ username = 'admin'; password = $adminPassword } @{}
Line 'login admin' $adminLogin
$adminHeaders = @{ Authorization = "Bearer $(($adminLogin.body | ConvertFrom-Json).access_token)" }

Line 'GET /admin/users?status=EN_ATTENTE_VALIDATION' (Call GET '/admin/users?status=EN_ATTENTE_VALIDATION' $null $adminHeaders)
Line 'validate agent1' (Call POST "/admin/users/$agentId/validate" $null $adminHeaders)
$agentLogin = Call POST '/auth/staff/login' @{ username = 'agent1'; password = $agentPassword } @{}
Line 'login agent1 APRES validation (attendu 200)' $agentLogin
$agentHeaders = @{ Authorization = "Bearer $(($agentLogin.body | ConvertFrom-Json).access_token)" }
Line 'agent1 GET /admin/users (attendu 403)' (Call GET '/admin/users' $null $agentHeaders)

# --- Client OTP -------------------------------------------------------------------------------
$known = Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = $phone } @{}
$unknownPlate = Call POST '/auth/customer/otp/request' @{ plate = '999 TU 9999'; phone = $phone } @{}
$wrongPhone = Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = '20 999 999' } @{}
Line 'otp/request plaque connue' $known
Line 'otp/request plaque inconnue' $unknownPlate
Line 'otp/request mauvais telephone' $wrongPhone
"202 identiques (statut + corps sans request_id) : {0}" -f (($known.status -eq $unknownPlate.status) -and ($known.status -eq $wrongPhone.status) -and ((Strip $known.body) -eq (Strip $unknownPlate.body)) -and ((Strip $known.body) -eq (Strip $wrongPhone.body)))

$dev = Call GET "/_dev/otp?phone=20123456" $null @{}
Line 'GET /_dev/otp' $dev
$code = ($dev.body | ConvertFrom-Json).code
$wrong = if ($code -ne '000000') { '000000' } else { '111111' }
$device = @{ platform = 'ANDROID'; device_name = 'Recette' }
$badVerify = Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $wrong; device = $device } @{}
Line 'otp/verify mauvais code (attendu 401)' $badVerify
$badPlateVerify = Call POST '/auth/customer/otp/verify' @{ plate = '999 TU 9999'; phone = $phone; code = $wrong; device = $device } @{}
Line 'otp/verify plaque inconnue (attendu 401)' $badPlateVerify
"401 identiques (corps sans request_id) : {0}" -f ((Strip $badVerify.body) -eq (Strip $badPlateVerify.body))
$verify = Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $code; device = $device } @{}
Line 'otp/verify bon code (attendu 200)' $verify
$cust = $verify.body | ConvertFrom-Json
$custHeaders = @{ Authorization = "Bearer $($cust.access_token)" }
Line 'otp/verify meme code rejoue (attendu 401)' (Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $code; device = $device } @{})
Line 'PUT /me/device (attendu 204)' (Call PUT '/me/device' @{ push_token = 'ExponentPushToken[recette]' } $custHeaders)

# --- Rate limiting envoi (par numero) --------------------------------------------------------
$sendStatuses = @()
for ($i = 1; $i -le 4; $i++) { $sendStatuses += (Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = $phone } @{}).status }
"envoi x4 supplementaires, statuts : {0}" -f ($sendStatuses -join ',')
$blocked = Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = $phone } @{}
Line 'otp/request apres depassement (attendu 429)' $blocked
"Retry-After : {0}" -f $blocked.headers['Retry-After']

# --- Rate limiting verification (par numero) -------------------------------------------------
$verifyStatuses = @()
for ($i = 1; $i -le 16; $i++) { $verifyStatuses += (Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $wrong; device = $device } @{}).status }
"verification x16 mauvais code, statuts : {0}" -f ($verifyStatuses -join ',')

# --- Revocation admin -------------------------------------------------------------------------
$customerId = $env:E2E_CUSTOMER_ID
Line "revoke-access $customerId" (Call POST "/admin/customers/$customerId/revoke-access" $null $adminHeaders)
Line 'PUT /me/device apres revocation (attendu 401)' (Call PUT '/me/device' @{ device_name = 'x' } $custHeaders)
Line 'refresh client apres revocation (attendu 401)' (Call POST '/auth/customer/refresh' @{ refresh_token = $cust.refresh_token } @{})
"CODE_OTP_UTILISE=$code  (a rechercher dans les logs du serveur : il ne doit pas y apparaitre)"
