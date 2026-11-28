const {
    Worker,
    isMainThread,
    parentPort,
    workerData
} = require('node:worker_threads');

function simulate(size) {
    const faces = Array.from({
        length: 6
    }, () => ({
        count: 0,
        first: 0,
        last: -1,
        maxRun: 0,
        maxGap: 0,
    }));
    let firstFace = -1;
    let previous = -1;
    let run = 0;
    let leadingRun = 0;
    let adjacentMatches = 0;
    for (let i = 0; i < size; i++) {
        const face = Math.floor(Math.random() * 6);
        const stats = faces[face];
        if (stats.count === 0) stats.first = i;
        stats.maxGap = Math.max(stats.maxGap, i - stats.last - 1);
        stats.last = i;
        stats.count++;
        if (face === previous) {
            run++;
            adjacentMatches++;
        } else {
            previous = face;
            run = 1;
        }
        stats.maxRun = Math.max(stats.maxRun, run);
        if (run === i + 1) {
            leadingRun = run;
            firstFace = face;
        }
    }
    return {
        size,
        leadingRun,
        trailingRun: run,
        faces,
        firstFace,
        lastFace: previous,
        adjacentMatches
    };
}

function countAdjacentMatches(parts) {
    let count = 0;
    let previous = -1;
    for (const part of parts) {
        count += part.adjacentMatches + Number(part.firstFace === previous);
        previous = part.lastFace;
    }
    return count;
}

function merge(parts, rolls) {
    const faces = {};
    for (let face = 0; face < 6; face++) {
        let count = 0;
        let maxRun = 0;
        let maxGap = 0;
        let offset = 0;
        let lastSeen = -1;
        let suffix = 0;
        for (const part of parts) {
            const stats = part.faces[face];
            if (stats.count > 0) {
                count += stats.count;
                maxRun = Math.max(maxRun, stats.maxRun);
                // A gap between hits can cross several chunk boundaries.
                maxGap = Math.max(maxGap, stats.maxGap, offset + stats.first - lastSeen - 1);
                lastSeen = offset + stats.last;
                if (stats.first === 0) maxRun = Math.max(maxRun, suffix + part.leadingRun);
            }
            if (stats.count !== part.size) suffix = 0;
            if (stats.last === part.size - 1) suffix += part.trailingRun;
            offset += part.size;
        }
        faces[face + 1] = {
            count,
            percentage: 100 * count / rolls,
            max_run: maxRun,
            max_gap: Math.max(maxGap, rolls - lastSeen - 1),
        };
    }
    return faces;
}

function startWorker(size) {
    return new Promise((resolve, reject) => {
        const worker = new Worker(__filename, {
            workerData: size
        });
        worker.once('message', resolve);
        worker.once('error', reject);
        worker.once('exit', () => reject(new Error('A worker exited before returning its result.')));
    });
}

async function main() {
    const [rolls, requestedWorkers] = process.argv.slice(2).map(Number);
    if (process.argv.length !== 4 || ![rolls, requestedWorkers].every(n => Number.isSafeInteger(n) && n > 0)) {
        console.error('Usage: node dice.cjs ROLLS WORKERS (positive integers)');
        process.exitCode = 2;
        return;
    }

    const workers = Math.min(rolls, requestedWorkers);
    const size = Math.floor(rolls / workers);
    const remainder = rolls % workers;
    const parts = workers === 1 ?
        [simulate(rolls)] :
        await Promise.all(Array.from({
            length: workers
        }, (_, i) => startWorker(size + (i < remainder ? 1 : 0))));
    console.log(JSON.stringify({
        workers,
        faces: merge(parts, rolls),
        adjacent_matches: countAdjacentMatches(parts)
    }));
}

if (isMainThread) {
    main().catch(error => {
        console.error(error);
        process.exitCode = 1;
    });
} else {
    parentPort.postMessage(simulate(workerData));
}