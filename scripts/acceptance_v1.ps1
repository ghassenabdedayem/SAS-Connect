# Scénario d'acceptation v1 (prompt C §6), joué au niveau API contre le serveur local.
# Prérequis : base migrée, super admin `admin` (mot de passe SASCONNECT_SUPERADMIN_PASSWORD ou valeur
# de démonstration), API lancée en APP_ENV=local avec DEV_OTP_EXPOSURE_ENABLED=true.
$ErrorActionPreference = 'Continue'
$base = if ($env:API_URL) { "$($env:API_URL)/api/v1" } else { 'http://127.0.0.1:8000/api/v1' }
$adminPassword = if ($env:SASCONNECT_SUPERADMIN_PASSWORD) { $env:SASCONNECT_SUPERADMIN_PASSWORD } else { 'Admin-Demo-2026!' }
$agentPassword = 'MotDePasse-Solide-2026'
$plate = '123 TU 4567'
$phone = '20 123 456'
$otherPlate = '999 TU 8888'
$otherPhone = '55 000 000'
$script:failures = 0

function Call($method, $path, $body, $headers) {
    $json = $null
    # Corps envoyé en octets UTF-8 : PowerShell 5.1 encoderait une chaîne en Latin-1 (accents cassés).
    if ($null -ne $body) { $json = [System.Text.Encoding]::UTF8.GetBytes(($body | ConvertTo-Json -Compress -Depth 6)) }
    try {
        $r = Invoke-WebRequest -Uri "$base$path" -Method $method -Body $json -ContentType 'application/json; charset=utf-8' -Headers $headers -UseBasicParsing
        # Réponse décodée explicitement en UTF-8 (PowerShell 5.1 la lirait en Latin-1).
        $text = if ($r.RawContentStream) { [System.Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) } else { [string]$r.Content }
        return @{ status = [int]$r.StatusCode; body = $text; json = ($(if ($text) { $text | ConvertFrom-Json } else { $null })) }
    } catch {
        $resp = $_.Exception.Response
        if ($null -eq $resp) { return @{ status = -1; body = $_.Exception.Message; json = $null } }
        $content = if ($_.ErrorDetails -and $_.ErrorDetails.Message) { $_.ErrorDetails.Message } else { '' }
        return @{ status = [int]$resp.StatusCode; body = [string]$content; json = ($(if ($content) { $content | ConvertFrom-Json } else { $null })) }
    }
}
function Check($label, $condition, $detail) {
    if ($condition) { "  OK   $label" } else { "  FAIL $label  $detail"; $script:failures++ }
}
function Bearer($r) { return @{ Authorization = "Bearer $($r.json.access_token)" } }

"=== 1. Super admin : connexion, création d'un agent, validation ==="
$admin = Call POST '/auth/staff/login' @{ username = 'admin'; password = $adminPassword } @{}
Check 'login admin 200' ($admin.status -eq 200) $admin.body
$adminH = Bearer $admin
$created = Call POST '/admin/users' @{ username = 'agent.recette'; password = $agentPassword; full_name = 'Agent Recette' } $adminH
Check 'POST /admin/users 201 ACTIF' ($created.status -eq 201 -and $created.json.status -eq 'ACTIF') $created.body
$reg = Call POST '/auth/staff/register' @{ username = 'agent.inscrit'; password = $agentPassword; full_name = 'Agent Inscrit' } @{}
Check 'register 201 EN_ATTENTE_VALIDATION' ($reg.status -eq 201 -and $reg.json.status -eq 'EN_ATTENTE_VALIDATION') $reg.body
$refused = Call POST '/auth/staff/login' @{ username = 'agent.inscrit'; password = $agentPassword } @{}
Check 'agent non validé refusé 403' ($refused.status -eq 403) $refused.body
$validated = Call POST "/admin/users/$($reg.json.id)/validate" $null $adminH
Check 'validation 200' ($validated.status -eq 200 -and $validated.json.status -eq 'ACTIF') $validated.body

"=== 2. Agent : connexion, création client + véhicule + dossier ==="
$agent = Call POST '/auth/staff/login' @{ username = 'agent.inscrit'; password = $agentPassword } @{}
Check 'login agent 200' ($agent.status -eq 200) $agent.body
$agentH = Bearer $agent
$order = Call POST '/repair-orders' @{
    customer = @{ first_name = 'Amine'; last_name = 'Ben Salah'; phone = $phone }
    vehicle = @{ plate = $plate; make = 'Peugeot'; model = '208'; color = 'Gris' }
    order = @{ not_applicable_steps = @() }
} $agentH
Check 'création dossier 201' ($order.status -eq 201) $order.body
$orderId = $order.json.id
$other = Call POST '/repair-orders' @{
    customer = @{ first_name = 'Héla'; last_name = 'Chaâbane'; phone = $otherPhone }
    vehicle = @{ plate = $otherPlate; make = 'Renault'; model = 'Clio' }
    order = @{ not_applicable_steps = @() }
} $agentH
Check 'second dossier (autre client) 201' ($other.status -eq 201) $other.body

