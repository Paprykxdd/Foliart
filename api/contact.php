<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['ok' => false, 'error' => 'Method not allowed']);
    exit;
}

$raw = file_get_contents('php://input');
$data = json_decode($raw ?: '', true);
if (!is_array($data)) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Nieprawidłowe dane.']);
    exit;
}

$honeypot = trim((string) ($data['extra_info'] ?? ''));
if ($honeypot !== '') {
    echo json_encode(['ok' => true, 'ticket' => '0000/0000']);
    exit;
}

$ts = (int) ($data['_ts'] ?? 0);
$ageMs = (int) round(microtime(true) * 1000) - $ts;
if ($ts && ($ageMs < 1000 || $ageMs > 3600000)) {
    echo json_encode(['ok' => true, 'ticket' => '0000/0000']);
    exit;
}

$name = trim((string) ($data['name'] ?? ''));
$phone = trim((string) ($data['phone'] ?? ''));
$email = trim((string) ($data['email'] ?? ''));
$city = trim((string) ($data['city'] ?? ''));
$message = trim((string) ($data['message'] ?? ''));
$consent = !empty($data['consent']);

if ($name === '' || mb_strlen($name) > 100) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Podaj imię i nazwisko lub nazwę firmy.']);
    exit;
}
if (!preg_match('/^[\d\s+\-]{9,20}$/', $phone)) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Podaj poprawny numer telefonu (min. 9 cyfr).']);
    exit;
}
if (!filter_var($email, FILTER_VALIDATE_EMAIL) || mb_strlen($email) > 150) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Podaj poprawny adres e-mail.']);
    exit;
}
if (mb_strlen($city) > 100 || mb_strlen($message) > 1000) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Nieprawidłowa długość pól.']);
    exit;
}
if (!$consent) {
    http_response_code(400);
    echo json_encode(['ok' => false, 'error' => 'Zgoda na przetwarzanie danych jest wymagana, aby wysłać zapytanie.']);
    exit;
}

$dataDir = dirname(__DIR__) . '/data';
if (!is_dir($dataDir)) {
    mkdir($dataDir, 0750, true);
}

$counterFile = $dataDir . '/counter.json';
$fp = fopen($counterFile, 'c+');
if ($fp === false) {
    http_response_code(500);
    echo json_encode(['ok' => false, 'error' => 'Nie udało się zapisać zgłoszenia.']);
    exit;
}
flock($fp, LOCK_EX);
$rawCounter = stream_get_contents($fp);
$counter = json_decode($rawCounter ?: '', true);
$year = (int) date('Y');
if (!is_array($counter) || (int) ($counter['year'] ?? 0) !== $year) {
    $counter = ['year' => $year, 'n' => 0];
}
$counter['n'] = (int) ($counter['n'] ?? 0) + 1;
rewind($fp);
ftruncate($fp, 0);
fwrite($fp, json_encode($counter));
fflush($fp);
flock($fp, LOCK_UN);
fclose($fp);

$ticket = sprintf('%d/%04d', $year, $counter['n']);
$now = date('d.m.Y, H:i');

$labels = [
    'meble' => 'Meble',
    'samochody' => 'Samochody',
    'szklenia' => 'Szklenia',
    'sciany' => 'Ściany',
    'komercyjny' => 'Projekt komercyjny',
];
$clientLabels = [
    'indywidualny' => 'Indywidualny',
    'firmowy' => 'Firmowy',
];

$record = [
    'ticket' => $ticket,
    'submitted_at' => $now,
    'typklienta' => mb_substr(trim((string) ($data['typklienta'] ?? '')), 0, 40),
    'typ' => mb_substr(trim((string) ($data['typ'] ?? '')), 0, 40),
    'zakres' => mb_substr(trim((string) ($data['zakres'] ?? '')), 0, 120),
    'name' => mb_substr($name, 0, 100),
    'phone' => mb_substr($phone, 0, 20),
    'email' => mb_substr($email, 0, 150),
    'city' => mb_substr($city, 0, 100),
    'message' => mb_substr($message, 0, 1000),
];

$inquiriesFile = $dataDir . '/inquiries.json';
$ifp = fopen($inquiriesFile, 'c+');
if ($ifp !== false) {
    flock($ifp, LOCK_EX);
    $existing = stream_get_contents($ifp);
    $items = json_decode($existing ?: '', true);
    if (!is_array($items)) {
        $items = [];
    }
    $items[] = $record;
    rewind($ifp);
    ftruncate($ifp, 0);
    fwrite($ifp, json_encode($items, JSON_UNESCAPED_UNICODE | JSON_PRETTY_PRINT));
    fflush($ifp);
    flock($ifp, LOCK_UN);
    fclose($ifp);
}

$category = $labels[$record['typ']] ?? $record['typ'];
$client = $clientLabels[$record['typklienta']] ?? $record['typklienta'];
$body = "Nr zgłoszenia: {$ticket}\n"
    . "Data i godzina: {$now}\n\n"
    . "TYP KLIENTA: {$client}\n"
    . "RODZAJ ZLECENIA: {$category}\n"
    . "ZAKRES PRAC: {$record['zakres']}\n\n"
    . "DANE KONTAKTOWE\n"
    . "Imię i nazwisko / firma: {$record['name']}\n"
    . "Telefon: {$record['phone']}\n"
    . "E-mail: {$record['email']}\n"
    . "Miasto / adres realizacji: " . ($record['city'] !== '' ? $record['city'] : '—') . "\n\n"
    . "WIADOMOŚĆ\n"
    . ($record['message'] !== '' ? $record['message'] : '—') . "\n\n"
    . "---\nZgłoszenie wysłane przez formularz na foliart.pl\n";

$to = getenv('CONTACT_FORM_EMAIL') ?: 'kontakt@foliart.pl';
$subject = "[Foliart] Nowe zapytanie #{$ticket} — {$category}";
$headers = 'Content-Type: text/plain; charset=UTF-8' . "\r\n"
    . 'From: ' . $to . "\r\n"
    . 'Reply-To: ' . $record['email'];

@mail($to, '=?UTF-8?B?' . base64_encode($subject) . '?=', $body, $headers);

echo json_encode(['ok' => true, 'ticket' => $ticket], JSON_UNESCAPED_UNICODE);
