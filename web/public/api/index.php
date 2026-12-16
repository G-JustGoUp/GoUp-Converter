<?php
// justdostuff.eu sync API (Sync2Stuff in JustDashboards). JSON in, JSON out.
//
//   POST   /api/register                       {sync_id, write_key, view_token, consent}
//   GET    /api/sessions                       -> [{sport, session_id, sha256}]   what the server has
//   PUT    /api/sessions/<sport>/<session_id>  body: the session record (JSON)
//   DELETE /api/sessions/<sport>/<session_id>
//   DELETE /api/account                        everything, at once
//
// Every call but register carries the headers X-Sync-Id and X-Write-Key. Keys are stored
// as SHA-256 hashes only. (A custom header, because many shared hosts drop Authorization.)
require __DIR__ . '/lib.php';

$c = jds_config();
if (!$c) { jds_json(['error' => 'not configured'], 503); exit; }

$method = $_SERVER['REQUEST_METHOD'];
$path = trim(preg_replace('#^/api#', '', parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH)), '/');
$parts = $path === '' ? [] : explode('/', $path);

try {
    $db = jds_db($c);

    if ($method === 'POST' && $parts === ['register']) {
        $b = json_decode(file_get_contents('php://input'), true);
        if (!is_array($b) || !jds_hex($b['sync_id'] ?? '', 32) || !jds_hex($b['write_key'] ?? '', 64)
            || !jds_hex($b['view_token'] ?? '', 32) || !in_array($b['consent'] ?? '', JDS_POLICY_VERSIONS, true)) {
            jds_json(['error' => 'bad request'], 400); exit;
        }
        $q = $db->prepare('INSERT IGNORE INTO users (sync_id, write_hash, view_hash, consent, created, last_sync)
                           VALUES (?, ?, ?, ?, CURDATE(), CURDATE())');
        $q->execute([strtolower($b['sync_id']), hash('sha256', strtolower($b['write_key'])),
                     hash('sha256', strtolower($b['view_token'])), $b['consent']]);
        if ($q->rowCount() !== 1) { jds_json(['error' => 'exists'], 409); exit; }
        jds_json(['ok' => true], 201); exit;
    }

    // Everything else needs the write key.
    $sync = strtolower($_SERVER['HTTP_X_SYNC_ID'] ?? '');
    $key = strtolower($_SERVER['HTTP_X_WRITE_KEY'] ?? '');
    $user = null;
    if (jds_hex($sync, 32) && jds_hex($key, 64)) {
        $q = $db->prepare('SELECT sync_id, write_hash FROM users WHERE sync_id = ?');
        $q->execute([$sync]);
        $user = $q->fetch() ?: null;
    }
    if (!$user || !hash_equals($user['write_hash'], hash('sha256', $key))) {
        jds_json(['error' => 'unknown sync ID or key'], 401); exit;
    }
    $db->prepare('UPDATE users SET last_sync = CURDATE() WHERE sync_id = ?')->execute([$sync]);

    if ($method === 'GET' && $parts === ['sessions']) {
        $q = $db->prepare('SELECT sport, session_id, sha256 FROM files WHERE sync_id = ? ORDER BY sport, session_id');
        $q->execute([$sync]);
        jds_json($q->fetchAll()); exit;
    }

    if ($method === 'DELETE' && $parts === ['account']) {
        jds_delete_user($db, $c['data_dir'], $sync, 'user');
        jds_json(['ok' => true, 'deleted' => true]); exit;
    }

    if (count($parts) === 3 && $parts[0] === 'sessions') {
        [, $sport, $sid] = $parts;
        if (!in_array($sport, JDS_SPORTS, true) || !preg_match('/^[0-9a-f]{1,16}$/', $sid)) {
            jds_json(['error' => 'bad session path'], 400); exit;
        }
        $file = "{$c['data_dir']}/$sync/$sport/$sid.json";

        if ($method === 'PUT') {
            $body = file_get_contents('php://input', false, null, 0, JDS_MAX_RECORD + 1);
            if (strlen($body) > JDS_MAX_RECORD) { jds_json(['error' => 'too large'], 413); exit; }
            $rec = json_decode($body, true);
            $date = is_array($rec) ? ($rec['date'] ?? '') : '';
            if (!is_array($rec) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $date) || !checkdate(
                    (int)substr($date, 5, 2), (int)substr($date, 8, 2), (int)substr($date, 0, 4))) {
                jds_json(['error' => 'not a session record (JSON with a "date": "YYYY-MM-DD")'], 422); exit;
            }
            if (!is_dir(dirname($file)) && !mkdir(dirname($file), 0700, true)) {
                jds_json(['error' => 'storage'], 500); exit;
            }
            $tmp = $file . '.tmp';
            if (file_put_contents($tmp, $body) !== strlen($body) || !rename($tmp, $file)) {
                @unlink($tmp);
                jds_json(['error' => 'storage'], 500); exit;
            }
            $sha = hash('sha256', $body);
            $db->prepare("INSERT INTO files (sync_id, sport, session_id, kind, size, sha256, session_date, uploaded)
                          VALUES (?, ?, ?, 'json', ?, ?, ?, CURDATE())
                          ON DUPLICATE KEY UPDATE size = VALUES(size), sha256 = VALUES(sha256),
                          session_date = VALUES(session_date), uploaded = CURDATE()")
               ->execute([$sync, $sport, $sid, strlen($body), $sha, $date]);
            jds_json(['ok' => true, 'sha256' => $sha]); exit;
        }

        if ($method === 'DELETE') {
            @unlink($file);
            $db->prepare("DELETE FROM files WHERE sync_id = ? AND sport = ? AND session_id = ?")->execute([$sync, $sport, $sid]);
            jds_json(['ok' => true]); exit;
        }
    }

    jds_json(['error' => 'not found'], 404);
} catch (Throwable $e) {
    error_log('jds api: ' . $e->getMessage());
    jds_json(['error' => 'server error'], 500);
}