"=== 3. PEINTURE non applicable au diagnostic ==="
$na = Call PUT "/repair-orders/$orderId/steps/PEINTURE/applicability" @{ applicable = $false } $agentH
Check 'PEINTURE non applicable 200' ($na.status -eq 200 -and ($na.json.steps | Where-Object step -eq 'PEINTURE').applicable -eq $false) $na.body

"=== 4. Fourchette de sortie ==="
$min = (Get-Date).AddDays(7).ToString('yyyy-MM-dd'); $max = (Get-Date).AddDays(10).ToString('yyyy-MM-dd')
$win = Call PUT "/repair-orders/$orderId/release-window" @{ release_min = $min; release_max = $max } $agentH
Check 'fourchette 200' ($win.status -eq 200 -and $win.json.release_max -eq $max) $win.body

"=== 5. Client : OTP par le mécanisme de développement, véhicule, appareil push ==="
$req = Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = $phone } @{}
Check 'otp/request 202' ($req.status -eq 202) $req.body
$dev = Call GET '/_dev/otp?phone=20123456' $null @{}
Check '/_dev/otp 200' ($dev.status -eq 200) $dev.body
$code = $dev.json.code
$ver = Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $code; device = @{ platform = 'ANDROID'; device_name = 'Recette'; push_token = 'ExponentPushToken[recette-1]' } } @{}
Check 'otp/verify 200' ($ver.status -eq 200) $ver.body
$custH = @{ Authorization = "Bearer $($ver.json.access_token)" }
$req2 = Call POST '/auth/customer/otp/request' @{ plate = $plate; phone = $phone } @{}
$dev2 = Call GET '/_dev/otp?phone=20123456' $null @{}
$ver2 = Call POST '/auth/customer/otp/verify' @{ plate = $plate; phone = $phone; code = $dev2.json.code; device = @{ platform = 'IOS'; device_name = 'Recette 2'; push_token = 'ExponentPushToken[recette-2]' } } @{}
Check 'second appareil 200' ($ver2.status -eq 200) $ver2.body
$custH2 = @{ Authorization = "Bearer $($ver2.json.access_token)" }
$vehicles = Call GET '/me/vehicles' $null $custH
Check 'GET /me/vehicles : un seul véhicule, le sien' ($vehicles.status -eq 200 -and $vehicles.json.Count -eq 1 -and $vehicles.json[0].plate -eq $plate) $vehicles.body
$device = Call PUT '/me/device' @{ push_token = 'ExponentPushToken[recette-1]' } $custH
Check 'PUT /me/device 204' ($device.status -eq 204) $device.body
$foreign = Call GET "/me/repair-orders/$($other.json.id)" $null $custH
Check 'dossier d un autre client → 404' ($foreign.status -eq 404) $foreign.body
$foreignVehicle = Call GET "/me/vehicles/$($other.json.vehicle.id)" $null $custH
Check 'véhicule d un autre client → 404' ($foreignVehicle.status -eq 404) $foreignVehicle.body

"=== 6. Deux progressions, notifications, PEINTURE non concernée côté client ==="
$adv1 = Call POST "/repair-orders/$orderId/advance" @{ expected_status = 'DIAGNOSTIC' } $agentH
$adv2 = Call POST "/repair-orders/$orderId/advance" @{ expected_status = 'DEVIS' } $agentH
Check 'avance x2 → COMMANDE_PIECES' ($adv1.status -eq 200 -and $adv2.status -eq 200 -and $adv2.json.current_status -eq 'COMMANDE_PIECES') $adv2.body
Start-Sleep -Seconds 1
$mine = Call GET "/me/repair-orders/$orderId" $null $custH
$peinture = ($mine.json.steps | Where-Object step -eq 'PEINTURE').state
Check 'client voit PEINTURE = NOT_APPLICABLE' ($mine.status -eq 200 -and $peinture -eq 'NOT_APPLICABLE') $mine.body
Check 'client : aucune clé auteur/commentaire/téléphone' (-not ($mine.body -match '"author"|"comment"|"phone"')) ''
$logs = Call GET "/admin/notifications?repair_order_id=$orderId&channel=PUSH" $null $adminH
$statusPush = @($logs.json.items | Where-Object template_key -eq 'STATUS_CHANGED')
Check 'notifications STATUS_CHANGED : 2 changements × 2 appareils = 4' ($statusPush.Count -eq 4) ("count=" + $statusPush.Count)

