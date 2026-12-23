<?php
declare(strict_types=1);
ini_set('display_errors', '0');
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
if (($_SERVER['HTTP_ORIGIN'] ?? '') === 'https://ptz-arcades.onrender.com') {
    header('Access-Control-Allow-Origin: https://ptz-arcades.onrender.com');
    header('Vary: Origin');
    header('Access-Control-Allow-Headers: Content-Type, X-Telegram-Init-Data');
    header('Access-Control-Allow-Methods: GET, POST, OPTIONS');
}
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') { http_response_code(204); exit; }
function reply(int $status, array $body): never {
    http_response_code($status);
    echo json_encode($body, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    exit;
}
$configFile = __DIR__ . '/ptz-config.php';
$config = is_file($configFile) ? require $configFile : [];
$token = (string)($config['telegram_token'] ?? '');
if ($token === '' && empty($config['allow_anonymous'])) reply(503, ['error'=>'Server configuration required']);
$telegramId = null;
if ($token !== '') {
    $raw = $_SERVER['HTTP_X_TELEGRAM_INIT_DATA'] ?? '';
    parse_str($raw, $parts);
    $given = $parts['hash'] ?? '';
    unset($parts['hash']);
    if (!is_string($given) || !preg_match('/^[a-f0-9]{64}$/D', $given)) reply(401, ['error'=>'Telegram authentication required']);
    ksort($parts, SORT_STRING);
    $lines = [];
    foreach ($parts as $key => $value) {
        if (!is_string($value)) reply(401, ['error'=>'Invalid authentication']);
        $lines[] = $key . '=' . $value;
    }
    $key = hash_hmac('sha256', $token, 'WebAppData', true);
    $age = time() - (int)($parts['auth_date'] ?? 0);
    $user = json_decode($parts['user'] ?? '', true);
    if (!hash_equals(hash_hmac('sha256', implode("\n", $lines), $key), $given) ||
        $age < -300 || $age > 604800 || !isset($user['id']) || !is_int($user['id'])) {
        reply(401, ['error'=>'Invalid authentication']);
    }
    $telegramId = (string)$user['id'];
}
if (getenv('HTTPS') === 'off') { /* HTTPS is configured at the hosting layer. */ }
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if (!preg_match('~^/api/(glc|alba|helen|vik|royal)/(records|score)$~D', $path, $m)) reply(404, ['error'=>'not found']);
[$all, $game, $action] = $m;
$dir = __DIR__ . '/ptz-private';
if (!is_dir($dir) && !mkdir($dir, 0700, true) && !is_dir($dir)) reply(500, ['error'=>'storage unavailable']);
$lock = fopen($dir . '/records-lock.php', 'c');
if (!$lock || !flock($lock, $action === 'score' ? LOCK_EX : LOCK_SH)) reply(500, ['error'=>'storage unavailable']);
try {
    $file = $dir . '/records.php';
    $guard = "<?php exit; ?>\n";
    $contents = is_file($file) ? file_get_contents($file) : null;
    if ($contents !== null && !str_starts_with($contents, $guard)) throw new RuntimeException('Invalid storage');
    $db = $contents !== null ? json_decode(substr($contents, strlen($guard)), true, 512, JSON_THROW_ON_ERROR) : [];
    if (!is_array($db)) throw new RuntimeException('Invalid database');
    if ($action === 'records' && $_SERVER['REQUEST_METHOD'] === 'GET') {
        $rows = array_values($db[$game] ?? []);
        usort($rows, fn($a,$b) => $game === 'glc'
            ? (($b['sum'] <=> $a['sum']) ?: ($b['throw'] <=> $a['throw']) ?: ($b['chain'] <=> $a['chain']))
            : (($b['distance'] <=> $a['distance']) ?: strcmp($a['nick'],$b['nick'])));
        if ($game !== 'glc') $rows = array_slice($rows, 0, 1000);
        flock($lock, LOCK_UN); fclose($lock);
        reply(200, ['records'=>$rows]);
    }
    if ($action !== 'score' || $_SERVER['REQUEST_METHOD'] !== 'POST') reply(405, ['error'=>'method']);
    $raw = file_get_contents('php://input', false, null, 0, 8193);
    if ($raw === false || strlen($raw) > 8192) reply(400, ['error'=>'length']);
    $p = json_decode($raw, true);
    $nick = $p['nick'] ?? null;
    $id = $p['id'] ?? null;
    if (!is_string($nick) || !is_string($id) || !preg_match('/^[A-Za-z0-9_-]{8,80}$/D', $id)) reply(400, ['error'=>'profile']);
    $nick = preg_replace('/\s+/u', ' ', trim($nick));
    if (!$nick || !preg_match('/^.{2,24}$/usD', $nick) || preg_match('/\p{Cc}/u', $nick)) reply(400, ['error'=>'profile']);
    if ($telegramId !== null) {
        $fold = function_exists('mb_convert_case') ? mb_convert_case($nick, MB_CASE_FOLD, 'UTF-8') : strtolower($nick);
        $id = hash('sha256', 'tg:' . $telegramId . ':' . $fold);
    }
    $fields = $game === 'glc' ? ['throw'=>10000, 'sum'=>50000, 'chain'=>2000] : ['distance'=>($game === 'royal' ? 500000 : 100000)];
    $record = [];
    foreach ($fields as $field=>$limit) {
        $v = $p[$field] ?? null;
        if ((!is_int($v) && !is_float($v)) || !is_finite((float)$v) || $v < 0 || $v > $limit ||
            (($field === 'chain' || $game === 'vik') && floor($v) != $v)) reply(400, ['error'=>'score']);
        $record[$field] = ($field === 'chain' || $game === 'vik') ? (int)$v : round((float)$v, 2);
    }
    if ($game === 'glc' && $record['sum'] > 5*$record['throw'] + 0.1) reply(400, ['error'=>'score']);
    $old = $db[$game][$id] ?? [];
    foreach ($record as $field=>$value) $record[$field] = max($value, $old[$field] ?? 0);
    $db[$game][$id] = ['id'=>$id, 'nick'=>$nick] + $record;
    $json = $guard . json_encode($db, JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    $tmp = tempnam($dir, 'records-');
    if ($tmp === false || file_put_contents($tmp, $json) !== strlen($json)) throw new RuntimeException('Write failed');
    chmod($tmp, 0600);
    if (is_file($file)) copy($file, $dir . '/records-previous.php');
    if (!rename($tmp, $file)) throw new RuntimeException('Replace failed');
    flock($lock, LOCK_UN); fclose($lock);
    reply(200, ['ok'=>true, 'id'=>$id, 'record'=>$record]);
} catch (Throwable $e) {
    error_log('PTZ storage error: ' . $e->getMessage());
    reply(500, ['error'=>'storage unavailable']);
}
