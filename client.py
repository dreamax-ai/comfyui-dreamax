"""DreamAX REST adapter. No ComfyUI or tensor dependency in this module."""
import json
import math
import os
import re
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import requests
from .credentials import resolve_key, CredentialError


class DreamAXError(RuntimeError):
    def __init__(self, message, status=None, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def checked_job_id(value):
    if (not isinstance(value, str) or not value.strip()
            or re.fullmatch(r"(?:REPLACE[_ ]WITH[_ ]JOB[_ ]ID|YOUR[_ ]JOB[_ ]ID|<?JOB[_ ]?ID>?)", value.strip(), re.I)):
        raise DreamAXError("복구/조회할 실제 작업 번호를 입력하세요. REPLACE_WITH_JOB_ID는 예시 문구입니다. 생성 노드의 ‘작업 번호 복사’ 값을 붙여넣으세요. 서버 요청은 보내지 않았습니다.")
    return value.strip()


def error_guidance(status, detail):
    code = detail.get("code", "") if isinstance(detail, dict) else str(detail).split(":", 1)[0]
    tips = {
        "MISSING_REQUIRED_REFERENCE": "필수 레퍼런스가 없습니다. 모델 안내의 종류·개수를 확인해 등록 노드를 연결하세요.",
        "REFERENCE_TYPE_NOT_SUPPORTED": "모델이 지원하지 않는 레퍼런스 역할입니다. 모델 안내에서 image/first_frame/video 등의 역할을 확인하세요.",
        "EDIT_MODE_REQUIRED": "편집 조건이 맞지 않습니다. Seedance 2.5 Video Edit라면 adaptive / -1과 4~30초 편집 원본을 확인하세요.",
        "UNMATCHED_REFERENCE_MENTION": "프롬프트의 레퍼런스 번호와 실제 첨부 순서·개수를 맞추세요.",
        "INSUFFICIENT_SPENDABLE": "사용 가능한 Credit이 부족합니다. 조직의 잔액과 지급 상태를 확인하세요.",
        "INSUFFICIENT_CREDIT": "사용 가능한 Credit이 부족합니다. 조직의 잔액과 지급 상태를 확인하세요.",
        "QUEUE_LIMIT_EXCEEDED": "동시 생성 한도에 도달했습니다. 기존 작업 접수 여부와 진행 중 작업을 확인한 뒤 새 생성 여부를 결정하세요.",
        "JOB_NOT_FOUND": "작업을 찾을 수 없습니다. 연결 계정과 작업 번호, 숨김·삭제 여부를 확인하세요. 생성 템플릿 재실행은 새 과금이 될 수 있습니다.",
        "MODEL_NOT_FOUND": "이 계정에서 사용할 수 없는 모델입니다. 모델 목록을 새로고침해 다시 선택하세요.",
        "MODEL_NOT_ALLOWED_FOR_PROJECT": "선택 프로젝트에서 사용할 수 없는 모델입니다. 프로젝트를 지정한 뒤 모델 목록을 새로고침하세요.",
        "DRAFT_ALREADY_FINALIZED": "이미 최종 생성된 Draft입니다. 응답의 새 작업 번호나 영수증으로 조회하세요. 다시 과금 요청하지 마세요.",
        "DRAFT_EXPIRED": "Draft의 최종 생성 가능 기간이 지났습니다. 기존 최종 작업이 있는지 먼저 확인하세요.",
    }
    return tips.get(code) or {
        401: "인증에 실패했습니다. DreamAX 설정 키 또는 환경변수, 키의 유효 상태를 확인하세요. 환경변수 변경 후에는 ComfyUI를 재시작하세요.",
        403: "접근 권한이 없습니다. 발급 계정의 권한과 조직의 OpenAPI 허용 상태를 확인하세요.",
        422: "요청값이나 파일 규격이 맞지 않습니다. 선택 모델의 입력 옵션·레퍼런스 조건을 확인하세요.",
        503: "일시적으로 서비스를 사용할 수 없습니다. 이미 제출된 작업이 있는지 조회 후 재시도하세요.",
    }.get(status, "요청을 처리하지 못했습니다. 아래 오류 코드와 모델의 입력 조건을 확인하세요.")


class Client:
    def __init__(self, base_url, key_env="DREAMAX_API_KEY", transport=None):
        if not isinstance(base_url, str) or not base_url.strip():
            raise DreamAXError("DreamAX API 주소가 비어 있습니다. 연결 설정에 https://dreamax.ai 또는 안내받은 HTTPS 주소를 입력하세요.")
        if str(key_env).startswith("dmx_"):
            raise DreamAXError("API Key 원문이 아닌 환경변수 이름(예: DREAMAX_API_KEY)을 입력하세요.")
        if not isinstance(key_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key_env.strip()):
            raise DreamAXError("API Key 값이나 Bearer 헤더 대신 환경변수 이름만 입력하세요. 예: DREAMAX_API_KEY")
        key_env = key_env.strip()
        self.base = base_url.strip().rstrip("/")
        parsed = urlsplit(self.base)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise DreamAXError("HTTPS Base URL을 입력하세요. 사용자명·쿼리·fragment는 허용하지 않습니다.")
        try:
            self.key = resolve_key(self.base, key_env)
        except CredentialError as error:
            raise DreamAXError(str(error)) from None
        if not self.key or any(ord(c) < 33 or ord(c) > 126 for c in self.key):
            raise DreamAXError(f"ComfyUI 설정 → DreamAX에서 API Key를 등록하거나 {key_env} 환경변수를 설정하세요(Bearer 제외).")
        self.transport = transport or requests

    @staticmethod
    def _retry_after(response):
        value = response.headers.get("Retry-After", 5)
        try:
            delay = float(value)
            return max(1, delay) if math.isfinite(delay) else 5
        except (ValueError, TypeError):
            try:
                return max(1, parsedate_to_datetime(value).timestamp() - time.time())
            except (ValueError, TypeError, OverflowError):
                return 5

    def _safe(self, value):
        return str(value).replace(self.key, "[REDACTED]")[:1200]

    def request(self, method, path, **kwargs):
        # Never forward an API credential through an HTTP redirect.
        if not path.startswith("/") or path.startswith("//"):
            raise DreamAXError("API 경로는 동일 서버의 / 경로여야 합니다.")
        try:
            response = self.transport.request(method, self.base + path,
                headers={"Authorization": "Bearer " + self.key},
                timeout=(15, 90), allow_redirects=False, **kwargs)
        except requests.RequestException:
            if method.upper() == "GET":
                message = "DreamAX 조회 연결에 실패했습니다. 조회 중이던 서버 작업은 취소되지 않습니다. 연결 확인 후 상태 조회/복구 템플릿으로 확인하세요."
            elif path.endswith("/references/upload"):
                message = "레퍼런스 업로드 연결에 실패했습니다. 네트워크와 파일 규격을 확인한 뒤 등록을 다시 시도하세요. 생성 요청은 이 업로드와 별도입니다."
            else:
                message = "DreamAX 요청 중 연결이 끊겨 접수 여부를 확인할 수 없습니다. POST는 자동 재시도하지 않습니다. DreamAX 생성 기록·작업 번호·영수증으로 먼저 확인하세요. 생성 템플릿 재실행은 새 과금이 될 수 있습니다."
            raise DreamAXError(message) from None
        try:
            if 300 <= response.status_code < 400:
                raise DreamAXError("API가 리다이렉트되었습니다. 올바른 HTTPS Base URL을 확인하세요.")
            if response.status_code == 429:
                raise DreamAXError("HTTP 429: 요청이 몰렸습니다. 잠시 뒤 같은 작업을 조회하세요.",
                                   status=429, retry_after=self._retry_after(response))
            try:
                payload = response.json()
            except ValueError:
                raise DreamAXError(f"HTTP {response.status_code}: JSON 응답이 아닙니다.") from None
            if not isinstance(payload, dict):
                raise DreamAXError("JSON 응답이 객체가 아닙니다. API 주소를 확인하세요.")
            if response.status_code >= 400 or payload.get("success") is False:
                detail = payload.get("detail", payload.get("message", "API 오류"))
                raise DreamAXError(f"{error_guidance(response.status_code, detail)}\nHTTP {response.status_code}: {self._safe(json.dumps(detail, ensure_ascii=False))}",
                                   status=response.status_code)
            if "data" not in payload:
                raise DreamAXError("응답에 data 필드가 없습니다. API 버전을 확인하세요.")
            return payload["data"]
        finally:
            response.close()

    def models(self, media_type="", project_id=""):
        params = {k: v for k, v in {"media_type": media_type, "project_id": project_id}.items() if v}
        return self.request("GET", "/api/generate/models", **({"params": params} if params else {}))

    def job(self, job_id):
        return self.request("GET", "/api/generate/jobs/" + quote(checked_job_id(job_id), safe=""))

    def cancel(self, job_id):
        return self.request("POST", "/api/generate/jobs/" + quote(checked_job_id(job_id), safe="") + "/cancel")

    def draft_estimate(self, job_id):
        return self.request("GET", "/api/generate/jobs/" + quote(checked_job_id(job_id), safe="") + "/finalize/estimate")

    def finalize(self, job_id):
        # No body, no automatic retry. This is a separate paid 1080p task.
        return self.request("POST", "/api/generate/jobs/" + quote(checked_job_id(job_id), safe="") + "/finalize")

    def wait(self, job_id, timeout, interval, interrupted=lambda: None, progress=None):
        if (not isinstance(timeout, (int, float)) or not math.isfinite(timeout)
                or not isinstance(interval, (int, float)) or not math.isfinite(interval)):
            raise DreamAXError("조회 대기 시간과 확인 간격은 유효한 숫자로 입력하세요. 서버 작업을 취소한 것은 아닙니다.")
        if timeout <= 0:
            raise DreamAXError(f"조회 대기시간 초과. 작업은 취소되지 않았습니다. job_id={job_id}")
        interval = max(2, interval)
        deadline = time.monotonic() + timeout
        while True:
            interrupted()
            delay = interval
            limited = False
            try:
                result = self.job(job_id)
            except DreamAXError as error:
                if error.status != 429:
                    raise
                result = {"status": "processing"}
                limited = True
                delay = max(interval, error.retry_after or interval)
                if progress:
                    progress({"status": "rate_limited", "retry_after": delay})
            status = result.get("status")
            if progress and status and not limited:
                progress(result)
            if status in ("completed", "partial", "failed", "cancelled"):
                return result
            if status not in ("pending", "processing"):
                raise DreamAXError(f"알 수 없는 작업 상태: {status}. job_id={job_id}")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise DreamAXError(f"조회 대기시간 초과. 작업은 취소되지 않았습니다. Job 조회 노드로 이어서 확인하세요. job_id={job_id}")
            # Frequent interruption checks without hammering the provider.
            end_sleep = time.monotonic() + min(delay, remaining)
            while time.monotonic() < end_sleep:
                interrupted()
                time.sleep(min(0.25, max(0, end_sleep - time.monotonic())))

    def upload(self, filename, media_type, target_media_type, project_id="", model_id=""):
        path = Path(filename).expanduser().resolve()
        if not path.is_file():
            raise DreamAXError("레퍼런스 파일이 존재하지 않습니다.")
        data = {"media_type": media_type, "target_media_type": target_media_type}
        if project_id.strip():
            data["project_id"] = project_id.strip()
        if model_id:
            data["model_id"] = model_id
        with path.open("rb") as source:
            return self.request("POST", "/api/generate/references/upload",
                data=data, files={"file": (path.name, source)})

    def upload_stream(self, filename, source, media_type, target_media_type, project_id="", model_id=""):
        """Upload an in-memory ComfyUI IMAGE/VIDEO without exposing a local path widget."""
        data = {"media_type": media_type, "target_media_type": target_media_type}
        if project_id.strip():
            data["project_id"] = project_id.strip()
        if model_id:
            data["model_id"] = model_id
        source.seek(0)
        return self.request("POST", "/api/generate/references/upload",
            data=data, files={"file": (filename, source)})

    def download(self, file_path, destination, max_bytes=1024 * 1024 * 1024):
        """Only /files paths receive auth. External HTTPS URLs never receive it."""
        if file_path.startswith("/files/"):
            url = self.base + file_path
            authenticated = True
        elif urlsplit(file_path).scheme == "https":
            url = file_path
            authenticated = False
        else:
            raise DreamAXError("결과 URL은 /files/ 경로 또는 HTTPS URL이어야 합니다.")
        destination = Path(destination)
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            for _ in range(6):
                parsed = urlsplit(url)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                    raise DreamAXError("안전하지 않은 다운로드 URL입니다.")
                headers = {"Authorization": "Bearer " + self.key} if authenticated else {}
                with self.transport.request("GET", url, headers=headers,
                        timeout=(15, 90), stream=True, allow_redirects=False) as response:
                    if 300 <= response.status_code < 400:
                        location = response.headers.get("Location")
                        if not location:
                            raise DreamAXError("다운로드 redirect에 Location이 없습니다.")
                        url = urljoin(url, location)
                        # Even same-origin redirects drop auth; never leak the key.
                        authenticated = False
                        continue
                    if response.status_code != 200:
                        raise DreamAXError(f"결과 다운로드 실패: HTTP {response.status_code}")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    count = 0
                    with temporary.open("wb") as target:
                        for chunk in response.iter_content(1024 * 1024):
                            count += len(chunk)
                            if count > max_bytes:
                                raise DreamAXError("다운로드 제한(1 GiB)을 초과했습니다.")
                            target.write(chunk)
                    temporary.replace(destination)
                    return str(destination)
            raise DreamAXError("다운로드 redirect가 너무 많습니다.")
        except requests.RequestException:
            raise DreamAXError("결과 다운로드 연결 실패. Job 조회 후 다시 다운로드하세요.") from None
        finally:
            temporary.unlink(missing_ok=True)