"=== 7. Modification de la fourchette → notification ==="
$win2 = Call PUT "/repair-orders/$orderId/release-window" @{ release_min = $min; release_max = (Get-Date).AddDays(12).ToString('yyyy-MM-dd') } $agentH
Check 'fourchette modifiée 200' ($win2.status -eq 200) $win2.body
Start-Sleep -Seconds 1
$logs = Call GET "/admin/notifications?repair_order_id=$orderId&channel=PUSH" $null $adminH
$windowPush = @($logs.json.items | Where-Object template_key -eq 'RELEASE_WINDOW_CHANGED')
Check 'notifications RELEASE_WINDOW_CHANGED : 2 appareils' ($windowPush.Count -eq 2 -and ($windowPush | ForEach-Object { $_.status }) -notcontains 'FAILED') ("count=" + $windowPush.Count)
Check 'contenu sans immatriculation' (-not (($logs.json.items | ConvertTo-Json -Depth 5) -match '4567')) ''

"=== 8. Correction admin en arrière, tracée distinctement ==="
$agentCorrect = Call POST "/admin/repair-orders/$orderId/correct-status" @{ to_status = 'DEVIS'; comment = 'x' } $agentH
Check 'agent → 403 sur correction' ($agentCorrect.status -eq 403) $agentCorrect.body
$noComment = Call POST "/admin/repair-orders/$orderId/correct-status" @{ to_status = 'DEVIS' } $adminH
Check 'admin sans commentaire → 422' ($noComment.status -eq 422) $noComment.body
$corr = Call POST "/admin/repair-orders/$orderId/correct-status" @{ to_status = 'DEVIS'; comment = 'Pièce non conforme, devis à refaire' } $adminH
$last = $corr.json.status_history[-1]
Check 'correction 200, historique CORRECTION_ADMIN avec commentaire' ($corr.status -eq 200 -and $last.transition_type -eq 'CORRECTION_ADMIN' -and $last.comment -eq 'Pièce non conforme, devis à refaire' -and $corr.json.current_status -eq 'DEVIS') $corr.body
$types = $corr.json.status_history | ForEach-Object { $_.transition_type }
Check 'progressions conservées (CREATION, PROGRESSION x2, CORRECTION_ADMIN)' (($types -join ',') -eq 'CREATION,PROGRESSION,PROGRESSION,CORRECTION_ADMIN') ($types -join ',')
$mine = Call GET "/me/repair-orders/$orderId" $null $custH
$custTypes = $mine.json.status_history | ForEach-Object { $_.transition_type }
Check 'client : correction aplatie en CHANGEMENT, commentaire absent' ((($custTypes -join ',') -eq 'CREATION,CHANGEMENT,CHANGEMENT,CHANGEMENT') -and -not ($mine.body -match 'non conforme')) ($custTypes -join ',')

"=== 9. Réinitialisation de l'accès client ==="
$rev = Call POST "/admin/customers/$($order.json.customer.id)/revoke-access" $null $adminH
Check 'revoke-access 204' ($rev.status -eq 204) $rev.body
$after1 = Call GET '/me/vehicles' $null $custH
$after2 = Call GET '/me/vehicles' $null $custH2
$refresh = Call POST '/auth/customer/refresh' @{ refresh_token = $ver.json.refresh_token } @{}
Check 'les deux appareils déconnectés (401) et refresh refusé' ($after1.status -eq 401 -and $after2.status -eq 401 -and $refresh.status -eq 401) "$($after1.status) $($after2.status) $($refresh.status)"

"=== Compléments : jeton agent sur route admin, jeton client sur route staff ==="
$agentAdmin = Call GET '/admin/overview' $null $agentH
Check 'agent → 403 sur /admin/overview' ($agentAdmin.status -eq 403) $agentAdmin.body
$custStaff = Call GET '/repair-orders' $null $custH2
Check 'client → 401 sur /repair-orders' ($custStaff.status -eq 401) $custStaff.body

""
"CODE_OTP_UTILISE=$code"
"CUSTOMER_ID=$($order.json.customer.id)"
"ECHECS=$script:failures"
