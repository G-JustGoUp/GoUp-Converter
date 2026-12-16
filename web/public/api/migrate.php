<?php
// Applies the database updates in api/migrations/*.sql that haven't run yet, in name order.
// Runs after every deploy (.cpanel.yml) and twice a day from cron.php; never over the web:
//   php /home/justdost/public_html/api/migrate.php
// Each file runs once and is recorded in schema_migrations. Write every file so it is safe to
// run again (IF EXISTS / IF NOT EXISTS): MariaDB commits table changes at once, so a file that
// fails half-way can't be rolled back, and the next run retries it from the top.
// health.php shows pending and failed updates.
if (PHP_SAPI !== 'cli') { http_response_code(403); exit; }
require __DIR__ . '/lib.php';

$c = jds_config();
if (!$c) { fwrite(STDERR, "no config\n"); exit(1); }
$r = jds_migrate(jds_db($c));
foreach ($r['applied'] as $n) echo "applied $n\n";
if ($r['failed']) { fwrite(STDERR, "FAILED {$r['failed']}: {$r['error']}\n"); exit(1); }
if (!$r['applied']) echo "database up to date\n";
