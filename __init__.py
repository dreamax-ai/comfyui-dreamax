from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS
from .client import Client, DreamAXError

try:
    import asyncio
    from aiohttp import web
    from server import PromptServer
    from .credentials import credential_status, save_key, delete_key, local_request_allowed, CredentialError

    @PromptServer.instance.routes.get("/dreamax/api/credential")
    async def dreamax_credential_status(request):
        if not local_request_allowed(request):
            return web.json_response({"error": "키 관리는 localhost 로컬 접속에서만 허용됩니다."}, status=403)
        status = await asyncio.to_thread(credential_status)
        return web.json_response(status, headers={"Cache-Control": "no-store"})

    @PromptServer.instance.routes.post("/dreamax/api/credential")
    async def dreamax_credential_update(request):
        if not local_request_allowed(request):
            return web.json_response({"error": "키 관리는 localhost 로컬 접속에서만 허용됩니다."}, status=403)
        if request.content_type != "application/json" or (request.content_length or 0) > 8192:
            return web.json_response({"error": "잘못된 키 설정 요청입니다."}, status=400)
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise CredentialError("잘못된 키 설정 요청입니다.")
            if body.get("action") == "save" and set(body) == {"action", "key"}:
                await asyncio.to_thread(save_key, body["key"])
            elif body == {"action": "delete"}:
                await asyncio.to_thread(delete_key)
            else:
                raise CredentialError("잘못된 키 설정 요청입니다.")
            status = await asyncio.to_thread(credential_status)
            return web.json_response(status, headers={"Cache-Control": "no-store"})
        except CredentialError as error:
            return web.json_response({"error": str(error)}, status=400, headers={"Cache-Control": "no-store"})
        except Exception:
            return web.json_response({"error": "키 설정을 처리하지 못했습니다. 입력 형식과 OS 저장소를 확인하세요."}, status=400)

    @PromptServer.instance.routes.post("/dreamax/api/models")
    async def dreamax_models(request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"error": "연결 설정 형식이 잘못되었습니다."}, status=400)
            client = Client(body.get("base_url", ""), body.get("api_key_env", "DREAMAX_API_KEY"))
            models = await asyncio.to_thread(client.models, body.get("media_type", ""), body.get("project_id", ""))
            return web.json_response({"models": models})
        except DreamAXError as error:
            return web.json_response({"error": str(error)}, status=400)
        except Exception:
            return web.json_response({"error": "모델 목록 조회 중 오류가 발생했습니다."}, status=500)

    @PromptServer.instance.routes.post("/dreamax/api/check")
    async def dreamax_check(request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"error": "연결 설정 형식이 잘못되었습니다."}, status=400)
            client = Client(body.get("base_url", ""), body.get("api_key_env", "DREAMAX_API_KEY"))
            models = await asyncio.to_thread(client.models)
            if not isinstance(models, list):
                raise DreamAXError("모델 목록 응답 형식을 확인할 수 없습니다.")
            count = sum(1 for model in models if isinstance(model, dict) and model.get("is_active", True))
            return web.json_response({"ok": True, "message": f"연결·인증 확인 완료. 활성 모델 {count}개. 생성 요청 및 Credit 차감은 하지 않았습니다."})
        except DreamAXError as error:
            return web.json_response({"error": str(error)}, status=400)
        except Exception:
            return web.json_response({"error": "연결 확인 중 오류가 발생했습니다. 주소와 환경변수 이름을 확인하세요."}, status=500)
except ImportError:
    # Keep the module importable when the ComfyUI server runtime is unavailable.
    pass

WEB_DIRECTORY = "./web"
__version__ = "1.0.0"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
