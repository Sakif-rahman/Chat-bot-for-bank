"""How the Streamlit UI reaches the FastAPI backend.

Streamlit Community Cloud runs a single process. Unless BACKEND_URL points to a
separate server, the FastAPI app is therefore started in a background thread
on a private localhost port. The UI speaks HTTP to it either way.
"""

import os
import socket
import threading
import time

import httpx


class BackendClient:
    def __init__(self, base_url: str):
        self._http = httpx.Client(base_url=base_url, timeout=90)

    def chat(self, message: str, session_id: str | None) -> dict:
        response = self._http.post("/chat", json={"message": message, "session_id": session_id})
        response.raise_for_status()
        return response.json()

    def end_session(self, session_id: str) -> None:
        self._http.delete(f"/sessions/{session_id}")


def start_embedded_backend(startup_timeout: float = 180) -> str:
    """Start FastAPI in a daemon thread and return its URL once it is ready.

    The first start downloads the embedding model (about 120 MB).
    """
    import uvicorn

    from backend.main import app

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))  # any free port, reachable from this machine only
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()

    deadline = time.time() + startup_timeout
    while not server.started:
        if not thread.is_alive() or time.time() > deadline:
            raise RuntimeError("The backend did not start; see the log for the reason.")
        time.sleep(0.1)
    return f"http://127.0.0.1:{listener.getsockname()[1]}"


def connect() -> BackendClient:
    return BackendClient(os.getenv("BACKEND_URL") or start_embedded_backend())
