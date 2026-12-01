"""OS-backed credentials, separate from ComfyUI settings and workflow JSON."""
import hashlib
import ipaddress
import os
from urllib.parse import urlsplit

DEFAULT_BASE = "https://dreamax.ai"
DEFAULT_ENV = "DREAMAX_API_KEY"
SERVICE = "ComfyUI-DreamAX"
ACCOUNT = "https://dreamax.ai/DREAMAX_API_KEY"


class CredentialError(RuntimeError):
    pass


def _vault():
    try:
        import keyring
        backend = keyring.get_keyring()
        # Never silently persist keys to a plaintext/fallback/plugin backend.
        if backend.__class__.__module__ not in {
            "keyring.backends.Windows", "keyring.backends.macOS", "keyring.backends.SecretService"
        }:
            raise CredentialError("지원되는 OS 자격증명 저장소를 사용할 수 없습니다. 환경변수 방식을 사용하세요.")
        return backend
    except ImportError:
        raise CredentialError("설정 저장을 사용하려면 ComfyUI Python으로 requirements.txt를 다시 설치하세요.") from None
    except CredentialError:
        raise
    except Exception:
        raise CredentialError("OS 자격증명 저장소를 초기화하지 못했습니다. 환경변수 방식을 사용할 수 있습니다.") from None


def validate_key(key):
    if (not isinstance(key, str) or not key or len(key) > 4096
            or key.lower().startswith("bearer ") or any(ord(c) < 33 or ord(c) > 126 for c in key)):
        raise CredentialError("공백이나 Bearer 접두사 없이 API Key 원문만 입력하세요.")
    return key


def saved_key():
    try:
        backend = _vault()
    except CredentialError:
        # Optional dependency/backend unavailable: retain environment-only operation.
        return ""
    try:
        return backend.get_password(SERVICE, ACCOUNT) or ""
    except Exception:
        raise CredentialError("OS 자격증명 저장소를 읽지 못했습니다. 잠금/접근 권한을 확인하세요.") from None


def resolve_key(base_url, key_env):
    # A workflow must not redirect a globally saved credential to another API host.
    if base_url.rstrip("/") == DEFAULT_BASE and key_env == DEFAULT_ENV:
        stored = saved_key()
        if stored:
            return validate_key(stored)
    return os.environ.get(key_env, "").strip()


def credential_fingerprint(base_url, key_env):
    return hashlib.sha256(resolve_key(base_url.strip(), key_env.strip()).encode()).hexdigest()


def credential_status():
    try:
        _vault()
        stored = bool(saved_key())
        available, message = True, ""
    except CredentialError as error:
        stored, available, message = False, False, str(error)
    env = bool(os.environ.get(DEFAULT_ENV, "").strip())
    return {"configured": stored, "environment_configured": env, "available": available,
            "source": "settings" if stored else "environment" if env else "none", "message": message}


def save_key(key):
    validate_key(key)
    try:
        _vault().set_password(SERVICE, ACCOUNT, key)
    except CredentialError:
        raise
    except Exception:
        raise CredentialError("API Key를 OS 자격증명 저장소에 저장하지 못했습니다.") from None


def delete_key():
    try:
        backend = _vault()
        if backend.get_password(SERVICE, ACCOUNT):
            backend.delete_password(SERVICE, ACCOUNT)
    except CredentialError:
        raise
    except Exception:
        raise CredentialError("저장된 API Key를 삭제하지 못했습니다.") from None


def local_request_allowed(request):
    """Reject remote, proxy-forwarded, cross-origin and DNS-rebinding requests."""
    try:
        if not ipaddress.ip_address(request.remote).is_loopback:
            return False
        host = urlsplit("//" + request.host).hostname
        if host not in {"localhost", "127.0.0.1", "::1"}:
            return False
        if any(h.lower().startswith(("x-forwarded-", "forwarded")) for h in request.headers):
            return False
        if request.headers.get("Sec-Fetch-Site", "") not in {"", "same-origin", "none"}:
            return False
        origin = request.headers.get("Origin")
        if origin and origin != f"{request.scheme}://{request.host}":
            return False
        return True
    except (ValueError, TypeError):
        return False
