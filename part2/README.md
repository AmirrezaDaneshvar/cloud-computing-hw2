# Laboratory Queue Service

This project implements a laboratory queue service using Python, Docker, and Docker Compose.

## Project Structure

- `app/`: Queue logic and HTTP server.
- `tests/`: Automated tests.
- `postman/`: Postman API collection.
- `tools/`: Concurrent request test script.
- `site/`: Static web page for GitHub Pages.
- `compose.yaml`: Docker Compose configuration.

## Run Tests

From the repository root:

```bash
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

## Run the Service

From the `part2/` directory:

```bash
docker compose up --build
```

The service is available at:

`http://localhost:8000`

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Checks service health. |
| POST | `/join` | Adds a person to the queue. |
| POST | `/next` | Removes and returns the first person. |

Example request body for `/join`:

```json
{
  "name": "Alice"
}
```

## Persistent Storage

Queue data is stored in `queue.txt` under `/data`, which is backed by the named Docker volume `queue-data`.

## Concurrent Request Test

The concurrent request script sends 200 simultaneous join requests:

```bash
python tools/concurrent_join.py --url http://localhost:8000 --drain
```

The `--drain` option also checks the names returned by the `/next` endpoint and verifies that the queue is empty afterward.

## Scaled Deployment with Nginx

The queue service can run as three replicas behind an Nginx reverse proxy.

Only the proxy publishes a host port. All app replicas share the named `queue-data` volume.

Start the three app replicas:

```bash
docker compose up -d --build --scale app=3 app
```

Start the proxy:

```bash
docker compose up -d proxy
```

Check the running containers:

```bash
docker compose ps
```

The Nginx access log records the upstream address used for each request:

```bash
docker compose logs proxy
```

## Concurrency Tests

The queue uses `fcntl.flock` to protect the complete queue operation in both `join` and `take`.

The lock file is stored separately at `/data/queue.lock`. The `take` operation writes the updated queue to a temporary file and replaces the original file using `os.replace`.

Run 200 concurrent join requests and drain the queue:

```bash
python3 tools/concurrent_join.py --url http://localhost:8000 --drain
```

To test concurrent next requests, first fill the empty queue without draining it:

```bash
python3 tools/concurrent_join.py --url http://localhost:8000
```

Then run:

```bash
python3 tools/concurrent_next.py --url http://localhost:8000
```

## Experiment Results

The `results/` directory contains JSON reports from the concurrency experiments:

- `race-before-lock.json`: Results before adding file locking.
- `race-after-lock.json`: Results of concurrent joins after adding file locking.
- `race-next-after-lock.json`: Results of concurrent next requests after adding file locking.

The unlocked experiment demonstrated duplicate and missing ticket numbers. After adding file locking and atomic file replacement, both concurrent join and next experiments passed.
