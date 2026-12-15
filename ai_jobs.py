"""Bounded local queue for GapGPT analyses and content generation."""

import threading
import traceback
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from uuid import uuid4

from storage import AppError


AI_WORKERS = 3
MAX_PENDING_AI = 30
AI_HISTORY = 64


@dataclass
class AIJob:
    id: str
    key: tuple
    state: str = "queued"
    future: Future | None = None
    result: dict | None = None
    error: str | None = None

    def view(self, with_result=False):
        notice_id, version, action, format_name = self.key
        response = {
            "id": self.id, "notice_id": notice_id, "version": version,
            "action": action, "format": format_name, "state": self.state, "error": self.error,
        }
        if with_result and self.state == "done":
            response["result"] = self.result
        return response


class AIQueue:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.pending = {}
        self.closed = False
        self.pool = ThreadPoolExecutor(max_workers=AI_WORKERS, thread_name_prefix="afagh-ai")

    def submit(self, key, work):
        with self.lock:
            if self.closed:
                raise AppError("آفاق در حال توقف است.", 503)
            if key in self.pending:
                return self.pending[key], False
            if len(self.pending) >= MAX_PENDING_AI:
                raise AppError("صف هوش مصنوعی پر است. پس از پایان یکی از کارها دوباره تلاش کنید.", 429)
            wait_for_result = len(self.pending) < AI_WORKERS
            job = AIJob(uuid4().hex, key)
            self.jobs[job.id] = job
            self.pending[key] = job
            job.future = self.pool.submit(self.run, job, work)
            return job, wait_for_result

    def run(self, job, work):
        with self.lock:
            job.state = "running"
        try:
            result = work()
        except AppError as error:
            self.finish(job, "failed", error=str(error))
            raise
        except Exception:
            traceback.print_exc()
            error = "در پردازش درخواست هوش مصنوعی خطایی رخ داد."
            self.finish(job, "failed", error=error)
            raise AppError(error, 500) from None
        self.finish(job, "done", result=result)
        return result

    def finish(self, job, state, *, result=None, error=None):
        with self.lock:
            job.state, job.result, job.error = state, result, error
            self.pending.pop(job.key, None)
            finished = [id for id, entry in self.jobs.items() if entry.state in {"done", "failed"}]
            for id in finished[:-AI_HISTORY]:
                self.jobs.pop(id)

    def status(self, job_id, with_result=False):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is None:
                raise AppError("این کار هوش مصنوعی پیدا نشد.", 404)
            return job.view(with_result)

    def for_notice(self, notice_id, version=None):
        with self.lock:
            return [job.view() for job in self.jobs.values()
                    if job.key[0] == notice_id and (version is None or job.key[1] == version)]

    def close(self):
        with self.lock:
            self.closed = True
        self.pool.shutdown(wait=True, cancel_futures=True)
