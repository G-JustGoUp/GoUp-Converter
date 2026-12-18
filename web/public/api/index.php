<?php
// JustDoStuff.eu sync API (Sync2Stuff in JustDashboards). JSON in, JSON out.
//
// From the app (headers X-Sync-Id and X-Write-Key; keys are stored as SHA-256 only):
//   POST   /api/register                       {sync_id, write_key, consent, share: {heart_rate, body_battery,
//                                              stress, location, atmospheric, skin_temp}, recovery}   (no key headers;
//                                              each toggle true or false; recovery: the recovery code, optional)
//   POST   /api/recover                        {code} (no key headers) -> {sync_id, write_key, recovery, share}:
//                                              a new write key and a new recovery code; the old ones stop working
//   PUT    /api/recovery                       {code}: sets the recovery code (accounts made before 0.3.7)
//   GET    /api/share                          -> the toggles
//   PUT    /api/share                          {heart_rate, ..., skin_temp}: a toggle switched
//                                              off deletes that data from every stored session at once
//   GET    /api/sessions                       -> [{sport, session_id, sha256}]   what the server has
//   PUT    /api/snapshot                       body: the dashboards for the web page (stripped like the records)
//   GET    /api/sessions/<sport>/<session_id>  -> the record (to restore it on a new computer)
//   PUT    /api/sessions/<sport>/<session_id>  body: the session record (JSON with "date"); categories whose
//                                              toggle is off are removed before it is stored
//   DELETE /api/sessions/<sport>/<session_id>
//   DELETE /api/account                        everything, at once
//   GET    /api/project-deletes                -> [{project_id, sessions}]: projects deleted on the web, to apply
//   POST   /api/project-deletes/done           {ids}: applied in the app (and uploaded), so the server forgets them
//   POST   /api/login-code                     -> {code, url}: open url in the browser (works once, 2 min)
//
// From the web page (JustDoStuff.eu/d/#<code>):
//   POST   /api/signin                         {code} -> sets the sign-in cookie (7 days)
//   GET    /api/me/sessions                    -> [{sport, session_id, date}]
//   GET    /api/me/snapshot                    -> the dashboards (PUT /api/snapshot from the app)
//   GET    /api/me/sessions/<sport>/<id>       -> the session record
//   POST   /api/me/projects/<id>/delete        deletes a project: gone from the web dashboards at once, and in the
//                                              app at its next Sync2Stuff backup (its tries stay, as ordinary climbs)
//   POST   /api/signout
//   GET    /api/demo                           -> the demo dashboards (made-up sessions, web/make_demo.py) for
//                                              24 hours from the first open; a new demo.json starts a new 24 hours
//
// From the forms on the site (/justgoup/request-region/, /idea/, /contact/):
//   POST   /api/form                           {kind: region|idea|contact, ...}: see jds_form in lib.php,
//                                              with its limits
//
// Custom key headers, because many shared hosts drop Authorization.
require __DIR__ . '/lib.php';

$c = jds_config();
if (!$c) { jds_json(['error' => 'not configured'], 503); exit; }

$method = $_SERVER['REQUEST_METHOD'];
$path = trim(preg_replace('#^/api#', '', parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH)), '/');
$parts = $path === '' ? [] : explode('/', $path);

function body_json(): ?array {
    $b = json_decode(file_get_contents('php://input', false, null, 0, 16384), true);
    return is_array($b) ? $b : null;
}

function session_path(array $parts, int $from): ?array {
    if (count($parts) !== $from + 2) return null;
    [$sport, $sid] = [$parts[$from], $parts[$from + 1]];
    return in_array($sport, JDS_SPORTS, true) && preg_match('/^[0-9a-f]{1,16}$/', $sid) ? [$sport, $sid] : null;
}

if ($method === 'GET' && $parts === ['demo']) {
    $f = __DIR__ . '/demo.json';
    if (!is_file($f)) { jds_json(['error' => 'not found'], 404); exit; }
    $stamp = $c['data_dir'] . '/demo-' . substr(sha1_file($f), 0, 12) . '.txt';
    if (!is_file($stamp)) @file_put_contents($stamp, (string) time());
    $first = (int) @file_get_contents($stamp) ?: time();
    if (time() - $first > 86400) { jds_json(['error' => 'expired'], 410); exit; }
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-store');
    readfile($f); exit;
}

