<?php
// CI-only disposable GLPI database fixture. Never run against a deployed instance.
if (PHP_SAPI !== 'cli' || !in_array(getenv('AIOPS_GLPI_DISPOSABLE'), ['v3-glpi-ci','v3-glpi-startup-ci'], true)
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
    $content = 'Synthetic latency regression';
    if (getenv('AIOPS_GLPI_DISPOSABLE') === 'v3-glpi-startup-ci') {
        $raw = getenv('AIOPS_GLPI_BOUND_EVIDENCE');
        if (!is_string($bound) || !preg_match('/^RUN-[A-F0-9]{16}$/D', $bound) ||
            !is_string($incident) || !preg_match('/^INC-CI-INGEST-[a-f0-9]{32}$/D', $incident) ||
            !is_string($raw) || strlen($raw) > 256) {
            throw new RuntimeException('Invalid installed incident binding');
        }
        $refs = json_decode($raw, true, 3, JSON_THROW_ON_ERROR);
        if (!is_array($refs) || count($refs) !== 2) {
            throw new RuntimeException('Two installed evidence references required');
        }
        ksort($refs, SORT_STRING);
        $items = ['LAB SYNTHETIC INCIDENT', $bound, $incident];
        foreach ($refs as $id => $hash) {
            if (!is_string($id) || !preg_match('/^EVD-[A-F0-9]{16}$/D', $id) ||
                !is_string($hash) || !preg_match('/^[a-f0-9]{64}$/D', $hash)) {
                throw new RuntimeException('Invalid installed evidence reference');
            }
            $items[] = $id.'='.$hash;
        }
        $content = implode(' | ', $items);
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
    $db->commit();
} catch (Throwable $e) {
    $db->rollback();
    throw $e;
}
echo json_encode(['ticket_id' => $tid, 'followup_id' => $fid], JSON_THROW_ON_ERROR), PHP_EOL;
