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
