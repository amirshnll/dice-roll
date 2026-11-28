package main

import (
	"encoding/json"
	"fmt"
	"math/rand/v2"
	"os"
	"strconv"
	"sync"
)

type faceStats struct {
	count, first, last, maxRun, maxGap int
}

type chunk struct {
	size, leadingRun, trailingRun int
	firstFace, lastFace           int
	adjacentMatches               int
	faces                         [6]faceStats
}

type faceResult struct {
	Count      int     `json:"count"`
	Percentage float64 `json:"percentage"`
	MaxRun     int     `json:"max_run"`
	MaxGap     int     `json:"max_gap"`
}

func simulate(size int) chunk {
	part := chunk{size: size}
	for face := range part.faces {
		part.faces[face].last = -1
	}

	previous, run := -1, 0
	for i := 0; i < size; i++ {
		face := rand.IntN(6)
		stats := &part.faces[face]
		if stats.count == 0 {
			stats.first = i
		}
		stats.maxGap = max(stats.maxGap, i-stats.last-1)
		stats.last = i
		stats.count++
		if face == previous {
			run++
			part.adjacentMatches++
		} else {
			previous, run = face, 1
		}
		stats.maxRun = max(stats.maxRun, run)
		if run == i+1 {
			part.leadingRun = run
			part.firstFace = face
		}
	}
	part.trailingRun = run
	part.lastFace = previous
	return part
}

func countAdjacentMatches(parts []chunk) int {
	count, previous := 0, -1
	for _, part := range parts {
		count += part.adjacentMatches
		if part.firstFace == previous {
			count++
		}
		previous = part.lastFace
	}
	return count
}

func merge(parts []chunk, rolls int) map[string]faceResult {
	faces := make(map[string]faceResult, 6)
	for face := 0; face < 6; face++ {
		result := faceResult{}
		offset, lastSeen, suffix := 0, -1, 0
		for _, part := range parts {
			stats := part.faces[face]
			if stats.count > 0 {
				result.Count += stats.count
				result.MaxRun = max(result.MaxRun, stats.maxRun)
				result.MaxGap = max(result.MaxGap, stats.maxGap, offset+stats.first-lastSeen-1)
				lastSeen = offset + stats.last
				if stats.first == 0 {
					result.MaxRun = max(result.MaxRun, suffix+part.leadingRun)
				}
			}
			if stats.count != part.size {
				suffix = 0
			}
			if stats.last == part.size-1 {
				suffix += part.trailingRun
			}
			offset += part.size
		}
		result.MaxGap = max(result.MaxGap, rolls-lastSeen-1)
		result.Percentage = 100 * float64(result.Count) / float64(rolls)
		faces[strconv.Itoa(face+1)] = result
	}
	return faces
}

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "Usage: dice-go ROLLS WORKERS")
		os.Exit(2)
	}
	rolls, rollsErr := strconv.Atoi(os.Args[1])
	workers, workersErr := strconv.Atoi(os.Args[2])
	if rollsErr != nil || workersErr != nil || rolls < 1 || workers < 1 {
		fmt.Fprintln(os.Stderr, "ROLLS and WORKERS must be positive integers.")
		os.Exit(2)
	}
	workers = min(workers, rolls)
	parts := make([]chunk, workers)
	var done sync.WaitGroup
	for i := range parts {
		size := rolls / workers
		if i < rolls%workers {
			size++
		}
		done.Add(1)
		go func(index, size int) {
			defer done.Done()
			parts[index] = simulate(size)
		}(i, size)
	}
	done.Wait()
	result := map[string]any{
		"workers":          workers,
		"faces":            merge(parts, rolls),
		"adjacent_matches": countAdjacentMatches(parts),
	}
	if err := json.NewEncoder(os.Stdout).Encode(result); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
