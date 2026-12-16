<?php
// Shared by the sync API. Loads ~/jds-config.php (outside public_html).

const JDS_SPORTS = ['boulder', 'climb', 'run'];
const JDS_MAX_RECORD = 524288;          // 512 KB per session record
const JDS_RETENTION_MONTHS = 12;        // deleted after this long without a sync
const JDS_POLICY_VERSIONS = ['2026-12-16'];
const JDS_CODE_SECONDS = 120;           // a one-time code from the app works this long
const JDS_SESSION_DAYS = 7;             // a web sign-in lasts this long
const JDS_COOKIE = 'jds_session';

function jds_config(): ?array {
    $f = dirname(__DIR__, 2) . '/jds-config.php';   // public_html/api -> home folder
    return is_file($f) ? require $f : null;
}

function jds_db(array $c): PDO {
    return new PDO("mysql:host={$c['db_host']};dbname={$c['db_name']};charset=utf8mb4",
        $c['db_user'], $c['db_pass'],
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_TIMEOUT => 5,
         PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC]);
}

function jds_json($data, int $status = 200): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT), "\n";
}

function jds_hex(string $s, int $len): bool {
    return strlen($s) === $len && ctype_xdigit($s);
}

// Removes a user's folder and rows, and logs the day of the deletion.
function jds_delete_user(PDO $db, string $dataDir, string $syncId, string $reason): void {
    $dir = $dataDir . '/' . $syncId;
    if (is_dir($dir)) {
        $it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS),
            RecursiveIteratorIterator::CHILD_FIRST);
        foreach ($it as $f) {
            $f->isDir() ? rmdir($f->getPathname()) : unlink($f->getPathname());
        }
        rmdir($dir);
    }
    foreach (['files', 'login_codes', 'web_sessions'] as $t) {
        $db->prepare("DELETE FROM $t WHERE sync_id = ?")->execute([$syncId]);
    }
    $db->prepare('DELETE FROM users WHERE sync_id = ?')->execute([$syncId]);
    $db->prepare('INSERT INTO deletions (sync_id, deleted, reason) VALUES (?, CURDATE(), ?)')->execute([$syncId, $reason]);
}

// Sets or clears the sign-in cookie: only for /api, not readable by scripts, never sent from other sites.
function jds_cookie(string $value, int $seconds): void {
    setcookie(JDS_COOKIE, $value, ['expires' => $seconds > 0 ? time() + $seconds : 1, 'path' => '/api/',
        'secure' => !empty($_SERVER['HTTPS']), 'httponly' => true, 'samesite' => 'Strict']);
}
