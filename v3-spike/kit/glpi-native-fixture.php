<?php
// CI-only disposable GLPI database fixture. Never run against a deployed instance.
if (PHP_SAPI !== 'cli' || getenv('AIOPS_GLPI_DISPOSABLE') !== 'v3-glpi-ci'
    || getenv('GLPI_DB_HOST') !== 'db' || getenv('GLPI_DB_NAME') !== 'glpi'
    || getenv('GLPI_DB_USER') !== 'glpi') {
    throw new RuntimeException('Disposable CI database required');
}
$app = getenv('AIOPS_GLPI_APP_TOKEN');
$user = getenv('AIOPS_GLPI_USER_TOKEN');
foreach ([$app, $user] as $token) {
    if (!is_string($token) || !preg_match('/^[a-f0-9]{48}$/D', $token)) {
        throw new RuntimeException('Invalid fixture token');
    }
}
require_once '/var/www/glpi/vendor/autoload.php';
$kernel = new \Glpi\Kernel\Kernel();
$kernel->boot();
if (!defined('GLPI_VERSION') || GLPI_VERSION !== '12.0.2') {
    throw new RuntimeException('Unexpected GLPI version');
}
mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
$db = new mysqli('db', 'glpi', getenv('GLPI_DB_PASSWORD'), 'glpi', 3306);
$db->set_charset('utf8mb4');
$key = new GLPIKey();
// Fixture uses the default administrator of this freshly installed lab only.
// No production authorization or least-privilege certification is implied.
$row = $db->query("SELECT id FROM glpi_users WHERE name='glpi' AND is_active=1")->fetch_assoc();
if (!$row || (int)$row['id'] <= 0) {
    throw new RuntimeException('Default fixture user not installed');
}
$uid = (int)$row['id'];
Config::setConfigurationValues('core', [
    'enable_api' => '1',
    'enable_api_login_external_token' => '1',
    'enable_api_login_credentials' => '0',
]);
$encryptedUser = $key->encrypt($user);
$encryptedApp = $key->encrypt($app);
$db->begin_transaction();
try {
    $stmt = $db->prepare('UPDATE glpi_users SET api_token=?, api_token_date=NOW() WHERE id=?');
    $stmt->bind_param('si', $encryptedUser, $uid);
    $stmt->execute();
    if ($stmt->affected_rows !== 1) {
        throw new RuntimeException('Fixture user update failed');
    }
    // Disable any default anonymous API client in this disposable database.
    $db->query('UPDATE glpi_apiclients SET is_active=0');
    $stmt = $db->prepare("INSERT INTO glpi_apiclients (name,is_active,app_token,app_token_date) VALUES ('AIOPS-V3-CI',1,?,NOW())");
    $stmt->bind_param('s', $encryptedApp);
    $stmt->execute();
    // Optional explicit binding to the canonical source-kit seed only.
    $bound = getenv('AIOPS_GLPI_BOUND_RUN');
    $incident = getenv('AIOPS_GLPI_BOUND_INCIDENT');
    if ($bound !== false && $bound !== 'RUN-CI-CONTEXT' &&
        (!preg_match('/^RUN-[A-F0-9]{16}$/D', $bound) ||
         !is_string($incident) || !preg_match('/^INC-CI-INGEST-[a-f0-9]{32}$/D', $incident))) {
        throw new RuntimeException('Unexpected synthetic run binding');
    }
    $title = $bound === false ? 'AIOPS-V3-CI-TICKET' : '[SYNTHETIC] '.$bound;
    $followup = $bound === false ? 'AIOPS-V3-CI-FOLLOWUP' : '@copilot incident';
    // A real canonical identity, not a fictional diagnosis or remediation.
    $content = 'Synthetic latency regression';
    if ($bound !== false && $bound !== 'RUN-CI-CONTEXT') {
        $content = "AIOPS V3 LAB — synthetic incident\nIncident: ".$incident."\nRun: ".$bound."\nSource: canonical n8n admission\nOperational decision: DENY\nDiagnosis and remediation: not established by this ticket.";
    }
    $stmt = $db->prepare("INSERT INTO glpi_tickets (name,content,entities_id,status,date,date_creation,date_mod) VALUES (?,?,0,1,NOW(),NOW(),NOW())");
    $stmt->bind_param('ss', $title, $content);
    $stmt->execute();
    $tid = $db->insert_id;
    $stmt = $db->prepare("INSERT INTO glpi_itilfollowups (itemtype,items_id,users_id,content,is_private,date,date_creation,date_mod) VALUES ('Ticket',?,?,?,1,NOW(),NOW(),NOW())");
    $stmt->bind_param('iis', $tid, $uid, $followup);
    $stmt->execute();
    $fid = $db->insert_id;
    if ($tid <= 0 || $fid <= 0) {
        throw new RuntimeException('Fixture insert failed');
    }
    $batch = [];
    // Optional additional tickets only from the same disposable E12 source LAB.
    $raw = getenv('AIOPS_GLPI_E12_CASES');
    if ($raw !== false && $raw !== '') {
        $manifest = json_decode($raw, true, 32, JSON_THROW_ON_ERROR);
        if (($manifest['classification'] ?? '') !== 'V3_E12_CANONICAL_MODELED_CASE_PROJECTION'
            || ($manifest['source_sha'] ?? '') !== getenv('AIOPS_GLPI_E12_SHA')
            || ($manifest['production_authorized'] ?? null) !== false
            || ($manifest['operational_decision'] ?? '') !== 'DENY'
            || count($manifest['cases'] ?? []) !== 16) {
            throw new RuntimeException('Unexpected E12 projection');
        }
        $seen = [];
        foreach ($manifest['cases'] as $case) {
            $rid = $case['run_id'];
            $iid = $case['incident_id'];
            if (!preg_match('/^RUN-[A-F0-9]{16}$/D', $rid)
                || !preg_match('/^INC-CI-INGEST-[a-f0-9]{32}$/D', $iid)
                || !preg_match('/^[A-Z0-9_]{1,80}$/D', $case['scenario_id'])
                || isset($seen[$rid]) || count($case['evidence']) !== 4) {
                throw new RuntimeException('Invalid E12 case identity');
            }
            $seen[$rid] = true;
            $name = '[SYNTHETIC] '.$case['scenario_id'].' — '.$rid;
            if (!in_array($case['exposure_semantics'], ['INDIVIDUAL_ACCESS_ONLY','TOPOLOGICAL_POTENTIAL_ONLY'], true)
                || $case['observed_outage_established'] !== false || $case['causality_established'] !== false
                || !is_array($case['potential_exposure']) || !is_array($case['reported_user_ids'])) {
                throw new RuntimeException('Unexpected modeled exposure scope');
            }
            $body = "MODELED LAB — ".$case['scenario_id']."\n".
                "1. INCIDENT IDENTITY\nIncident: ".$iid."\nRun: ".$rid.
                "\nDomain: ".$case['family']."\nResource: ".$case['resource']."\nLogical tick: ".$case['tick'].
                "\n\n2. MODELED TELEMETRY\nMetric: ".$case['metric']."\nBaseline: ".$case['baseline']." ".$case['unit'].
                "\nFault: ".$case['incident']." ".$case['unit'];
            foreach (['log','event'] as $phase) {
                $signal = $case['signals'][$phase];
                if (!is_string($signal['message']) || strlen($signal['message']) > 1024
                    || !preg_match('/^EVD-[A-F0-9]{16}$/D', $signal['evidence_id'])) {
                    throw new RuntimeException('Invalid canonical modeled signal');
                }
                $body .= "\n".ucfirst($phase).": ".$signal['message']." (".$signal['occurred_at'].")";
            }
            $body .= "\n\n3. POTENTIAL BUSINESS EXPOSURE\nScope: ".$case['exposure_semantics'];
            foreach ($case['potential_exposure'] as $kind => $nodes) {
                if (!preg_match('/^[a-z_]{1,48}$/D', $kind) || !is_array($nodes) || count($nodes)>200) {
                    throw new RuntimeException('Invalid topology category');
                }
                $body .= "\nPotential ".$kind.": ".count($nodes);
            }
            $body .= "\nReported user references: ".count($case['reported_user_ids']).
                "\nObserved outage: NOT ESTABLISHED\n\n4. DECISION AND VERIFICATION".
                "\nRoot cause: UNKNOWN\nOperational decision: DENY\nObserved recovery: UNKNOWN".
                "\n\n5. CANONICAL EVIDENCE (SHA-256)";
            foreach ($case['evidence'] as $e) {
                if (!preg_match('/^EVD-[A-F0-9]{16}$/D', $e['evidence_id'])
                    || !preg_match('/^[a-f0-9]{64}$/D', $e['payload_hash'])) {
                    throw new RuntimeException('Invalid E12 evidence');
                }
                $body .= "\nEvidence: ".$e['evidence_id']." ".$e['payload_hash'];
            }
            $stmt = $db->prepare("INSERT INTO glpi_tickets (name,content,entities_id,status,date,date_creation,date_mod) VALUES (?,?,0,1,NOW(),NOW(),NOW())");
            $stmt->bind_param('ss', $name, $body);
            $stmt->execute();
            $caseTid = $db->insert_id;
            if ($caseTid <= 0) { throw new RuntimeException('E12 ticket insert failed'); }
            $batch[] = ['ticket_id' => $caseTid, 'run_id' => $rid];
        }
    }
    $history = [];
    $historyRaw = getenv('AIOPS_GLPI_MEASURED_DOSSIERS');
    if ($historyRaw !== false && $historyRaw !== '') {
        if (count($batch) !== 0 || $bound !== false) {
            throw new RuntimeException('Historical import must remain separate from active bindings');
        }
        $m = json_decode($historyRaw, true, 32, JSON_THROW_ON_ERROR);
        $campaign = getenv('AIOPS_GLPI_MEASURED_CAMPAIGN_SHA');
        $archiveValid = ($m['classification'] ?? '') === 'V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS'
            && ($m['source_sha'] ?? '') === 'c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d'
            && ($m['archive_sha256'] ?? '') === 'b67a1676ae4d2deb0aa899d40c1add80e5659b99ceffd38f7482a7b2a36415e5'
            && ($campaign === false || $campaign === '');
        $enterpriseArchiveValid = ($m['classification'] ?? '') === 'V3_MEASURED_HISTORICAL_CONSOLE_DOSSIERS'
            && ($m['source_sha'] ?? '') === 'e582cf2cbce253e34354cd3adae120fb8d2079fc'
            && ($m['archive_sha256'] ?? '') === '7bdc2addc03fe38d018be58cb71128a9462e4ccac1d9376811da9026d8437caa'
            && ($m['campaign_profile'] ?? '') === 'unified-two'
            && ($campaign === false || $campaign === '');
        $campaignValid = is_string($campaign) && preg_match('/^[a-f0-9]{40}$/D', $campaign)
            && ($m['classification'] ?? '') === 'V3_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS'
            && ($m['source_sha'] ?? '') === $campaign
            && ($m['same_campaign_runtime_verified_at_export'] ?? null) === true
            && preg_match('/^[a-f0-9]{64}$/D', $m['report_sha256'] ?? '')
            && preg_match('/^[a-f0-9]{64}$/D', $m['restart_sha256'] ?? '')
            && preg_match('/^[a-f0-9]{64}$/D', $m['binding_sha256'] ?? '');
        // Installed dossiers are admitted only with the separately supplied product
        // SHA, qualification SHA and exact binding digest from the host verifier.
        $installed = getenv('AIOPS_GLPI_INSTALLED_BINDING_SHA');
        $installedValid = is_string($installed) && preg_match('/^[a-f0-9]{64}$/D', $installed)
            && ($m['classification'] ?? '') === 'V3_INSTALLED_MEASURED_CAMPAIGN_CONSOLE_DOSSIERS'
            && ($m['installed_binding_sha256'] ?? '') === $installed
            && is_string($campaign) && preg_match('/^[a-f0-9]{40}$/D', $campaign)
            && ($m['source_sha'] ?? '') === $campaign
            && preg_match('/^[a-f0-9]{40}$/D', getenv('AIOPS_GLPI_QUALIFICATION_SHA') ?: '')
            && ($m['qualification_checkout_sha'] ?? '') === getenv('AIOPS_GLPI_QUALIFICATION_SHA')
            && ($m['compose_project'] ?? '') === 'v3-enterprise-cold-runtime'
            && ($m['same_campaign_runtime_verified_at_export'] ?? null) === true
            && ($m['campaign_profile'] ?? '') === 'unified-two'
            && preg_match('/^[a-f0-9]{64}$/D', $m['report_sha256'] ?? '')
            && preg_match('/^[a-f0-9]{64}$/D', $m['restart_sha256'] ?? '')
            && preg_match('/^[a-f0-9]{64}$/D', $m['binding_sha256'] ?? '');
        if ($installed !== false && $installed !== '' && !$installedValid) {
            throw new RuntimeException('Installed campaign provenance mismatch');
        }
        $campaignValid = $campaignValid || $installedValid;
        $profile = $m['campaign_profile'] ?? 'historical-six';
        $enterpriseTwo = $enterpriseArchiveValid || ($campaignValid && $profile === 'unified-two');
        $expectedCount = $enterpriseTwo ? 2 : 6;
        if ((!$archiveValid && !$campaignValid && !$enterpriseArchiveValid)
            || !in_array($profile, ['historical-six', 'unified-two'], true)
            || ($profile === 'unified-two' && !$enterpriseTwo)
            || ($m['historical_only'] ?? null) !== true || ($m['live_runtime_bound'] ?? null) !== false
            || ($m['production_authorized'] ?? null) !== false || count($m['cases'] ?? []) !== $expectedCount) {
            throw new RuntimeException('Pinned historical scope required');
        }
        if ($enterpriseTwo) {
            $pairs = array_map(fn($c) => $c['incident_type'].':'.$c['verdict'], $m['cases']);
            sort($pairs);
            if ($pairs !== ['NAS_PROTOCOL_UNAVAILABLE:NOT_RECOVERED','VCENTER_API_DOWN:RECOVERED']) {
                throw new RuntimeException('Unexpected Enterprise archive case plan');
            }
        }
        $seenHistory = [];
        foreach ($m['cases'] as $c) {
            $rid = $c['run_id'];
            $family = $c['incident_type'];
            $verdict = $c['verdict'];
            $name = $c['glpi']['name'];
            $body = $c['glpi']['content'];
            if (!preg_match('/^RUN-[A-F0-9]{16}$/D', $rid) || isset($seenHistory[$rid])
                || !in_array($family,['VCENTER_API_DOWN','NAS_PROTOCOL_UNAVAILABLE','NETWORK_PACKET_LOSS'],true)
                || !in_array($verdict,['RECOVERED','NOT_RECOVERED'],true)
                || $name !== '[HISTORICAL LAB] '.$family.' — '.$verdict.' — '.$rid
                || strlen($body)>16384 || !str_starts_with($body,'HISTORICAL MEASURED LAB — NOT A LIVE INCIDENT')
                || !str_contains($body,'Operational decision: DENY')
                || !hash_equals($c['text_sha256'],hash('sha256',$body))) {
                throw new RuntimeException('Invalid historical dossier');
            }
            $seenHistory[$rid] = true;
            // Closed archival ticket, not a claim that the underlying fault recovered.
            // The component verdict is preserved explicitly in its title and content.
            $stmt = $db->prepare("INSERT INTO glpi_tickets (name,content,entities_id,status,date,date_creation,date_mod,closedate) VALUES (?,?,0,6,NOW(),NOW(),NOW(),NOW())");
            $stmt->bind_param('ss', $name, $body);
            $stmt->execute();
            $historyTid = $db->insert_id;
            if ($historyTid <= 0) { throw new RuntimeException('Historical ticket insert failed'); }
            $history[] = ['ticket_id' => $historyTid, 'run_id' => $rid];
        }
    }
    $db->commit();
} catch (Throwable $e) {
    $db->rollback();
    throw $e;
}
echo json_encode(['ticket_id' => $tid, 'followup_id' => $fid, 'modeled_tickets' => $batch, 'historical_tickets' => $history], JSON_THROW_ON_ERROR), PHP_EOL;