try {
    $db = jds_db($c);

    // ---- no key needed ----
    if ($method === 'POST' && $parts === ['register']) {
        $b = body_json();
        if (!$b || !jds_hex($b['sync_id'] ?? '', 32) || !jds_hex($b['write_key'] ?? '', 64)
            || !in_array($b['consent'] ?? '', JDS_POLICY_VERSIONS, true)) {
            jds_json(['error' => 'bad request'], 400); exit;
        }
        $rc = $b['recovery'] ?? null;
        if ($rc !== null && !jds_is_code($rc)) { jds_json(['error' => 'bad request'], 400); exit; }
        $f = jds_flags_from(is_array($b['share'] ?? null) ? $b['share'] : []);
        $q = $db->prepare('INSERT IGNORE INTO users (sync_id, write_hash, recovery_hash, consent, created, last_sync, '
                          . implode(', ', JDS_CATEGORIES) . ') VALUES (?, ?, ?, ?, CURDATE(), CURDATE(), '
                          . implode(', ', array_fill(0, count(JDS_CATEGORIES), '?')) . ')');
        $q->execute(array_merge([strtolower($b['sync_id']), hash('sha256', strtolower($b['write_key'])),
                                 $rc === null ? null : hash('sha256', $rc), $b['consent']],
                                array_map('intval', array_values($f))));
        if ($q->rowCount() !== 1) { jds_json(['error' => 'exists'], 409); exit; }
        jds_json(['ok' => true], 201); exit;
    }

    if ($method === 'POST' && $parts === ['recover']) {           // a new computer: the recovery code
        $b = body_json();
        $code = $b['code'] ?? '';
        if (!jds_is_code($code)) { jds_json(['error' => 'bad code'], 400); exit; }
        $q = $db->prepare('SELECT sync_id FROM users WHERE recovery_hash = ?');
        $q->execute([hash('sha256', $code)]);
        $sync = $q->fetchColumn();
        if (!$sync) { jds_json(['error' => 'unknown recovery code'], 404); exit; }
        $key = bin2hex(random_bytes(32));
        $new = jds_new_code();
        $db->prepare('UPDATE users SET write_hash = ?, recovery_hash = ?, last_sync = CURDATE() WHERE sync_id = ?')
           ->execute([hash('sha256', $key), hash('sha256', $new), $sync]);
        $db->prepare('DELETE FROM login_codes WHERE sync_id = ?')->execute([$sync]);
        jds_json(['sync_id' => $sync, 'write_key' => $key, 'recovery' => $new, 'share' => jds_flags($db, $sync)]); exit;
    }

    if ($method === 'POST' && $parts === ['form']) {
        [$status, $out] = jds_form($db, $c, body_json(), $_SERVER['REMOTE_ADDR'] ?? '');
        jds_json($out, $status); exit;
    }

    if ($method === 'POST' && $parts === ['signin']) {
        $b = body_json();
        $code = strtolower($b['code'] ?? '');
        if (!jds_hex($code, 32)) { jds_json(['error' => 'bad code'], 400); exit; }
        $h = hash('sha256', $code);
        $q = $db->prepare('SELECT sync_id FROM login_codes WHERE code_hash = ? AND expires > NOW()');
        $q->execute([$h]);
        $sync = $q->fetchColumn();
        $db->prepare('DELETE FROM login_codes WHERE code_hash = ?')->execute([$h]);   // once, used or not
        if (!$sync) { jds_json(['error' => 'link used or expired: open it again from JustDashboards'], 401); exit; }
        $sid = bin2hex(random_bytes(32));
        $db->prepare('INSERT INTO web_sessions (id_hash, sync_id, expires) VALUES (?, ?, DATE_ADD(NOW(), INTERVAL ? DAY))')
           ->execute([hash('sha256', $sid), $sync, JDS_SESSION_DAYS]);
        jds_cookie($sid, JDS_SESSION_DAYS * 86400);
        jds_json(['ok' => true]); exit;
    }

    // ---- the web page: signed in with the cookie ----
    if ($parts && $parts[0] === 'me' || $parts === ['signout']) {
        $cookie = $_COOKIE[JDS_COOKIE] ?? '';
        $sync = null;
        if (jds_hex($cookie, 64)) {
            $q = $db->prepare('SELECT sync_id FROM web_sessions WHERE id_hash = ? AND expires > NOW()');
            $q->execute([hash('sha256', $cookie)]);
            $sync = $q->fetchColumn() ?: null;
        }
        if ($parts === ['signout']) {
            if (jds_hex($cookie, 64)) $db->prepare('DELETE FROM web_sessions WHERE id_hash = ?')->execute([hash('sha256', $cookie)]);
            jds_cookie('', 0);
            jds_json(['ok' => true]); exit;
        }
        if (!$sync) { jds_json(['error' => 'not signed in'], 401); exit; }
        if ($method === 'GET' && $parts === ['me', 'sessions']) {
            $q = $db->prepare('SELECT sport, session_id, session_date AS date FROM files WHERE sync_id = ?
                               ORDER BY session_date DESC, session_id DESC');
            $q->execute([$sync]);
            jds_json($q->fetchAll()); exit;
        }
        if ($method === 'GET' && $parts === ['me', 'snapshot']) {
            $sf = jds_snapshot_file($c['data_dir'], $sync);
            if (!is_file($sf)) { jds_json(['error' => 'no dashboards yet'], 404); exit; }
            header('Content-Type: application/json; charset=utf-8');
            header('Cache-Control: no-store');
            readfile($sf); exit;
        }
        if ($method === 'POST' && count($parts) === 4 && $parts[1] === 'projects' && $parts[3] === 'delete'
            && preg_match('/^[0-9a-f]{12}$/', $parts[2])) {
            $pid = $parts[2];
            $sf = jds_snapshot_file($c['data_dir'], $sync);
            $snap = is_file($sf) ? json_decode(file_get_contents($sf), true) : null;
            $p = is_array($snap) ? ($snap['projects'][$pid] ?? null) : null;
            if (!is_array($p)) { jds_json(['error' => 'no such project'], 404); exit; }
            $sids = array_values(array_filter(array_map(fn($d) => is_array($d) ? (string)($d['session'] ?? '') : '', $p['days'] ?? []),
                                              fn($x) => preg_match('/^[0-9a-f]{1,16}$/', $x)));
            $db->prepare('INSERT INTO project_deletes (sync_id, project_id, sessions, deleted) VALUES (?, ?, ?, CURDATE())
                          ON DUPLICATE KEY UPDATE sessions = VALUES(sessions)')
               ->execute([$sync, $pid, json_encode($sids)]);
            jds_drop_projects($snap, [$pid]);
            $out = json_encode($snap, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
            if (file_put_contents("$sf.tmp", $out) !== strlen($out) || !rename("$sf.tmp", $sf)) { jds_json(['error' => 'storage'], 500); exit; }
            jds_json(['ok' => true]); exit;
        }
        if ($method === 'GET' && count($parts) > 1 && $parts[1] === 'sessions' && ($sp = session_path($parts, 2))) {
            $file = "{$c['data_dir']}/$sync/{$sp[0]}/{$sp[1]}.json";
            if (!is_file($file)) { jds_json(['error' => 'not found'], 404); exit; }
            header('Content-Type: application/json; charset=utf-8');
            header('Cache-Control: no-store');
            readfile($file); exit;
        }
        jds_json(['error' => 'not found'], 404); exit;
    }

    // ---- the app: needs the write key ----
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

    if ($method === 'POST' && $parts === ['login-code']) {
        $code = bin2hex(random_bytes(16));
        $db->prepare('INSERT INTO login_codes (code_hash, sync_id, expires) VALUES (?, ?, DATE_ADD(NOW(), INTERVAL ? SECOND))')
           ->execute([hash('sha256', $code), $sync, JDS_CODE_SECONDS]);
        jds_json(['code' => $code, 'url' => "https://justdostuff.eu/d/#$code", 'expires_in' => JDS_CODE_SECONDS]); exit;
    }

    if ($method === 'PUT' && $parts === ['recovery']) {
        $b = body_json();
        if (!$b || !jds_is_code($b['code'] ?? null)) { jds_json(['error' => 'bad code'], 400); exit; }
        $q = $db->prepare('UPDATE IGNORE users SET recovery_hash = ? WHERE sync_id = ?');
        $q->execute([hash('sha256', $b['code']), $sync]);
        jds_json(['ok' => true]); exit;
    }

    if ($parts === ['share'] && $method === 'GET') { jds_json(jds_flags($db, $sync)); exit; }
    if ($parts === ['share'] && $method === 'PUT') {
        $b = body_json();
        if (!$b) { jds_json(['error' => 'bad request'], 400); exit; }
        $f = jds_flags_from($b);
        $set = implode(', ', array_map(fn($k) => "$k = ?", JDS_CATEGORIES));
        $db->prepare("UPDATE users SET $set WHERE sync_id = ?")->execute(array_merge(array_map('intval', array_values($f)), [$sync]));
        $n = jds_strip_all($db, $c['data_dir'], $sync, $f);
        jds_json(['ok' => true, 'share' => $f, 'sessions_changed' => $n]); exit;
    }

    if ($method === 'PUT' && $parts === ['snapshot']) {        // the web dashboards (sync2stuff.py dashboard_snapshot)
        $body = file_get_contents('php://input', false, null, 0, JDS_MAX_SNAPSHOT + 1);
        if (strlen($body) > JDS_MAX_SNAPSHOT) { jds_json(['error' => 'too large'], 413); exit; }
        $snap = json_decode($body, true);
        if (!is_array($snap) || !is_array($snap['sports'] ?? null)) { jds_json(['error' => 'not a dashboard snapshot'], 422); exit; }
        jds_strip_snapshot($snap, jds_flags($db, $sync));
        jds_drop_projects($snap, array_keys(jds_project_deletes($db, $sync)));   // deleted on the web, not yet in the app
        $sf = jds_snapshot_file($c['data_dir'], $sync);
        if (!is_dir(dirname($sf)) && !mkdir(dirname($sf), 0700, true)) { jds_json(['error' => 'storage'], 500); exit; }
        $out = json_encode($snap, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
        if (file_put_contents("$sf.tmp", $out) !== strlen($out) || !rename("$sf.tmp", $sf)) { jds_json(['error' => 'storage'], 500); exit; }
        jds_json(['ok' => true, 'bytes' => strlen($out)]); exit;
    }

    if ($method === 'GET' && $parts === ['project-deletes']) {
        $out = [];
        foreach (jds_project_deletes($db, $sync) as $pid => $sids) $out[] = ['project_id' => $pid, 'sessions' => $sids];
        jds_json($out); exit;
    }
    if ($method === 'POST' && $parts === ['project-deletes', 'done']) {
        $b = body_json();
        $ids = array_values(array_filter(is_array($b['ids'] ?? null) ? $b['ids'] : [], fn($x) => is_string($x) && preg_match('/^[0-9a-f]{12}$/', $x)));
        foreach ($ids as $pid) $db->prepare('DELETE FROM project_deletes WHERE sync_id = ? AND project_id = ?')->execute([$sync, $pid]);
        jds_json(['ok' => true, 'done' => count($ids)]); exit;
    }

    if ($method === 'GET' && $parts === ['sessions']) {
        $q = $db->prepare('SELECT sport, session_id, sha256 FROM files WHERE sync_id = ? ORDER BY sport, session_id');
        $q->execute([$sync]);
        jds_json($q->fetchAll()); exit;
    }

    if ($method === 'DELETE' && $parts === ['account']) {
        jds_delete_user($db, $c['data_dir'], $sync, 'user');
        jds_json(['ok' => true, 'deleted' => true]); exit;
    }

    if ($parts && $parts[0] === 'sessions' && ($sp = session_path($parts, 1))) {
        [$sport, $sid] = $sp;
        $file = "{$c['data_dir']}/$sync/$sport/$sid.json";

        if ($method === 'GET') {
            if (!is_file($file)) { jds_json(['error' => 'not found'], 404); exit; }
            header('Content-Type: application/json; charset=utf-8');
            header('Cache-Control: no-store');
            readfile($file); exit;
        }

        if ($method === 'PUT') {
            $body = file_get_contents('php://input', false, null, 0, JDS_MAX_RECORD + 1);
            if (strlen($body) > JDS_MAX_RECORD) { jds_json(['error' => 'too large'], 413); exit; }
            $rec = json_decode($body, true);
            $date = is_array($rec) ? ($rec['date'] ?? '') : '';
            if (!is_array($rec) || !is_string($date) || !preg_match('/^\d{4}-\d{2}-\d{2}$/', $date) || !checkdate(
                    (int)substr($date, 5, 2), (int)substr($date, 8, 2), (int)substr($date, 0, 4))) {
                jds_json(['error' => 'not a session record (JSON with a "date": "YYYY-MM-DD")'], 422); exit;
            }
            if (jds_strip($rec, jds_flags($db, $sync))) {             // the app should strip it; never store it anyway
                $body = json_encode($rec, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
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
