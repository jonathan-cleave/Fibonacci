import asyncio
import json
import multiprocessing as mp
import queue
import sys
import threading
import time
import traceback
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context

app = Flask(__name__)


def configure_int_string_limit() -> None:
    # Allow very large Fibonacci integers to be converted to string for UI output.
    if hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)


configure_int_string_limit()


def sse_payload(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def fibonacci_last_with_progress(n: int, report_progress) -> int:
    if n <= 0:
        report_progress(100)
        return 0

    a, b = 0, 1
    update_every = max(1, n // 80)

    for i in range(n):
        last_value = a
        a, b = b, a + b
        is_final = i == n - 1
        should_update = (i + 1) % update_every == 0
        if should_update or is_final:
            progress = int(((i + 1) / n) * 100)
            report_progress(progress)

    return last_value


def fibonacci_last_no_progress(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


async def async_fibonacci_worker(n: int, out_q: queue.Queue) -> None:
    start = time.perf_counter()
    try:
        def report(progress: int) -> None:
            out_q.put({"type": "progress", "progress": progress})

        value = fibonacci_last_with_progress(n, report)
        await asyncio.sleep(0)
        elapsed = time.perf_counter() - start
        out_q.put({"type": "done", "value": str(value), "elapsed": elapsed})
    except Exception as exc:
        out_q.put({"type": "error", "message": f"Async worker failed: {exc}"})


def threading_fibonacci_worker(n: int, out_q: queue.Queue) -> None:
    start = time.perf_counter()
    try:
        def report(progress: int) -> None:
            out_q.put({"type": "progress", "progress": progress})

        value = fibonacci_last_with_progress(n, report)
        elapsed = time.perf_counter() - start
        out_q.put({"type": "done", "value": str(value), "elapsed": elapsed})
    except Exception as exc:
        out_q.put({"type": "error", "message": f"Thread worker failed: {exc}"})


def multiprocessing_fibonacci_worker(n: int, out_q: mp.Queue) -> None:
    start = time.perf_counter()
    try:
        def report(progress: int) -> None:
            out_q.put({"type": "progress", "progress": progress})

        value = fibonacci_last_with_progress(n, report)
        elapsed = time.perf_counter() - start
        out_q.put({"type": "done", "value": str(value), "elapsed": elapsed})
    except Exception as exc:
        out_q.put({"type": "error", "message": f"Multiprocessing worker failed: {exc}"})


async def async_timed_fibonacci(n: int) -> float:
    start = time.perf_counter()
    fibonacci_last_no_progress(n)
    await asyncio.sleep(0)
    return time.perf_counter() - start


def thread_timed_fibonacci(n: int, out_q: queue.Queue) -> None:
    start = time.perf_counter()
    fibonacci_last_no_progress(n)
    out_q.put(time.perf_counter() - start)


def process_timed_fibonacci(n: int, out_q: mp.Queue) -> None:
    start = time.perf_counter()
    fibonacci_last_no_progress(n)
    out_q.put(time.perf_counter() - start)


def run_simulation_benchmark(n: int) -> dict:
    asynchronous = asyncio.run(async_timed_fibonacci(n))

    thread_q: queue.Queue = queue.Queue()
    thread_worker = threading.Thread(target=thread_timed_fibonacci, args=(n, thread_q))
    thread_worker.start()
    thread_worker.join()
    threading_elapsed = float(thread_q.get())

    process_q: mp.Queue = mp.Queue()
    process_worker = mp.Process(target=process_timed_fibonacci, args=(n, process_q))
    process_worker.start()
    multiprocessing_elapsed = float(process_q.get())
    process_worker.join()

    results = {
        "asynchronous": asynchronous,
        "threading": threading_elapsed,
        "multiprocessing": multiprocessing_elapsed,
    }
    winner = min(results, key=results.get)

    return {
        "n": n,
        "asynchronous": asynchronous,
        "threading": threading_elapsed,
        "multiprocessing": multiprocessing_elapsed,
        "winner": winner,
    }


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


@app.route("/stream/<mode>")
def stream_mode(mode: str):
    raw_n = request.args.get("n", "", type=str)
    if not raw_n.isdigit():
        return Response("Invalid numeric input.", status=400)

    n = int(raw_n)
    if n < 0:
        return Response("Input must be 0 or greater.", status=400)

    mode = mode.lower()

    def event_stream():
        try:
            if mode == "asynchronous":
                out_q = queue.Queue()

                def run_async_worker():
                    asyncio.run(async_fibonacci_worker(n, out_q))

                worker = threading.Thread(target=run_async_worker, daemon=True)
                worker.start()

                while True:
                    try:
                        payload = out_q.get(timeout=0.25)
                    except queue.Empty:
                        if not worker.is_alive():
                            yield sse_payload(
                                {
                                    "type": "error",
                                    "message": "Async worker exited before completion.",
                                }
                            )
                            break
                        continue
                    yield sse_payload(payload)
                    if payload.get("type") in ("done", "error"):
                        break

                worker.join(timeout=1)
                return

            if mode == "threading":
                out_q = queue.Queue()
                worker = threading.Thread(
                    target=threading_fibonacci_worker,
                    args=(n, out_q),
                    daemon=True,
                )
                worker.start()

                while True:
                    try:
                        payload = out_q.get(timeout=0.25)
                    except queue.Empty:
                        if not worker.is_alive():
                            yield sse_payload(
                                {
                                    "type": "error",
                                    "message": "Thread worker exited before completion.",
                                }
                            )
                            break
                        continue
                    yield sse_payload(payload)
                    if payload.get("type") in ("done", "error"):
                        break

                worker.join(timeout=1)
                return

            if mode == "multiprocessing":
                out_q = mp.Queue()
                worker = mp.Process(
                    target=multiprocessing_fibonacci_worker,
                    args=(n, out_q),
                    daemon=True,
                )
                worker.start()

                while True:
                    try:
                        payload = out_q.get(timeout=0.25)
                    except queue.Empty:
                        if not worker.is_alive():
                            break
                        continue

                    yield sse_payload(payload)
                    if payload.get("type") in ("done", "error"):
                        break

                worker.join(timeout=1)
                return

            yield sse_payload({"type": "error", "message": "Unknown mode."})
        except Exception:
            traceback.print_exc()
            yield sse_payload(
                {
                    "type": "error",
                    "message": "Backend error while processing this mode.",
                }
            )

    return Response(stream_with_context(event_stream()), mimetype="text/event-stream")


@app.route("/simulate", methods=["POST"])
def simulate():
    payload = request.get_json(silent=True) or {}
    magnitudes = payload.get("magnitudes", [1, 10, 100, 1000, 10000, 100000, 1000000])

    try:
        clean_magnitudes = [int(v) for v in magnitudes]
    except (TypeError, ValueError):
        return jsonify({"error": "Magnitudes must be integers."}), 400

    if any(v < 1 for v in clean_magnitudes):
        return jsonify({"error": "Magnitudes must be >= 1."}), 400

    try:
        results = [run_simulation_benchmark(n) for n in clean_magnitudes]
        return jsonify({"results": results})
    except Exception:
        traceback.print_exc()
        return jsonify({"error": "Simulation failed on backend."}), 500


if __name__ == "__main__":
    mp.freeze_support()
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
