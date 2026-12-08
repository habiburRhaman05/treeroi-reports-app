"""Thin DataForSEO v3 client. Live/advanced endpoints only (one task per call, synchronous)."""
import os
import time

import httpx

BASE_URL = "https://api.dataforseo.com/v3"
RETRY_ON_ERRORS = ("Internal SE Server Error", "Internal Error")


def _auth():
    login = os.environ["DATAFORSEO_LOGIN"]
    password = os.environ["DATAFORSEO_PASSWORD"]
    return (login, password)


def post(path: str, payload: dict, timeout: float = 60.0, retries: int = 1) -> dict:
    """POST a single-task live endpoint, e.g. 'serp/google/organic/live/advanced'.
    Retries once on transient DataForSEO 5xx task errors (common on AI-Overview-heavy requests).
    """
    url = f"{BASE_URL}/{path}"
    last_error = None
    for attempt in range(retries + 1):
        resp = httpx.post(url, json=[payload], auth=_auth(), timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        task = data["tasks"][0]
        if task.get("status_code") == 20000:
            return task.get("result") or []
        last_error = task.get("status_message")
        if attempt < retries and any(e in (last_error or "") for e in RETRY_ON_ERRORS):
            time.sleep(2)
            continue
        break
    raise RuntimeError(f"DataForSEO task error on {path}: {last_error}")


def post_task(path: str, payload: dict, timeout: float = 60.0) -> str:
    """POST a queued task (e.g. business_data/google/reviews/task_post). DataForSEO answers 20100 'Task Created', not 20000;
    the task id sits on the task itself, not in its result."""
    resp = httpx.post(f"{BASE_URL}/{path}", json=[payload], auth=_auth(), timeout=timeout)
    resp.raise_for_status()
    task = resp.json()["tasks"][0]
    if task.get("status_code") not in (20000, 20100):
        raise RuntimeError(f"DataForSEO task error on {path}: {task.get('status_message')}")
    return task["id"]


def get_task(path: str, timeout: float = 30.0):
    """GET a queued task's result. None while it is still queued or running (40601 / 40602)."""
    resp = httpx.get(f"{BASE_URL}/{path}", auth=_auth(), timeout=timeout)
    resp.raise_for_status()
    task = resp.json()["tasks"][0]
    if task.get("status_code") in (40601, 40602):
        return None
    if task.get("status_code") != 20000:
        raise RuntimeError(f"DataForSEO task error on {path}: {task.get('status_message')}")
    return task.get("result") or []


def get(path: str, timeout: float = 30.0) -> dict:
    url = f"{BASE_URL}/{path}"
    resp = httpx.get(url, auth=_auth(), timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    task = data["tasks"][0]
    if task.get("status_code") != 20000:
        raise RuntimeError(f"DataForSEO task error on {path}: {task.get('status_message')}")
    return task.get("result") or []
