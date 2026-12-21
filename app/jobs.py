"""오래 걸리는 작업을 스레드 1개에서 순서대로 처리하고 진행률을 알려준다."""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Literal

logger = logging.getLogger(__name__)


class JobError(Exception):
    """사용자에게 그대로 보여줄 수 있는 작업 오류."""


class JobCancelled(Exception):
    """서버가 꺼지면서 작업을 멈출 때 발생한다."""


@dataclass
class Job:
    id: str
    status: Literal["queued", "running", "done", "failed"] = "queued"
    progress: float = 0.0
    error: str | None = None


# 작업 함수는 진행률(0~1)을 알리는 함수를 받는다.
ReportProgress = Callable[[float], None]


class JobRunner:
    def __init__(self) -> None:
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")
        self._jobs: dict[str, Job] = {}
        self._stopping = threading.Event()

    def submit(self, job_id: str, work: Callable[[ReportProgress], None]) -> Job:
        job = Job(job_id)
        self._jobs[job_id] = job
        self._executor.submit(self._run, job, work)
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def close(self) -> None:
        self._stopping.set()
        # 대기 중인 작업도 실행해야 각 작업이 임시 파일을 정리한다.
        self._executor.shutdown(wait=True)

    def _run(self, job: Job, work: Callable[[ReportProgress], None]) -> None:
        def report(progress: float) -> None:
            if self._stopping.is_set():
                raise JobCancelled
            job.progress = min(max(progress, 0.0), 1.0)

        job.status = "running"
        try:
            work(report)
        except JobCancelled:
            job.error = "서버가 종료되어 작업을 중단했습니다."
            job.status = "failed"
        except JobError as error:
            job.error = str(error)
            job.status = "failed"
        except Exception:
            logger.exception("작업 %s 실패", job.id)
            job.error = "영상을 처리하지 못했습니다. 서버 로그를 확인해 주세요."
            job.status = "failed"
        else:
            job.progress = 1.0
            job.status = "done"
