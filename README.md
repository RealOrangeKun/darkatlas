# DarkAtlas - Asset Management API

A production-ready, self-contained REST API for the **DarkAtlas Asset Management System** — built using **Python, FastAPI, and PostgreSQL** as part of the Buguard Internship Acceptance Task.

---

## 🚀 Setup and Run Instructions

To spin up the entire application stack (API + Database) with hot-reload enabled, run:

```bash
docker compose up --build
```

The API will boot up and be accessible at:
* **Base URL**: `http://localhost:8000`
* **Interactive API Docs (Swagger UI)**: `http://localhost:8000/docs`

---

## 🔒 Authentication & Role-Based Access Control (RBAC)

All write and query operations require authentication using JSON Web Tokens (JWT). The system supports Role-Based Access Control (RBAC) with two roles:
* `admin`: Has full read and write access (register/create/update/delete assets and relationships).
* `viewer`: Has read-only access (can query assets, graphs, and view visualizations, but cannot modify data).

### Interaction Flow:
1. **Register a Tenant**: Create an isolated organization space.
   * **Endpoint**: `POST /auth/register`
   * **Payload**:
     ```json
     {
       "name": "Buguard Security",
       "client_id": "buguard_intern",
       "client_secret": "my-secure-password",
       "role": "admin"
     }
     ```
     *(Note: `role` defaults to `"admin"` if omitted. Set to `"viewer"` for read-only tenants.)*
2. **Retrieve Access Token**:
   * **Endpoint**: `POST /auth/token`
   * **Payload**:
     ```json
     {
       "client_id": "buguard_intern",
       "client_secret": "my-secure-password"
     }
     ```
   * **Response**: Returns a JSON object containing the `access_token` (valid for 24 hours) and `token_type` ("bearer").
3. **Authenticate Requests**:
   * Add the HTTP header: `Authorization: Bearer <your_jwt_token>` to all protected endpoints.

---

## 📦 Environment Variables

Configured via the `.env` file (copied from `.env.example`):

* `DATABASE_URL`: Connection string for PostgreSQL (e.g. `postgresql://postgres:password123@localhost:5432/darkatlas`).
* `JWT_SECRET_KEY`: Secret string to sign JWT tokens.
* `JWT_ALGORITHM`: Hashing algorithm for signature verification (defaults to `HS256`).
* `REDIS_URL`: Connection string for Redis (e.g. `redis://localhost:6379/0`).

---

## 📐 Design Decisions & Assumptions

### 1. Multi-Tenant Isolation
* **Strategy**: Row-Level Isolation (Shared Database, Shared Schema). Every table (`assets`, `asset_relationships`) has a `tenant_id` column.
* **Why**: Highly performant, keeps Docker overhead low, and scales easily.
* **Enforcement**: FastAPI dependencies automatically extract `tenant_id` from the JWT payload and inject it directly into the database queries. Under no circumstances can a tenant view or modify another tenant's assets.

### 2. Deduplication & Lifecycle Handling
* **Deduplication**: Enforced via a composite database unique constraint `UNIQUE (tenant_id, type, value)`. 
* **Ingest Rules**: Re-importing or creating an existing asset does not duplicate the record. Instead, it:
  1. Updates the `last_seen` timestamp to the current time.
  2. Transitions the status back to `active` if it was previously marked `stale` or `archived` (re-appearing assets).
  3. Unions the `tags` list (avoiding duplicate labels).
  4. Merges `metadata` keys (new fields are added, existing keys are updated/overwritten).

### 3. Relationships Graph & Visualization
* Directed links between assets are stored in the `asset_relationships` table.
* On bulk import, the system dynamically parses:
  * `parent`: Creates a relationship source ➔ parent (`subdomain_of`).
  * `covers`: Creates a relationship certificate ➔ asset (`covers`).
* **Visualizer Hub**: An interactive visualizer is built using `vis-network` on the `/viz` endpoint, which renders the tenant's full assets and relationship graph dynamically.

### 4. Redis Integration (Caching & Rate Limiting)
* **Response Caching**: Responses for asset lists and graph queries are cached in Redis to achieve low latency. Caches are dynamically invalidated when new write operations (creation, updates, deletes) occur.
* **Rate Limiting**: Enforced globally on all endpoints using a sliding window algorithm with Redis. If Redis is down, the system gracefully falls back to a local in-memory rate-limiter to maintain API security.

### 5. Health Checks
* The `/health` endpoint is configured to verify the connectivity of critical downstream components:
  * **Database Check**: Pings PostgreSQL with a simple query (`SELECT 1`).
  * **Redis Check**: Pings Redis to verify that the caching and rate limiting server is up and responsive.

---

## 🧪 How to Run Tests

The test suite is structured into three tiers to guarantee reliability and clean isolation:

1. **Unit Tests (`tests/unit`)**: Fast tests verifying pure logic (e.g. token payload signing, encoding, and signature verification) in isolation.
2. **Integration Tests (`tests/integration`)**: Mocked endpoint tests that hit your routing logic and query database tables. These run inside transaction wrappers that roll back at the end of each test, leaving PostgreSQL untouched.
3. **System Tests (`tests/system`)**: Black-box tests executing standard HTTP requests (using the `requests` library) over the network socket directly against the live running API container (`http://localhost:8000`), verifying Docker networking and PostgreSQL persistence.

### Run All Tests:
```bash
docker compose exec web python -m pytest -v
```

### Run Specific Test Tiers:
```bash
# Run Unit Tests only
docker compose exec web python -m pytest tests/unit -v

# Run Integration Tests only
docker compose exec web python -m pytest tests/integration -v

# Run System Tests only
docker compose exec web python -m pytest tests/system -v
```

---

## 🔗 Key API Endpoints

| Method | Endpoint | Description | Auth Required | Enforced Role |
| :--- | :--- | :--- | :--- | :--- |
| **POST** | `/auth/register` | Register a new tenant client | No | N/A |
| **POST** | `/auth/token` | Retrieve a JWT access token | No | N/A |
| **POST** | `/assets/` | Create or deduplicate a single asset | **Yes** | `admin` |
| **GET** | `/assets/` | List assets (supports filters and search) | **Yes** | `admin`, `viewer` |
| **GET** | `/assets/{id}` | Retrieve details of a single asset | **Yes** | `admin`, `viewer` |
| **PUT** | `/assets/{id}` | Update tags, status, or metadata | **Yes** | `admin` |
| **POST** | `/assets/{id}/stale` | Explicitly mark an asset as stale | **Yes** | `admin` |
| **DELETE** | `/assets/{id}` | Delete an asset | **Yes** | `admin` |
| **POST** | `/assets/import` | Bulk ingest assets and resolve relationships | **Yes** | `admin` |
| **POST** | `/relationships` | Link two assets together | **Yes** | `admin` |
| **GET** | `/assets/{id}/relationships` | Retrieve relationships for a single asset | **Yes** | `admin`, `viewer` |
| **GET** | `/graph` | Retrieve entire graph (JSON nodes & edges) | **Yes** | `admin`, `viewer` |
| **GET** | `/viz` | Interactive graphical visualization page (HTML) | No | N/A |
| **GET** | `/health` | Application status & downstream dependencies health | No | N/A |
