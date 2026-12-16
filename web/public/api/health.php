<?php
// Setup check for JustDoStuff.eu. GET: is PHP, the config, the database and the
// data folder ready? POST a JSON body: does it get past the host's filters (ModSecurity)?
// Shows no secrets: only yes/no answers and PHP's limits.
require __DIR__ . '/lib.php';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $body = file_get_contents('php://input');
    $ok = json_decode($body, true) !== null;
    jds_json(['received_bytes' => strlen($body), 'valid_json' => $ok], $ok ? 200 : 400);
    exit;
}

$out = ['php' => PHP_VERSION, 'pdo_mysql' => extension_loaded('pdo_mysql'),
        'post_max_size' => ini_get('post_max_size'), 'upload_max_filesize' => ini_get('upload_max_filesize'),
        'max_execution_time' => ini_get('max_execution_time'), 'https' => !empty($_SERVER['HTTPS'])];
$c = jds_config();
$out['config'] = $c !== null;
if ($c) {
    try {
        $db = jds_db($c);
        $out['database'] = true;
        $have = $db->query("SHOW TABLES")->fetchAll(PDO::FETCH_COLUMN);
        $out['share_toggles'] = in_array('users', $have, true)
            && (bool)$db->query("SHOW COLUMNS FROM users LIKE 'skin_temp'")->fetch();
        $out['tables'] = array_values(array_intersect(['users', 'files', 'deletions', 'login_codes', 'web_sessions'], $have));
        $m = jds_migration_status($db);
        $out['db_updates_pending'] = $m['pending'];
        if ($m['failed']) $out['db_update_failed'] = $m['failed'];
    } catch (Throwable $e) {
        $out['database'] = false;
    }
    $d = $c['data_dir'] ?? '';
    $out['data_dir'] = $d !== '' && is_dir($d) && is_writable($d);
    $out['data_dir_private'] = $d !== '' && strpos(realpath($d) ?: $d, '/public_html') === false;
}
$out['ready'] = $out['pdo_mysql'] && $out['config'] && ($out['database'] ?? false)
    && count($out['tables'] ?? []) === 5 && ($out['share_toggles'] ?? false)
    && !($out['db_updates_pending'] ?? ['?']) && ($out['data_dir'] ?? false) && ($out['data_dir_private'] ?? false);
jds_json($out);
