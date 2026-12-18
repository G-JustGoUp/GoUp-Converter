<?php
// Shared by the sync API. Loads ~/jds-config.php (outside public_html).

const JDS_SPORTS = ['boulder', 'climb', 'run'];
const JDS_MAX_RECORD = 524288;          // 512 KB per session record
const JDS_RETENTION_MONTHS = 12;        // deleted after this long without a sync
const JDS_POLICY_VERSIONS = ['2026-12-16'];
const JDS_CODE_SECONDS = 120;           // a one-time code from the app works this long
const JDS_SESSION_DAYS = 7;             // a web sign-in lasts this long
const JDS_COOKIE = 'jds_session';
// Data the user shares only with its own toggle in Sync2Stuff. In a session record each is one
// top-level key, so whatever is off is never stored, and switching it off deletes it everywhere.
//   heart_rate:   heart-rate series, average and max, recovery after tries, calories, aerobic/anaerobic estimates
//   body_battery: Body Battery at the start and end
//   stress:       stress at the start and end
//   location:     GPS position (and the place name it gives)
//   atmospheric:  Atmospheric Info: weather (outside temperature, humidity) and air pressure per try
//   skin_temp:    skin (wrist) temperature
const JDS_CATEGORIES = ['heart_rate', 'body_battery', 'stress', 'location', 'atmospheric', 'skin_temp'];
// Never stored, whatever the toggles: the watch's serial number (record key watch.serial).
const JDS_NEVER = [['watch', 'serial']];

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
    foreach (['files', 'login_codes', 'web_sessions', 'project_deletes'] as $t) {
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

// The user's toggles as [category => bool].
function jds_flags(PDO $db, string $syncId): array {
    $q = $db->prepare('SELECT ' . implode(', ', JDS_CATEGORIES) . ' FROM users WHERE sync_id = ?');
    $q->execute([$syncId]);
    $row = $q->fetch() ?: [];
    $out = [];
    foreach (JDS_CATEGORIES as $k) $out[$k] = !empty($row[$k]);
    return $out;
}

// Recovery codes: 40 characters of Crockford base32 (no I, L, O, U), 200 random bits; stored as SHA-256.
const JDS_CODE_ALPHA = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';

function jds_is_code($c): bool {
    return is_string($c) && preg_match('/^[0-9A-HJKMNP-TV-Z]{40}$/', $c) === 1;
}

function jds_new_code(): string {
    $c = '';
    for ($i = 0; $i < 40; $i++) $c .= JDS_CODE_ALPHA[random_int(0, 31)];
    return $c;
}

// The session line inside a record ("source", from 0.3.7) with every field whose toggle is off blanked.
// Same as goupconverter/syncrecord.py strip_line.
const JDS_LINE_HEAD = ['heart_rate' => [3, 4, 5, 6, 7], 'body_battery' => [8, 9], 'stress' => [10, 11],
                       'atmospheric' => [12, 13], 'skin_temp' => [14], 'location' => [16]];

function jds_strip_line(string $line, array $flags): string {
    $parts = explode('|', $line);
    if (count($parts) > 2) {
        $head = explode(',', $parts[2]);
        foreach (JDS_LINE_HEAD as $k => $ix) {
            if (empty($flags[$k])) foreach ($ix as $i) if ($i < count($head)) $head[$i] = '';
        }
        $parts[2] = implode(',', $head);
    }
    if (count($parts) > 3 && $parts[3] !== '') {
        $tries = [];
        foreach (explode(';', $parts[3]) as $a) {
            $f = explode(',', $a);
            if (empty($flags['heart_rate']) && count($f) > 7) $f[7] = '0';
            $press = str_starts_with($line, 'R1|') ? 15 : 10;     // JustGoHigher climbs keep their air pressure in field 15
            if (empty($flags['atmospheric']) && count($f) > $press) $f[$press] = '';
            $tries[] = implode(',', $f);
        }
        $parts[3] = implode(';', $tries);
    }
    if (count($parts) > 4 && empty($flags['heart_rate'])) $parts[4] = '';
    return implode('|', $parts);
}

// Removes every category that is off from a decoded session record; returns how many it removed.
function jds_strip(array &$rec, array $flags): int {
    $n = 0;
    foreach (JDS_CATEGORIES as $k) {
        if (empty($flags[$k]) && array_key_exists($k, $rec)) { unset($rec[$k]); $n++; }
    }
    foreach (JDS_NEVER as [$a, $b]) {
        if (is_array($rec[$a] ?? null) && array_key_exists($b, $rec[$a])) { unset($rec[$a][$b]); $n++; }
    }
    if (is_array($rec['source'] ?? null) && is_string($rec['source']['line'] ?? null)) {
        $line = jds_strip_line($rec['source']['line'], $flags);
        if ($line !== $rec['source']['line']) { $rec['source']['line'] = $line; $n++; }
    }
    return $n;
}

const JDS_MAX_SNAPSHOT = 8388608;     // 8 MB: the web dashboards (snapshot.json)
const JDS_SHOWN = ['heart_rate' => 'Heart rate', 'body_battery' => 'Body Battery', 'location' => 'Location'];

// The web dashboards: removes what the user doesn't share from every dashboard in a snapshot
// (the app does the same before uploading; goupconverter/sync2stuff.py strip_dashboard).
// Removes deleted projects (ids) from a web snapshot: the project pages and the Projects cards.
function jds_drop_projects(array &$snap, array $ids): void {
    if (!$ids) return;
    foreach ($ids as $id) unset($snap['projects'][$id]);
    foreach (($snap['sports'] ?? []) as $sport => $one) {
        foreach (($one['ranges'] ?? []) as $i => $d) {
            if (!is_array($d) || !is_array($d['projects'] ?? null)) continue;
            $snap['sports'][$sport]['ranges'][$i]['projects'] = array_values(array_filter($d['projects'],
                fn($p) => !is_array($p) || !in_array($p['id'] ?? null, $ids, true)));
        }
    }
}

function jds_strip_snapshot(array &$snap, array $flags): void {
    $hr = !empty($flags['heart_rate']); $bb = !empty($flags['body_battery']); $loc = !empty($flags['location']);
    foreach (($snap['projects'] ?? []) as $id => $p) {           // the project pages (as sync2stuff.strip_project)
        if (!is_array($p)) continue;
        if (!$loc) $p['place'] = '';
        if (!$hr) $p['max_hr'] = null;
        foreach (($p['days'] ?? []) as $j => $day) {
            if (!is_array($day)) continue;
            if (!$bb) $day['bb'] = [null, null];
            if (empty($flags['stress'])) $day['stress'] = [null, null];
            if (empty($flags['skin_temp'])) $day['skin'] = null;
            if (empty($flags['atmospheric'])) { $day['air'] = null; $day['humidity'] = null; }
            if (!$hr) foreach (($day['tries'] ?? []) as $k => $t) {
                if (is_array($t)) $day['tries'][$k] = array_merge($t, ['hr' => [], 'hr_avg' => null, 'hr_max' => null, 'hrr' => null]);
            }
            $p['days'][$j] = $day;
        }
        $snap['projects'][$id] = $p;
    }
    foreach (($snap['sports'] ?? []) as $sport => $one) {
        foreach (($one['ranges'] ?? []) as $i => $d) {
            if (!is_array($d)) continue;
            foreach (($d['sessions'] ?? []) as $j => $s) {
                if (!is_array($s)) continue;
                if (is_array($s['hr'] ?? null)) {
                    if (!$hr) {
                        foreach (['avg', 'max', 'wall', 'rest', 'recovery', 'ae', 'an'] as $k) $s['hr'][$k] = null;
                        $s['hr']['zones'] = [0, 0, 0, 0, 0];
                    }
                    if (!$bb) $s['hr']['bb'] = [null, null];
                    if (!$hr && !$bb) $s['hr'] = null;
                }
                if (!$loc) $s['place'] = '';
                $d['sessions'][$j] = $s;
            }
            if (!$hr) $d['max_hr'] = null;
            if (!$loc) foreach (($d['projects'] ?? []) as $j => $p) if (is_array($p)) $d['projects'][$j]['place'] = '';
            $d['off'] = array_values(array_map(fn($k) => JDS_SHOWN[$k], array_filter(array_keys(JDS_SHOWN), fn($k) => empty($flags[$k]))));
            $snap['sports'][$sport]['ranges'][$i] = $d;
        }
    }
}

function jds_snapshot_file(string $dataDir, string $syncId): string {
    return "$dataDir/$syncId/snapshot.json";
}

// Applies the toggles to every stored record of a user (after one was switched off).
function jds_strip_all(PDO $db, string $dataDir, string $syncId, array $flags): int {
    $q = $db->prepare('SELECT sport, session_id FROM files WHERE sync_id = ?');
    $q->execute([$syncId]);
    $up = $db->prepare('UPDATE files SET size = ?, sha256 = ? WHERE sync_id = ? AND sport = ? AND session_id = ?');
    $changed = 0;
    foreach ($q->fetchAll() as $f) {
        $file = "$dataDir/$syncId/{$f['sport']}/{$f['session_id']}.json";
        $rec = is_file($file) ? json_decode(file_get_contents($file), true) : null;
        if (!is_array($rec) || !jds_strip($rec, $flags)) continue;
        $body = json_encode($rec, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
        file_put_contents("$file.tmp", $body);
        rename("$file.tmp", $file);
        $up->execute([strlen($body), hash('sha256', $body), $syncId, $f['sport'], $f['session_id']]);
        $changed++;
    }
    $sf = jds_snapshot_file($dataDir, $syncId);               // and the web dashboards
    $snap = is_file($sf) ? json_decode(file_get_contents($sf), true) : null;
    if (is_array($snap)) {
        jds_strip_snapshot($snap, $flags);
        file_put_contents("$sf.tmp", json_encode($snap, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION));
        rename("$sf.tmp", $sf);
    }
    return $changed;
}

// Toggles from a request body: {"heart_rate": true, ...}; anything missing or not true is off.
function jds_flags_from(array $b): array {
    $out = [];
    foreach (JDS_CATEGORIES as $k) $out[$k] = ($b[$k] ?? false) === true;
    return $out;
}

// ---- database updates (migrations/*.sql), see migrate.php ----
function jds_migration_files(): array {
    $f = glob(__DIR__ . '/migrations/*.sql') ?: [];
    sort($f, SORT_STRING);
    return $f;
}

function jds_migration_table(PDO $db): void {
    $db->exec("CREATE TABLE IF NOT EXISTS schema_migrations (
        name     VARCHAR(100) NOT NULL PRIMARY KEY,
        applied  DATETIME     NULL,
        error    TEXT         NULL,
        tried    DATETIME     NOT NULL
      ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4");
}

// What health.php shows: updates not yet applied, and the last error if one failed.
function jds_migration_status(PDO $db): array {
    jds_migration_table($db);
    $done = $db->query('SELECT name, applied, error FROM schema_migrations')->fetchAll(PDO::FETCH_UNIQUE);
    $pending = []; $failed = null;
    foreach (jds_migration_files() as $f) {
        $n = basename($f, '.sql');
        $row = $done[$n] ?? null;
        if ($row && $row['applied']) continue;
        $pending[] = $n;
        if ($row && $row['error'] && !$failed) $failed = ['name' => $n, 'error' => $row['error']];
    }
    return ['pending' => $pending, 'failed' => $failed];
}

// Splits a file on semicolons at line ends; strips -- comments. Enough for our own files.
function jds_sql_statements(string $sql): array {
    $sql = preg_replace('/^\s*--.*$/m', '', $sql);
    return array_values(array_filter(array_map('trim', preg_split('/;\s*$/m', $sql)), 'strlen'));
}

function jds_migrate(PDO $db): array {
    jds_migration_table($db);
    $out = ['applied' => [], 'failed' => null, 'error' => null];
    // deploy and cron could start together: only one runs
    if (!$db->query("SELECT GET_LOCK('jds_migrate', 30)")->fetchColumn()) {
        $out['failed'] = '(lock)'; $out['error'] = 'another update run is busy';
        return $out;
    }
    try {
        $done = $db->query('SELECT name FROM schema_migrations WHERE applied IS NOT NULL')->fetchAll(PDO::FETCH_COLUMN);
        $mark = $db->prepare('INSERT INTO schema_migrations (name, applied, error, tried) VALUES (?, ?, ?, NOW())
                              ON DUPLICATE KEY UPDATE applied = VALUES(applied), error = VALUES(error), tried = NOW()');
        foreach (jds_migration_files() as $f) {
            $n = basename($f, '.sql');
            if (in_array($n, $done, true)) continue;
            try {
                foreach (jds_sql_statements(file_get_contents($f)) as $s) $db->exec($s);
                $mark->execute([$n, date('Y-m-d H:i:s'), null]);
                $out['applied'][] = $n;
            } catch (Throwable $e) {
                $mark->execute([$n, null, substr($e->getMessage(), 0, 1000)]);
                $out['failed'] = $n; $out['error'] = $e->getMessage();
                break;              // later files may depend on this one
            }
        }
    } finally {
        $db->query("SELECT RELEASE_LOCK('jds_migrate')");
    }
    return $out;
}

// ---- Forms on the site: region request (JustGoUp), idea, contact ----
// kind => where its email goes (override with notify_<kind> in jds-config.php)
const JDS_FORMS = ['region' => 'admin@justdostuff.eu', 'idea' => 'ideas@justdostuff.eu', 'contact' => 'admin@justdostuff.eu'];
// The idea form's "About" choices (web/make_pages.py app_options: keep in step)
const JDS_IDEA_ABOUT = ['justdashboards' => 'JustDashboards', 'justgoup' => 'JustGoUp', 'justgohigher' => 'JustGoHigher',
    'justgofurther' => 'JustGoFurther', 'justpushmore' => 'JustPushMore', 'justpullharder' => 'JustPullHarder',
    'justpumpmore' => 'JustPumpMore', 'site' => 'The website'];
const JDS_FORM_PER_IP = 2;       // sends per visitor per day, for each form
const JDS_FORM_PER_DAY = 100;    // all forms and visitors together, per day: a flood stops here
const JDS_FORM_MIN_MS = 3000;    // a person takes longer than this to fill a form
const JDS_FORM_KEEP_MONTHS = 12; // kept this long after the last send (region: after its last ask)

// Trimmed text, at most $max characters; control characters removed (line breaks kept if $multiline). Null if empty.
function jds_text($v, int $max, bool $multiline = false): ?string {
    if (!is_string($v) || !mb_check_encoding($v, 'UTF-8')) return null;
    $v = $multiline ? preg_replace("/[^\\P{C}\n]/u", '', str_replace("\r", '', $v))
                    : preg_replace('/\p{C}/u', ' ', $v);
    if ($v === null) return null;
    $v = trim(preg_replace($multiline ? "/[ \t]+/" : '/\s+/', ' ', $v));
    if ($multiline) $v = preg_replace("/\n{3,}/", "\n\n", $v);
    return $v === '' ? null : mb_substr($v, 0, $max);
}

// Handles POST /api/form. Returns [http status, JSON body].
//   {kind: "region", region, gyms, email?}   {kind: "idea", text, email?}   {kind: "contact", text, email}
// plus ms (time since the page opened) and website (a hidden field only bots fill).
function jds_form(PDO $db, array $c, ?array $b, string $ip): array {
    $kind = $b['kind'] ?? '';
    if (!$b || !is_string($kind) || !isset(JDS_FORMS[$kind])) return [400, ['error' => 'bad request']];
    // A bot fills the hidden field or sends at once: answer as if it worked, store nothing.
    if (!empty($b['website']) || (int)($b['ms'] ?? 0) < JDS_FORM_MIN_MS) return [200, ['ok' => true]];

    $email = jds_text($b['email'] ?? null, 200);
    if ($email !== null && !filter_var($email, FILTER_VALIDATE_EMAIL)) return [400, ['error' => 'That email address looks wrong.']];
    if ($kind === 'region') {
        $region = jds_text($b['region'] ?? null, 120);
        $text = jds_text($b['gyms'] ?? null, 1500, true);
        if (!$region || mb_strlen($region) < 2 || !$text) return [400, ['error' => 'Please fill in the region and at least one gym.']];
    } else {
        $text = jds_text($b['text'] ?? null, 3000, true);
        if (!$text || mb_strlen($text) < 5) return [400, ['error' => 'Please write a few words first.']];
        if ($kind === 'contact' && $email === null) return [400, ['error' => 'Please add your email, so we can answer.']];
        if ($kind === 'idea') {                 // what it's about, kept at the top of the idea (no new column)
            $about = JDS_IDEA_ABOUT[$b['app'] ?? ''] ?? null;
            if ($about === null) return [400, ['error' => "Please pick what it's about."]];
            $text = "About: $about\n\n$text";
        }
    }

    // Limits first, so a flood costs one or two small queries each.
    $total = (int)$db->query('SELECT COALESCE(SUM(n), 0) FROM request_limits WHERE day = CURDATE()')->fetchColumn();
    if ($total >= JDS_FORM_PER_DAY) return [429, ['error' => 'Too many messages today. Please try again tomorrow.']];
    // Keyed with a secret that never leaves the server, and the day: not reversible, not linkable across days.
    $who = hash_hmac('sha256', date('Y-m-d') . "|$kind|$ip", 'jds-forms|' . $c['db_pass']);
    $q = $db->prepare('SELECT n FROM request_limits WHERE ip_hash = ? AND day = CURDATE()');
    $q->execute([$who]);
    if ((int)$q->fetchColumn() >= JDS_FORM_PER_IP) {   // refused sends aren't counted, so they can't fill the daily cap
        return [429, ['error' => 'You can send this form ' . JDS_FORM_PER_IP . ' times a day. Please try again tomorrow.']];
    }
    $db->prepare('INSERT INTO request_limits (ip_hash, day, n) VALUES (?, CURDATE(), 1)
                  ON DUPLICATE KEY UPDATE n = n + 1')->execute([$who]);

    $to = $c['notify_' . $kind] ?? JDS_FORMS[$kind];
    if ($kind !== 'region') {
        $db->prepare('INSERT INTO messages (kind, text, email, created) VALUES (?, ?, ?, NOW())')->execute([$kind, $text, $email]);
        $first = mb_substr(strtok($kind === 'idea' ? preg_replace('/^About: [^\n]*\n\n/', '', $text) : $text, "\n"), 0, 60);
        $subject = $kind === 'idea' ? 'Idea (' . (JDS_IDEA_ABOUT[$b['app']] ?? '?') . '): ' : 'Contact: ';
        jds_notify($to, $subject . $first,
            "$text\n\nFrom: " . ($email ?? '(no email)') . "\n", $email);
        return [201, ['ok' => true]];
    }

    $key = mb_substr(preg_replace('/[^\p{L}\p{N}]+/u', '', mb_strtolower($region)), 0, 120);
    $q = $db->prepare("SELECT id, gyms, emails FROM region_requests WHERE region_key = ? AND status = 'new'");
    $q->execute([$key]);
    if ($row = $q->fetch()) {                 // asked before: add to it
        $g = $row['gyms'];
        if (mb_stripos($g, $text) === false) $g = mb_substr($g . "\n---\n" . $text, 0, 20000);
        $e = $row['emails'];
        if ($email !== null && mb_stripos((string)$e, $email) === false) $e = mb_substr(trim($e . "\n" . $email), 0, 5000);
        $db->prepare('UPDATE region_requests SET gyms = ?, emails = ?, asks = asks + 1, last_ask = NOW() WHERE id = ?')
           ->execute([$g, $e, $row['id']]);
        return [200, ['ok' => true, 'again' => true]];
    }
    $db->prepare('INSERT INTO region_requests (region, region_key, gyms, emails, created, last_ask)
                  VALUES (?, ?, ?, ?, NOW(), NOW())')->execute([$region, $key, $text, $email]);
    jds_notify($to, "JustGoUp region request: $region",
        "Region: $region\n\nGyms:\n$text\n\nEmail: " . ($email ?? '(none)') .
        "\n\nAll requests: phpMyAdmin, table region_requests (asks = how many asked).\n", $email);
    return [201, ['ok' => true]];
}

// Sends a plain-text email. Best effort: a failure is only logged (the message is in the database anyway).
function jds_notify(string $to, string $subject, string $text, ?string $replyTo = null): void {
    if (!$to || !function_exists('mail')) return;
    $subject = '=?UTF-8?B?' . base64_encode(mb_substr(str_replace(["\r", "\n"], ' ', $subject), 0, 150)) . '?=';
    $h = "From: JustDoStuff.eu <no-reply@justdostuff.eu>\r\nContent-Type: text/plain; charset=utf-8";
    if ($replyTo) $h .= "\r\nReply-To: $replyTo";   // validated by FILTER_VALIDATE_EMAIL: no line breaks
    if (!@mail($to, $subject, $text, $h)) error_log('jds notify: mail() failed');
}

// The projects deleted on the web that the app hasn't applied yet: [project id => [session ids]].
function jds_project_deletes(PDO $db, string $syncId): array {
    $q = $db->prepare('SELECT project_id, sessions FROM project_deletes WHERE sync_id = ?');
    $q->execute([$syncId]);
    $out = [];
    foreach ($q->fetchAll() as $r) $out[$r['project_id']] = json_decode($r['sessions'], true) ?: [];
    return $out;
}
