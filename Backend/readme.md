# 1. Getting Started
a. create and start vm
python3 -m venv venv
source venv/bin/activate

2. install requirements
pip install -r requirements.txt

issue with dependency: openai==1.3.7
langchain==0.0.340
langchain-openai==0.0.2

touch __init__.py


pip uninstall 

## Keycloak
TO start keycloak and non-detached mode
```bash
docker run -p 8080:8080 -e KEYCLOAK_ADMIN=admin -e KEYCLOAK_ADMIN_PASSWORD=admin quay.io/keycloak/keycloak:22.0.4 start-dev
```

To start keycloak in detached mode. It will run in container even with ctrl+c stop
```bash
docker run -d -p 8080:8080 \
  -e KEYCLOAK_ADMIN=admin \
  -e KEYCLOAK_ADMIN_PASSWORD=admin \
  quay.io/keycloak/keycloak:22.0.4 start-dev
```

a. next time, if you shut down terminal, to re-run
### check for docker container / perserved content
docker ps -a

b. start container
docker start <container_id_or_name>
## Postgress
1. create
```bash
docker run --name chatbot_db \
  -e POSTGRES_USER=chatuser \
  -e POSTGRES_PASSWORD=chatpass \
  -e POSTGRES_DB=chatbot_platform \
  -p 5432:5432 \
  -d postgres:15
```

2. update .env file
3. restart so fastapi recognizes 
```bash
DATABASE_URL=postgresql://chatuser:chatpass@localhost:5432/chatbot_platform
```
pip install asyncpg

3. Get actual version installed
pip freeze > actualenv.txt

To compare requirements.txt vs actualenv.txt, use:
diff requirements.txt actualenv.txt

# 2. Backend Logic

1. Connect Backend to Frontend
Option A: Use REST Endpoints (/api/...)
Option B: WebSocket for Real-Time Chat
CORS Configuration (Already Handled)


Category	Tech Choice	Why It's Great
API Framework	FastAPI	Async-native, super fast, great WebSocket & OAuth2 support
Web Server	Uvicorn (ASGI)	Lightweight, supports async I/O, perfect with FastAPI
WebSocket Layer	FastAPI WebSockets	Built-in, scalable real-time comms with token-based auth
Auth	Keycloak + python-keycloak	Enterprise-ready OAuth2, role-based access, JWT for secure auth
Database	PostgreSQL + SQLAlchemy	Reliable and scalable ORM-backed database
Queue System	Celery + Redis	For offloading heavy or long-running tasks
Vector Search	ChromaDB or Weaviate	For retrieval-augmented generation, memory, embedding similarity

REST + WebSockets Combo
Use REST API endpoints for structured data (auth, config, user/session handling)
Use WebSockets (/ws/{chatbot_id}?token=...) for real-time message exchange


# 3. To run server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
or
python -m app.main


# 4. Common Error
1. TypeError: ForwardRef._evaluate() missing 1 required keyword-only argument: 'recursive_guard'
so 
```bash
pip uninstall pydantic-settings pydantic
pip install pydantic-settings pydantic
pip install langchain_community

```
# 5. Authentication
High-Level Plan
Redirect to Keycloak login page

User logs in via Keycloak

Keycloak redirects back to your app with an auth code

Frontend exchanges code for access token (via FastAPI /api/auth/token)

Store the access token and use it for protected API/WebSocket calls