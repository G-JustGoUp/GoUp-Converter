<?php
// Shared by the sync API. Loads ~/jds-config.php (outside public_html).

function jds_config(): ?array {
    $f = dirname(__DIR__, 2) . '/jds-config.php';   // public_html/api -> home folder
    return is_file($f) ? require $f : null;
}

function jds_db(array $c): PDO {
    return new PDO("mysql:host={$c['db_host']};dbname={$c['db_name']};charset=utf8mb4",
        $c['db_user'], $c['db_pass'],
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_TIMEOUT => 5]);
}

function jds_json($data, int $status = 200): void {
    http_response_code($status);
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    echo json_encode($data, JSON_UNESCAPED_SLASHES | JSON_PRETTY_PRINT), "\n";
}
