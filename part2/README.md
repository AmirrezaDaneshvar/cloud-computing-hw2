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
- `requirements-postgres.txt`: PostgreSQL driver, connection pool, and Prometheus client dependencies.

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
docker compose -f compose.postgres.yaml up -d --build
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
## Prometheus Monitoring (Extra Credit 2)

The PostgreSQL deployment includes Prometheus monitoring and PostgreSQL metrics collection through `postgres_exporter`.

### Monitoring Architecture

The monitoring stack contains:

- **Prometheus:** Scrapes application and PostgreSQL metrics every 5 seconds.
- **Application metrics:** Each of the three application replicas exposes metrics at `/metrics`.
- **postgres_exporter:** Exposes PostgreSQL server metrics on port `9187`.
- **Persistent storage:** Prometheus time-series data is stored in the named Docker volume `prometheus-data`.

Each application replica uses a PostgreSQL connection pool to limit database connections and handle concurrent requests.

### Start the Monitoring Stack

Create the environment file if it does not already exist:

```bash
cp .env.example .env
```

Start the complete PostgreSQL deployment:

```bash
docker compose -f compose.postgres.yaml up -d --build
```

Check the services:

```bash
docker compose -f compose.postgres.yaml ps
```

Open the Prometheus interface:

- Prometheus: `http://localhost:9090`
- Targets: `http://localhost:9090/targets`

The following targets are configured:

- `app1:8000`
- `app2:8000`
- `app3:8000`
- `prometheus:9090`
- `postgres-exporter:9187`

All targets should report `UP` when the services are healthy.

### Application Metrics

Each application replica exposes the following metrics through `/metrics`:

| Metric | Description |
|---|---|
| `http_requests_total` | Total HTTP requests, labeled by method, endpoint, and status. |
| `http_errors_total` | Total HTTP error responses. |
| `http_request_duration_seconds` | HTTP request processing duration histogram. |
| `db_operation_duration_seconds` | Queue backend operation duration histogram. |
| `queue_length` | Current number of entries in the queue. |

Example:

```bash
curl http://localhost:8000/metrics
```

### PostgreSQL Metrics

The PostgreSQL exporter provides database-level metrics, including:

- `pg_up`: Indicates whether the exporter can connect to PostgreSQL.
- `pg_stat_database_numbackends`: Number of active connections to a database.
- `pg_stat_database_xact_commit`: Number of committed transactions.

### PromQL Queries

The following queries can be executed in the Prometheus expression browser.

**HTTP request rate:**

```promql
sum(rate(http_requests_total[1m]))
```

**Total HTTP errors:**

```promql
sum(http_errors_total)
```

**Average HTTP request latency:**

```promql
sum(rate(http_request_duration_seconds_sum[1m]))
/
sum(rate(http_request_duration_seconds_count[1m]))
```

**95th percentile HTTP request latency:**

```promql
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket[1m])
  )
)
```

**Current queue length:**

```promql
max(queue_length)
```

The `max` aggregation is used because all application replicas report the length of the same shared queue. Summing the values would count the same queue multiple times.

**PostgreSQL availability:**

```promql
pg_up
```

**PostgreSQL active connections:**

```promql
pg_stat_database_numbackends{datname="lab_queue"}
```

**PostgreSQL committed transactions:**

```promql
pg_stat_database_xact_commit{datname="lab_queue"}
```

### Concurrent Load Test

The application was tested with 200 concurrent join requests using three application replicas and the PostgreSQL backend.

Run the test against an empty queue:

```bash
python tools/concurrent_join.py \
  --url http://localhost:8000 \
  --count 200 \
  --workers 200 \
  --drain
```

The test verifies that:

- All 200 requests succeed.
- No duplicate, missing, or unexpected ticket numbers are generated.
- All 200 entries are removed successfully.
- The queue is empty after draining.

A separate test database can be used to avoid modifying persistent queue data during load testing.

### Database Failure and Recovery Test

The monitoring setup was also tested during a PostgreSQL outage.

Stop the database container:

```bash
docker compose -f compose.postgres.yaml stop db
```

Check application health:

```bash
curl -i --max-time 10 http://localhost:8000/health
```

During the outage:

- The application health endpoint returns HTTP `503`.
- The `pg_up` metric becomes `0`.
- Application targets remain available and report `UP`, because the application metrics endpoint remains accessible even when PostgreSQL is unavailable.

Restore PostgreSQL:

```bash
docker compose -f compose.postgres.yaml start db
```

Wait until the database is healthy:

```bash
docker compose -f compose.postgres.yaml ps
```

Check application health again:

```bash
curl -i http://localhost:8000/health
```

After recovery, the health endpoint returns HTTP `200` and `pg_up` returns to `1`.

### Monitoring Experiment Results

The monitoring experiments confirmed that:

- All five Prometheus targets were successfully scraped.
- Application request, error, latency, and queue metrics were collected.
- PostgreSQL connection and transaction metrics were available.
- The connection pool allowed all 200 concurrent join requests to succeed without duplicate tickets or failed requests.
- Prometheus detected the PostgreSQL outage and the subsequent recovery.
- Application metrics remained accessible during the database outage.
