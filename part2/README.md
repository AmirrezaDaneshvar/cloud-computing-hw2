# Laboratory Queue Service

This project implements a laboratory queue service using Python, Docker, and Docker Compose. It supports both file-based and PostgreSQL-based queue storage.

## Project Structure

- `app/`: Queue logic and HTTP server.
- `tests/`: Automated tests.
- `postman/`: Postman API collection.
- `tools/`: Concurrent request test scripts.
- `site/`: Static web page for GitHub Pages.
- `compose.yaml`: Docker Compose configuration for the file-based backend.
- `compose.postgres.yaml`: Docker Compose configuration for the PostgreSQL backend.
- `Dockerfile.postgres`: Docker image configuration for the PostgreSQL backend.
- `requirements-postgres.txt`: PostgreSQL driver dependency.

## Run Tests

From the repository root:

```bash
cd part2
python -m pip install -r requirements-dev.txt
pytest
```

## Run the Service (File Backend)

From the `part2/` directory:

```bash
docker compose up --build
```

The service is available at:

`http://localhost:8000`

The file backend is selected by default using `QUEUE_BACKEND=file`.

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

## Persistent Storage (File Backend)

Queue data is stored in `queue.txt` under `/data`, which is backed by the named Docker volume `queue-data`.

## Scaled Deployment with Nginx (File Backend)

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

## Concurrency Tests (File Backend)

The file-based queue uses `fcntl.flock` to protect the complete queue operation in both `join` and `take`.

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

## PostgreSQL Backend (Extra Credit 1)

The service also supports PostgreSQL as a shared storage backend. All application replicas connect to the same PostgreSQL database.

The backend is selected using the `QUEUE_BACKEND` environment variable:

- `file`: Uses the file-based queue.
- `postgres`: Uses PostgreSQL.

The PostgreSQL implementation uses transaction-level advisory locks to serialize queue operations across all application replicas. This prevents concurrent requests from receiving duplicate tickets or removing the same queue entry.

### Configuration

From the `part2/` directory, create the environment file:

```bash
cp .env.example .env
```

Set the PostgreSQL database name, username, and a strong password in `.env`:

```env
APP_PORT=8000
POSTGRES_DB=lab_queue
POSTGRES_USER=queue_user
POSTGRES_PASSWORD=replace_with_a_strong_password
```

Replace the example password with a strong, unique password. Do not commit `.env` to the repository.

### Run PostgreSQL Deployment

Build and start PostgreSQL, three application replicas, and the Nginx reverse proxy:

```bash
docker compose -f compose.postgres.yaml up -d --build --scale app=3
```

Check the deployment:

```bash
docker compose -f compose.postgres.yaml ps
```

The PostgreSQL service uses a health check, and the application containers wait until the database is healthy before starting.

The service is available at:

`http://localhost:8000`

Check the API health:

```bash
curl http://localhost:8000/health
```

### Inspect PostgreSQL Data

The queue entries can be inspected directly in the database:

```bash
docker compose -f compose.postgres.yaml exec db sh -c \
'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT * FROM queue_entries ORDER BY id;"'
```

### PostgreSQL Concurrency Tests

The PostgreSQL backend was tested with 200 concurrent requests using three application replicas.

Test 200 concurrent join requests and drain the queue:

```bash
python tools/concurrent_join.py \
  --url http://localhost:8000 \
  --count 200 \
  --workers 200 \
  --drain
```

Test 200 concurrent join requests without draining the queue:

```bash
python tools/concurrent_join.py \
  --url http://localhost:8000 \
  --count 200 \
  --workers 200
```

Then test 200 concurrent next requests:

```bash
python tools/concurrent_next.py --url http://localhost:8000
```

The tests verify that:

- All 200 join requests succeed.
- No duplicate, missing, or unexpected ticket numbers are produced.
- Concurrent next requests return each queued name exactly once.
- The queue is empty after all entries have been removed.

### PostgreSQL Persistence Test

PostgreSQL data is stored in the named Docker volume `postgres-data`.

To verify persistence, first add some entries to the queue and inspect the database. Then recreate only the database container:

```bash
docker compose -f compose.postgres.yaml up -d --force-recreate db
```

Wait until PostgreSQL becomes healthy:

```bash
docker compose -f compose.postgres.yaml ps
```

Inspect the queue entries again:

```bash
docker compose -f compose.postgres.yaml exec db sh -c \
'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT * FROM queue_entries ORDER BY id;"'
```

The previously stored queue entries should still exist after the database container is recreated because the data is stored in the named volume.

**Important:** Do not use `docker compose down -v` when testing persistence, because the `-v` option removes the named volumes.

## Experiment Results

The `results/` directory contains JSON reports from the file-based concurrency experiments:

- `race-before-lock.json`: Results before adding file locking.
- `race-after-lock.json`: Results of concurrent joins after adding file locking.
- `race-next-after-lock.json`: Results of concurrent next requests after adding file locking.

The unlocked experiment demonstrated duplicate and missing ticket numbers. After adding file locking and atomic file replacement, both concurrent join and next experiments passed.

The PostgreSQL concurrency experiments also passed with 200 concurrent requests. The persistence test confirmed that queue entries remain available after recreating the database container.