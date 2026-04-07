# Fibonacci Concurrency Demo

This project is a small web app that compares three Python concurrency approaches while computing Fibonacci values:

- `asynchronous` (`asyncio`)
- `threading` (`threading.Thread`)
- `multiprocessing` (`multiprocessing.Process`)

The UI shows progress, final Fibonacci value, elapsed time, and a winner for each run.

## What This Project Is

The app is designed for learning and demonstration, not for the fastest possible Fibonacci implementation. It visualizes how different concurrency models behave on the same CPU-bound workload.

Main files:

- `backend.py`: Flask server, worker execution, timing, and streaming progress updates.
- `index.html`: Single-page frontend UI, progress panes, run controls, and simulation chart logic.

## How It Works

### 1. User starts a run

When you submit a Fibonacci length `n` in the UI, the frontend starts all three modes at the same time using separate EventSource connections:

- `/stream/asynchronous?n=...`
- `/stream/threading?n=...`
- `/stream/multiprocessing?n=...`

### 2. Backend runs one worker per mode

Each stream endpoint creates a worker and reports progress/events through Server-Sent Events (SSE):

- `progress` events: percentage updates
- `done` event: final value and elapsed seconds
- `error` event: failure message

### 3. Frontend updates panes live

Each pane updates independently as events arrive. After all 3 modes complete, the frontend marks the fastest one as the winner.

### 4. Simulation mode

The `Run Simulation` button runs repeated live pane comparisons across increasing magnitudes:

- `1, 10, 100, 1000, 10000, 100000, 500000`
- 3 trials per magnitude
- median elapsed time per mode for each magnitude
- renders a summary chart of relative speed

## Timing Notes

- Runs are launched concurrently in the UI, so timings include resource contention between modes.
- This is useful for side-by-side practical comparison.
- If you need isolated baseline timings, run one mode at a time (not concurrently).

## Requirements

- Python 3.10+ (3.11+ recommended)
- Flask

Install dependency:

```bash
pip install flask
```

## Run Locally

From the project directory:

```bash
python backend.py
```

Then open:

- `http://127.0.0.1:5000`

## API Endpoints

- `GET /`  
  Serves the frontend (`index.html`).

- `GET /stream/<mode>?n=<int>`  
  Streams progress/results for one mode (`asynchronous`, `threading`, `multiprocessing`) via SSE.

- `POST /simulate`  
  Backend benchmark endpoint for a list of magnitudes. Returns JSON with elapsed times and winner per magnitude.

Example request:

```json
{
  "magnitudes": [1, 10, 100, 1000]
}
```

## Notes for Windows

`backend.py` calls `mp.freeze_support()` for multiprocessing compatibility on Windows.
