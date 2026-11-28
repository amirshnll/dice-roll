<?php

function simulate(int $size): array
{
    $faces = array_fill(0, 6, ['count' => 0, 'first' => 0, 'last' => -1, 'max_run' => 0, 'max_gap' => 0]);
    $firstFace = $previous = -1;
    $run = $leadingRun = $adjacentMatches = 0;
    for ($i = 0; $i < $size; $i++) {
        $face = mt_rand(0, 5);
        $stats = &$faces[$face];
        if ($stats['count'] === 0) {
            $stats['first'] = $i;
        }
        $stats['max_gap'] = max($stats['max_gap'], $i - $stats['last'] - 1);
        $stats['last'] = $i;
        $stats['count']++;
        if ($face === $previous) {
            $run++;
            $adjacentMatches++;
        } else {
            $previous = $face;
            $run = 1;
        }
        $stats['max_run'] = max($stats['max_run'], $run);
        if ($run === $i + 1) {
            $leadingRun = $run;
            $firstFace = $face;
        }
    }
    return [
        'size' => $size,
        'leading_run' => $leadingRun,
        'trailing_run' => $run,
        'faces' => $faces,
        'first_face' => $firstFace,
        'last_face' => $previous,
        'adjacent_matches' => $adjacentMatches,
    ];
}

function countAdjacentMatches(array $parts): int
{
    $count = 0;
    $previous = -1;
    foreach ($parts as $part) {
        $count += $part['adjacent_matches'] + (int) ($part['first_face'] === $previous);
        $previous = $part['last_face'];
    }
    return $count;
}

function mergeParts(array $parts, int $rolls): array
{
    $faces = [];
    for ($face = 0; $face < 6; $face++) {
        $count = $maxRun = $maxGap = 0;
        $offset = $suffix = 0;
        $lastSeen = -1;
        foreach ($parts as $part) {
            $size = $part['size'];
            $stats = $part['faces'][$face];
            if ($stats['count'] > 0) {
                $count += $stats['count'];
                $maxRun = max($maxRun, $stats['max_run']);
                $maxGap = max($maxGap, $stats['max_gap'], $offset + $stats['first'] - $lastSeen - 1);
                $lastSeen = $offset + $stats['last'];
                if ($stats['first'] === 0) {
                    $maxRun = max($maxRun, $suffix + $part['leading_run']);
                }
            }
            if ($stats['count'] !== $size) {
                $suffix = 0;
            }
            if ($stats['last'] === $size - 1) {
                $suffix += $part['trailing_run'];
            }
            $offset += $size;
        }
        $faces[$face + 1] = [
            'count' => $count,
            'percentage' => 100 * $count / $rolls,
            'max_run' => $maxRun,
            'max_gap' => max($maxGap, $rolls - $lastSeen - 1),
        ];
    }
    return $faces;
}

function simulateParallel(int $rolls, int $workers): array
{
    if ($workers === 1) {
        return [simulate($rolls)];
    }

    $children = [];
    $parts = [];
    try {
        for ($i = 0; $i < $workers; $i++) {
            $size = intdiv($rolls, $workers) + (int) ($i < $rolls % $workers);
            $process = proc_open([PHP_BINARY, __FILE__, '--worker', (string) $size], [1 => ['pipe', 'w']], $pipes);
            if ($process === false) {
                throw new RuntimeException('Could not start a PHP worker.');
            }
            $children[$i] = [$process, $pipes[1]];
        }
        foreach ($children as $i => [$process, $stdout]) {
            $json = stream_get_contents($stdout);
            fclose($stdout);
            $status = proc_close($process);
            unset($children[$i]);
            if ($json === false || $status !== 0) {
                throw new RuntimeException("PHP worker $i failed.");
            }
            $parts[] = json_decode($json, true, 512, JSON_THROW_ON_ERROR);
        }
    } finally {
        foreach ($children as [$process, $stdout]) {
            fclose($stdout);
            proc_terminate($process);
            proc_close($process);
        }
    }
    return $parts;
}

if (($argv[1] ?? '') === '--worker') {
    echo json_encode(simulate((int) $argv[2]), JSON_THROW_ON_ERROR), PHP_EOL;
    exit;
}

$rolls = filter_var($argv[1] ?? '', FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);
$workers = filter_var($argv[2] ?? '', FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);
if ($argc !== 3 || $rolls === false || $workers === false) {
    fwrite(STDERR, "Usage: php dice.php ROLLS WORKERS (positive integers)\n");
    exit(2);
}
$workers = min($workers, $rolls);
$parts = simulateParallel($rolls, $workers);
echo json_encode([
    'workers' => $workers,
    'faces' => mergeParts($parts, $rolls),
    'adjacent_matches' => countAdjacentMatches($parts),
], JSON_THROW_ON_ERROR), PHP_EOL;
