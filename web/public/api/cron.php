<?php
// Daily cleanup, run by cPanel cron (never over the web):
//   php /home/justdost/public_html/api/cron.php
// Deletes everything of users who haven't synced for JDS_RETENTION_MONTHS months.
if (PHP_SAPI !== 'cli') { http_response_code(403); exit; }
require __DIR__ . '/lib.php';

$c = jds_config();
if (!$c) { fwrite(STDERR, "no config\n"); exit(1); }
$db = jds_db($c);
// safety net if a deploy couldn't run migrate.php
$m = jds_migrate($db);
foreach ($m['applied'] as $a) echo "applied database update $a\n";
if ($m['failed']) { fwrite(STDERR, "database update {$m['failed']} failed: {$m['error']}\n"); }

$q = $db->prepare('SELECT sync_id FROM users WHERE last_sync < DATE_SUB(CURDATE(), INTERVAL ? MONTH)');
$q->execute([JDS_RETENTION_MONTHS]);
$n = 0;
foreach ($q->fetchAll(PDO::FETCH_COLUMN) as $id) {
    jds_delete_user($db, $c['data_dir'], $id, 'inactive');
    $n++;
}
$db->exec('DELETE FROM login_codes WHERE expires < NOW()');
$db->exec('DELETE FROM web_sessions WHERE expires < NOW()');
// the forms: yesterday's rate limits, and requests and messages after 12 months
$db->exec('DELETE FROM request_limits WHERE day < CURDATE()');
$db->prepare('DELETE FROM region_requests WHERE last_ask < DATE_SUB(NOW(), INTERVAL ? MONTH)')->execute([JDS_FORM_KEEP_MONTHS]);
$db->prepare('DELETE FROM messages WHERE created < DATE_SUB(NOW(), INTERVAL ? MONTH)')->execute([JDS_FORM_KEEP_MONTHS]);
// leftovers of uploads that failed half-way
foreach (glob($c['data_dir'] . '/*/*/*.tmp') ?: [] as $t) {
    if (filemtime($t) < time() - 86400) unlink($t);
}
echo "deleted $n inactive user(s)\n";
exit($m['failed'] ? 1 : 0);
