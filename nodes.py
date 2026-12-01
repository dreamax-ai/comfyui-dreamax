import hashlib
from io import BytesIO
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from .client import Client, DreamAXError
from .runtime import progress_reporter


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


def parse(value, kind, label):
    try:
        def reject_constant(_value):
            raise ValueError("non-finite JSON number")
        result = json.loads(value, parse_constant=reject_constant)
    except (TypeError, ValueError):
        raise DreamAXError(f"{label} JSON 형식이 잘못되었습니다.") from None
    if not isinstance(result, kind):
        raise DreamAXError(f"{label} JSON 타입이 잘못되었습니다.")
    return result


def interrupted():
    import comfy.model_management
    comfy.model_management.throw_exception_if_processing_interrupted()


def generation_summary(job, job_id, local_file_path, media_label, reused=False):
    media = job.get("media") if isinstance(job.get("media"), list) else []
    return encode({
        "status": job.get("status", "completed"),
        "job_id": job.get("job_id") or job_id,
        "media_type": media_label,
        "result_count": len([item for item in media if item]),
        "preview_count": 1,
        "request_reused": reused,
        "credit_charged": job.get("credit_charged", job.get("credits_charged")),
        "credit_refunded": job.get("credit_refunded", job.get("credits_refunded")),
        "credit_settled": job.get("credit_settled"),
        "failure_reasons": job.get("failure_reasons", []),
        "refund_pending": job.get("refund_pending", False),
        "local_file_path": local_file_path,
        "comfyui_warning": job.get("comfyui_warning"),
    })


def cancelled_result(job, outputs):
    """A cancelled server job has no media; do not fail Preview/Save downstream."""
    from comfy_execution.graph_utils import ExecutionBlocker
    return {"ui": {"text": [encode(job)], "dreamax_job_id": [job.get("job_id", "")]},
            "result": tuple(ExecutionBlocker(None) for _ in range(outputs))}


def estimated_credit(result):
    value = result.get("estimated_credit") if isinstance(result, dict) else None
    if (not isinstance(value, (int, float)) or isinstance(value, bool)
            or not math.isfinite(value) or value < 0):
        raise DreamAXError("예상 Credit 응답을 확인할 수 없습니다. 최종 생성 요청은 보내지 않았습니다. 10번 비용 조회를 다시 확인하거나 관리자에게 문의하세요.")
    return float(value)


def local_preview_ui(local_file_path, media_type):
    """Same UI contract as ComfyUI SavedImages / PreviewVideo, no re-encode."""
    import folder_paths
    root = Path(folder_paths.get_output_directory()).resolve()
    try:
        relative = Path(local_file_path).resolve().relative_to(root)
    except ValueError:
        return {}
    result = {"images": [{"filename": relative.name,
                          "subfolder": relative.parent.as_posix() if relative.parent.as_posix() != "." else "",
                          "type": "output"}]}
    if media_type == "video":
        result["animated"] = (True,)
    return result


def first_downloadable(job_json):
    job = parse(job_json, dict, "job")
    for index, item in enumerate(job.get("media") or []):
        if isinstance(item, dict) and item.get("file_path"):
            return index
    reasons = ", ".join(str(value.get("message") or value.get("code") or value) if isinstance(value, dict) else str(value)
                        for value in job.get("failure_reasons", []))
    raise DreamAXError(f"다운로드할 결과가 없습니다. 작업 번호: {job.get('job_id', '조회 결과 확인')}\n"
                       f"상태: {job.get('status')}, 사유: {reasons or '원본 사용 승인 또는 작업 상세를 확인하세요.'}\n"
                       "12번 상태 조회 또는 09/14/15번 복구 템플릿으로 확인하세요. 생성 템플릿 재실행은 새 과금이 될 수 있습니다.")


class Connection:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "base_url": ("STRING", {"default": "https://dreamax.ai", "tooltip": "DreamAX HTTPS API 주소입니다. 별도 안내를 받은 경우 해당 주소를 입력하며 /api는 제외합니다."}),
            "api_key_env": ("STRING", {"default": "DREAMAX_API_KEY", "tooltip": "기본값은 설정 화면에 저장한 키를 우선 사용하고, 없으면 환경변수를 읽습니다. 키 원문은 입력하지 마세요."})}}
    RETURN_TYPES = ("DREAMAX_CONNECTION",)
    FUNCTION = "connect"
    CATEGORY = "DreamAX/1. 시작"
    DESCRIPTION = "DreamAX 설정 키 또는 기존 환경변수로 연결합니다. Key 원문은 워크플로우에 저장하지 않습니다."

    @classmethod
    def IS_CHANGED(cls, base_url, api_key_env):
        from .credentials import credential_fingerprint
        return credential_fingerprint(base_url, api_key_env)

    def connect(self, base_url, api_key_env):
        return (Client(base_url, api_key_env),)


class Models:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"connection": ("DREAMAX_CONNECTION",)}}
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("models_json",)
    FUNCTION = "list_models"
    CATEGORY = "DreamAX/1. 시작"
    DESCRIPTION = "현재 계정에서 사용할 수 있는 모델 ID와 입력·레퍼런스 스키마를 조회합니다."
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def list_models(self, connection):
        result = encode(connection.models())
        return {"ui": {"text": [result]}, "result": (result,)}


def _model_name(model):
    return str(model.get("display_name") or model.get("name") or
               model.get("model_name") or "").strip()


def _model_id(model):
    return str(model.get("model_id") or model.get("id") or model.get("code") or "").strip()


def model_id(selection):
    if isinstance(selection, dict):
        value = _model_id(selection)
    else:
        value = str(selection or "").strip()
    if not value:
        raise DreamAXError("선택한 모델의 내부 정보를 확인할 수 없습니다. 모델 목록을 새로고침하세요.")
    return value


def schema_field_names(schema):
    """Accept JSON Schema and DreamAX field-list variants without coupling to one model."""
    names = set()
    if isinstance(schema, dict):
        properties = schema.get("properties")
        if isinstance(properties, dict):
            names.update(str(key) for key in properties)
        for key in ("fields", "inputs", "items"):
            names.update(schema_field_names(schema.get(key)))
        for key in ("name", "key", "field", "field_name", "parameter"):
            if isinstance(schema.get(key), str):
                names.add(schema[key])
    elif isinstance(schema, list):
        for item in schema:
            names.update(schema_field_names(item))
    return names


def schema_fields(model):
    schema = model.get("input_schema", {}) if isinstance(model, dict) else {}
    fields = schema.get("fields", []) if isinstance(schema, dict) else []
    return {str(item.get("key")): item for item in fields
            if isinstance(item, dict) and item.get("key")}


def mode_for_references(selection, references):
    fields = schema_fields(selection)
    options = fields.get("mode", {}).get("options", [])
    roles = {item.get("role") for item in references if isinstance(item, dict)}
    if not options or not references:
        return None
    if str(selection.get("media_type", "")).lower() == "image":
        return "i2i" if "i2i" in options else None
    if "video" in roles:
        # A video can supply camera/motion/style reference; it does not imply editing.
        return next((value for value in options if normalized_mode(value) in
                     {"r2v", "multi_reference", "reference", "multireference"}), None)
    if "last_frame" in roles:
        return next((value for value in options if normalized_mode(value) in
                     {"start_end", "start_end_frame", "start_end_frames", "first_last_frame", "first_last_frames"}),
                    "i2v" if "i2v" in options else None)
    if roles & {"first_frame", "image"}:
        return next((value for value in ("i2v", "r2v") if value in options), None)
    return None


def normalized_mode(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).lower()).strip("_")


def seedance25(selection):
    name = " ".join(str(selection.get(key, "")) for key in ("name", "display_name", "model_name", "code", "model_id"))
    return bool(re.search(r"seedance[ _-]*2[. _-]*5(?:\D|$)", name, re.IGNORECASE))


def editing_mode(value):
    return normalized_mode(value) in {"edit", "video_edit", "video_editing"}


def apply_edit_constraints(selection, params):
    if not seedance25(selection) or not editing_mode(params.get("mode")):
        return params
    fields = schema_fields(selection)
    ratio = next((key for key in ("ratio", "aspect_ratio") if key in fields), None)
    duration = next((key for key in ("duration", "duration_seconds", "seconds") if key in fields), None)
    if ratio and params.get(ratio, "adaptive") != "adaptive":
        raise DreamAXError("Seedance 2.5 Video Edit의 화면비는 adaptive여야 합니다. 입력 영상의 비율을 따릅니다.")
    if duration and params.get(duration, -1) != -1:
        raise DreamAXError("Seedance 2.5 Video Edit의 길이는 -1이어야 합니다. 편집 원본은 4~30초여야 합니다.")
    if ratio:
        params[ratio] = "adaptive"
    if duration:
        params[duration] = -1
    return params


def reference_required(schema):
    if isinstance(schema, dict):
        for key in ("min_count", "minItems", "minimum"):
            value = schema.get(key)
            if isinstance(value, (int, float)) and value > 0:
                return True
        return any(reference_required(value) for value in schema.values())
    if isinstance(schema, list):
        return any(reference_required(value) for value in schema)
    return False


def validate_references(selection, references):
    schema = selection.get("reference_schema", {}) if isinstance(selection, dict) else {}
    references = list(references or [])
    if references and not schema:
        raise DreamAXError("선택한 모델은 레퍼런스 입력을 지원하지 않습니다. 편집/레퍼런스 모델을 선택하세요.")
    if not references and reference_required(schema):
        raise DreamAXError("선택한 모델은 레퍼런스가 필수입니다. 이미지 또는 영상 레퍼런스 노드를 연결하세요.")
    role_bucket = {"image": "image", "first_frame": "frame", "last_frame": "frame",
                   "video": "video", "audio": "audio"}
    counts = {}
    for item in references:
        role = item.get("role", "image") if isinstance(item, dict) else None
        if not role:
            continue
        bucket = role_bucket.get(role)
        if not bucket or not isinstance(schema.get(bucket), dict) or role not in schema[bucket].get("roles", []):
            raise DreamAXError(f"선택한 모델은 {role} 레퍼런스 역할을 지원하지 않습니다.")
        counts[bucket] = counts.get(bucket, 0) + 1
    for bucket, count in counts.items():
        maximum = schema[bucket].get("max_count")
        if isinstance(maximum, int) and count > maximum:
            raise DreamAXError(f"{bucket} 레퍼런스는 최대 {maximum}개까지 사용할 수 있습니다.")
    for bucket in ("image", "frame", "video", "audio"):
        spec = schema.get(bucket, {})
        minimum = spec.get("min_count", 0) if isinstance(spec, dict) else 0
        if isinstance(minimum, int) and counts.get(bucket, 0) < minimum:
            raise DreamAXError(f"{bucket} 레퍼런스가 최소 {minimum}개 필요합니다.")
    for exclusive in schema.get("exclusive", []) if isinstance(schema, dict) else []:
        used = [bucket for bucket in exclusive if counts.get(bucket)]
        if len(used) > 1:
            raise DreamAXError("선택한 모델에서 함께 사용할 수 없는 레퍼런스 조합입니다: " + ", ".join(used))
    return references


def prepare_params(selection, params_json, references):
    params = parse(params_json, dict, "params")
    inferred_mode = mode_for_references(selection, references)
    if inferred_mode and "mode" not in params:
        params["mode"] = inferred_mode
    params = apply_edit_constraints(selection, params)
    definitions = schema_fields(selection)
    for name, value in params.items():
        if definitions and name not in definitions:
            raise DreamAXError(f"선택 모델이 지원하지 않는 옵션입니다: {name}")
        definition = definitions.get(name, {})
        sentinel = seedance25(selection) and name in {"duration", "duration_seconds", "seconds"} and value == -1
        if not sentinel and definition.get("options") and value not in definition["options"]:
            raise DreamAXError(f"{name}의 허용값을 모델 옵션에서 확인하세요.")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            for bound, invalid in (("min", lambda x: value < x), ("max", lambda x: value > x)):
                sentinel = seedance25(selection) and name in {"duration", "duration_seconds", "seconds"} and value == -1
                if not sentinel and definition.get(bound) is not None and invalid(definition[bound]):
                    raise DreamAXError(f"{name} 값이 모델의 {bound} 범위를 벗어납니다.")
    return encode(params)


class MediaModelSelect:
    """Customer-facing selector: show names, keep provider IDs inside the graph."""

    PLACEHOLDER = "사용 가능한 모델을 불러오는 중입니다"
    MEDIA_TYPE = ""
    REQUIRES_REFERENCES = False
    EXCLUDES_REQUIRED_REFERENCES = False
    REFERENCE_BUCKET = ""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "model": ([cls.PLACEHOLDER], {"tooltip": f"사용 가능한 {cls.MEDIA_TYPE} 모델명만 표시합니다."})},
            "optional": {"project_id": ("STRING", {"default": "", "tooltip": "선택 사항. 지정하면 모델 조회·레퍼런스·생성이 같은 프로젝트를 사용합니다."})}}

    RETURN_TYPES = ("DREAMAX_MODEL", "STRING")
    RETURN_NAMES = ("selected_model", "model_guide")
    FUNCTION = "select"
    CATEGORY = "DreamAX/1. 시작"

    @classmethod
    def VALIDATE_INPUTS(cls, model):
        # The browser populates this combo from the authenticated API, not INPUT_TYPES.
        return True

    def select(self, connection, model, project_id=""):
        selected_name = str(model).strip()
        if not selected_name or selected_name == self.PLACEHOLDER:
            raise DreamAXError("모델 목록을 불러온 후 사용할 모델을 선택하세요.")
        candidates = connection.models(self.MEDIA_TYPE, project_id.strip()) if project_id.strip() else connection.models()
        matches = [item for item in candidates
                   if str(item.get("media_type", "")).lower() == self.MEDIA_TYPE
                   and (item.get("category") or "generation") == "generation"
                   and item.get("is_active", True) is not False
                   and _model_name(item) == selected_name and _model_id(item)
                   and (not self.REQUIRES_REFERENCES or bool(item.get("reference_schema")))
                   and (not self.REFERENCE_BUCKET or
                        bool(item.get("reference_schema", {}).get(self.REFERENCE_BUCKET)))
                   and (not self.EXCLUDES_REQUIRED_REFERENCES or
                        not reference_required(item.get("reference_schema", {})))]
        if len(matches) == 1:
            selected = dict(matches[0], _dreamax_project_id=project_id.strip())
            guide = encode({
                "model": _model_name(selected),
                "media_type": selected.get("media_type", self.MEDIA_TYPE),
                "input_schema": selected.get("input_schema", {}),
                "reference_schema": selected.get("reference_schema", {}),
            })
            return (selected, guide)
        if len(matches) > 1:
            raise DreamAXError("같은 이름의 모델이 여러 개입니다. 관리자에게 모델 표시명 구분을 요청하세요.")
        raise DreamAXError(f"선택한 {self.MEDIA_TYPE} 모델을 현재 계정에서 찾을 수 없습니다. 목록을 새로고침하세요.")


class ImageModelSelect(MediaModelSelect):
    MEDIA_TYPE = "image"
    EXCLUDES_REQUIRED_REFERENCES = True
    DESCRIPTION = "사용 가능한 이미지 모델명만 표시하고 선택합니다. 내부 Model ID는 화면에 표시하지 않습니다."


class VideoModelSelect(MediaModelSelect):
    MEDIA_TYPE = "video"
    EXCLUDES_REQUIRED_REFERENCES = True
    DESCRIPTION = "사용 가능한 영상 모델명만 표시하고 선택합니다. 내부 Model ID는 화면에 표시하지 않습니다."


class ImageEditModelSelect(ImageModelSelect):
    REQUIRES_REFERENCES = True
    EXCLUDES_REQUIRED_REFERENCES = False
    REFERENCE_BUCKET = "image"
    DESCRIPTION = "레퍼런스 입력을 지원하는 이미지 생성·편집 모델만 표시합니다."


class VideoReferenceModelSelect(VideoModelSelect):
    REQUIRES_REFERENCES = True
    EXCLUDES_REQUIRED_REFERENCES = False
    DESCRIPTION = "이미지·영상 레퍼런스를 지원하는 영상 모델만 표시합니다."


class VideoFrameModelSelect(VideoReferenceModelSelect):
    REFERENCE_BUCKET = "frame"
    DESCRIPTION = "시작·끝 프레임을 지원하는 영상 모델만 표시합니다."


class VideoEditModelSelect(VideoReferenceModelSelect):
    REFERENCE_BUCKET = "video"
    DESCRIPTION = "영상 레퍼런스 또는 영상 편집 입력을 지원하는 모델만 표시합니다."


class VideoAudioModelSelect(VideoReferenceModelSelect):
    REFERENCE_BUCKET = "audio"
    DESCRIPTION = "오디오 레퍼런스를 지원하는 영상 모델만 표시합니다."


class ModelOptions:
    @classmethod
    def VALIDATE_INPUTS(cls, aspect_ratio, resolution, audio, mode, output_format,
                        quality, transparent_background, web_search, thinking_level, draft="모델 기본값",
                        duration_seconds=0, fps=0, seed=-1, batch_count=0, width=0, height=0):
        # Dynamic combo values are checked against the selected model at execution.
        for name, value, low, high, label in (
            ("duration_seconds", duration_seconds, -1, 60, "영상 길이"),
            ("fps", fps, 0, 120, "FPS"), ("seed", seed, -1, 2147483647, "Seed"),
            ("batch_count", batch_count, 0, 16, "생성 개수"),
            ("width", width, 0, 16384, "사용자 지정 너비"),
            ("height", height, 0, 16384, "사용자 지정 높이")):
            if (not isinstance(value, (int, float)) or isinstance(value, bool)
                    or not math.isfinite(value) or value != int(value) or not low <= value <= high):
                return (f"[생성 옵션 입력 오류] {label} ({name}): {value!r}\n"
                        f"{low}~{high} 범위의 정수를 입력하세요. 기본값은 {'-1' if name == 'seed' else '0'}입니다.\n"
                        "NaN/빈 값이면 옵션을 다시 입력하거나 최신 템플릿을 새로 불러오세요. 생성 요청은 실행되지 않았습니다.")
        return True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "selected_model": ("DREAMAX_MODEL",),
            "aspect_ratio": (["모델 기본값", "auto", "adaptive", "1:1", "2:1", "20:9", "19.5:9", "21:9", "16:9", "5:4", "4:3", "3:2", "2:3", "3:4", "4:5", "9:16", "9:19.5", "9:20", "1:2", "4:1", "1:4", "8:1", "1:8"],),
            "resolution": (["모델 기본값", "0.5K", "1K", "1k", "1.5K", "2K", "2k", "3K", "4K", "4k", "480p", "480P", "720p", "768P", "1080p", "1024x1024", "1536x1024", "1024x1536", "2048x2048", "2048x1152", "3840x2160", "2160x3840"],),
            "duration_seconds": ("INT", {"default": 0, "min": -1, "max": 60, "tooltip": "0: 모델 기본값. -1: 지원 모델의 자동 길이/입력 영상 길이. Seedance 2.5 편집 원본은 4~30초입니다."}),
            "fps": ("INT", {"default": 0, "min": 0, "max": 120, "tooltip": "0은 모델 기본값입니다."}),
            "seed": ("INT", {"default": -1, "min": -1, "max": 2147483647, "control_after_generate": False, "tooltip": "-1은 미지정입니다. 동일 결과를 보장하지 않습니다. 자동 변경 없이 입력한 값을 유지합니다."}),
            "batch_count": ("INT", {"default": 0, "min": 0, "max": 16, "tooltip": "0은 모델 기본값입니다."}),
            "audio": (["모델 기본값", "사용", "사용 안 함"],),
            "negative_prompt": ("STRING", {"default": "", "multiline": True}),
            "mode": (["모델 자동", "t2i", "i2i", "t2v", "i2v", "r2v", "edit", "start_end"],),
            "output_format": (["모델 기본값", "png", "jpeg", "webp", "mp4", "mov"],),
            "quality": (["모델 기본값", "low", "medium", "high", "xhigh", "max"],),
            "transparent_background": (["모델 기본값", "사용", "사용 안 함"],),
            "web_search": (["모델 기본값", "사용", "사용 안 함"],),
            "thinking_level": (["모델 기본값", "minimal", "high"],),
            "width": ("INT", {"default": 0, "min": 0, "max": 16384, "tooltip": "0은 미지정입니다."}),
            "height": ("INT", {"default": 0, "min": 0, "max": 16384, "tooltip": "0은 미지정입니다."}),
            "extra_options_json": ("STRING", {"default": "{}", "multiline": True,
                "tooltip": "목록에 없는 모델 전용 옵션이 있을 때만 API Reference의 필드명으로 추가합니다."}),
        }, "optional": {"draft": (["모델 기본값", "사용", "사용 안 함"], {"tooltip": "지원 모델의 480p 초안 모드. 최종 1080p 생성은 별도 과금됩니다."})}}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("params_json", "options_guide")
    FUNCTION = "build"
    CATEGORY = "DreamAX/2. 생성 설정"
    DESCRIPTION = "해상도·화면비·길이·Seed 등 공통 옵션을 모델 input_schema와 대조하여 생성 옵션으로 만듭니다."

    def build(self, selected_model, aspect_ratio, resolution, duration_seconds, fps,
              seed, batch_count, audio, negative_prompt, mode, output_format, quality,
              transparent_background, web_search, thinking_level, width, height,
              extra_options_json, draft="모델 기본값"):
        valid = self.VALIDATE_INPUTS(aspect_ratio, resolution, audio, mode, output_format,
                                    quality, transparent_background, web_search, thinking_level, draft,
                                    duration_seconds, fps, seed, batch_count, width, height)
        if valid is not True:
            raise DreamAXError(valid)
        options = parse(extra_options_json, dict, "추가 옵션")
        values = {
            "aspect_ratio": None if aspect_ratio == "모델 기본값" else aspect_ratio,
            "resolution": None if resolution == "모델 기본값" else resolution,
            "duration": duration_seconds or None,
            "fps": fps or None,
            "seed": None if seed < 0 else seed,
            "batch_count": batch_count or None,
            "generate_audio": None if audio == "모델 기본값" else audio == "사용",
            "negative_prompt": negative_prompt.strip() or None,
            "mode": None if mode == "모델 자동" else mode,
            "output_format": None if output_format == "모델 기본값" else output_format,
            "quality": None if quality == "모델 기본값" else quality,
            "transparent_background": None if transparent_background == "모델 기본값" else transparent_background == "사용",
            "web_search": None if web_search == "모델 기본값" else web_search == "사용",
            "thinking_level": None if thinking_level == "모델 기본값" else thinking_level,
            "width": width or None,
            "height": height or None,
            "draft": None if draft == "모델 기본값" else draft == "사용",
        }
        fields = schema_field_names(selected_model.get("input_schema", {}))
        aliases = {
            "aspect_ratio": ("ratio", "aspect_ratio"),
            "resolution": ("resolution", "resolution_level"),
            "duration": ("duration", "duration_seconds", "seconds"),
            "generate_audio": ("generate_audio", "with_audio", "audio"),
            "fps": ("fps", "frame_rate"),
            "batch_count": ("batch_count", "n", "count"),
        }
        unsupported = []
        for canonical, value in values.items():
            if value is None:
                continue
            candidates = aliases.get(canonical, (canonical,))
            destination = next((name for name in candidates if name in fields), canonical)
            if fields and destination not in fields:
                unsupported.append(canonical)
                continue
            options[destination] = value
            definition = schema_fields(selected_model).get(destination, {})
            allowed = definition.get("options")
            sentinel = seedance25(selected_model) and canonical == "duration" and value == -1
            if not sentinel and allowed and value not in allowed and str(value) not in {str(item) for item in allowed}:
                raise DreamAXError(f"{destination}={value} 값은 선택한 모델에서 지원되지 않습니다. 허용값: {', '.join(map(str, allowed))}")
            if not sentinel and allowed and value not in allowed:
                value = next(item for item in allowed if str(item) == str(value))
                options[destination] = value
            minimum, maximum = definition.get("min"), definition.get("max")
            sentinel = seedance25(selected_model) and canonical == "duration" and value == -1
            if not sentinel and isinstance(value, (int, float)) and minimum is not None and value < minimum:
                raise DreamAXError(f"{destination} 최소값은 {minimum}입니다.")
            if isinstance(value, (int, float)) and maximum is not None and value > maximum:
                raise DreamAXError(f"{destination} 최대값은 {maximum}입니다.")
        if unsupported:
            raise DreamAXError(
                "선택한 모델에서 지원하지 않는 옵션입니다: " + ", ".join(unsupported) +
                ". 해당 값을 모델 기본값으로 되돌리거나 모델 가이드를 확인하세요."
            )
        guide = encode({
            "model": _model_name(selected_model),
            "applied_options": options,
            "available_fields": sorted(fields),
        })
        return (prepare_params(selected_model, encode(options), []), guide)


class Upload:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "file_path": ("STRING", {"default": "", "tooltip": "ComfyUI가 실행되는 PC에서 접근 가능한 파일의 전체 경로입니다."}),
            "media_type": (["image", "video", "audio"], {"tooltip": "업로드할 원본 파일 유형입니다."}),
            "target_media_type": (["image", "video"], {"tooltip": "이 레퍼런스를 사용할 생성 결과 유형입니다."}),
            "project_id": ("STRING", {"default": "", "tooltip": "특정 프로젝트에 연결할 때만 입력합니다. 일반 사용 시 비워 둡니다."})}}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("reference_id", "reference_json")
    FUNCTION = "upload"
    CATEGORY = "DreamAX/3. 레퍼런스 (선택)"
    DESCRIPTION = "이미지·영상·오디오 파일을 DreamAX 레퍼런스로 업로드하고 reference_id를 반환합니다."

    @classmethod
    def IS_CHANGED(cls, file_path, **kwargs):
        path = Path(file_path).expanduser()
        if not path.is_file():
            return "missing"
        digest = hashlib.sha256()
        with path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def upload(self, connection, file_path, media_type, target_media_type, project_id):
        result = connection.upload(file_path, media_type, target_media_type, project_id)
        return (result["reference_id"], encode(result))


REFERENCE_ROLES = ["자동", "image", "first_frame", "last_frame", "video", "audio"]


def upload_context(selection, project_id):
    selected_project = (selection or {}).get("_dreamax_project_id", "")
    if project_id.strip() and selected_project and project_id.strip() != selected_project:
        raise DreamAXError("모델 선택과 레퍼런스의 프로젝트가 다릅니다. 같은 프로젝트로 맞추세요.")
    return project_id.strip() or selected_project, model_id(selection) if selection else ""


def append_reference(existing, upload_result, role, media_type):
    reference_id = str(upload_result.get("reference_id", "")).strip()
    if not reference_id:
        raise DreamAXError("레퍼런스 업로드 응답에 reference_id가 없습니다.")
    references = list(existing or [])
    item = {"reference_id": reference_id}
    item["role"] = media_type if role == "자동" else role
    references.append(item)
    summary = encode({
        "status": "uploaded",
        "media_type": media_type,
        "role": role,
        "reference_count": len(references),
    })
    return references, summary


class ImageReference:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "image": ("IMAGE",),
            "target_media_type": (["image", "video"],),
            "role": (["자동", "image", "first_frame", "last_frame"], {"tooltip": "이미지 편집은 image, 영상 시작·끝 프레임은 first_frame/last_frame을 사용합니다."}),
            "project_id": ("STRING", {"default": ""}),
        }, "optional": {
            "references": ("DREAMAX_REFERENCES",),
            "selected_model": ("DREAMAX_MODEL", {"tooltip": "모델 선택을 연결하면 업로드부터 모델 규격·프로젝트를 적용합니다."}),
        }}
    RETURN_TYPES = ("DREAMAX_REFERENCES", "STRING")
    RETURN_NAMES = ("references", "upload_summary")
    FUNCTION = "upload"
    CATEGORY = "DreamAX/4. 레퍼런스"
    DESCRIPTION = "ComfyUI Load Image 결과를 DreamAX에 업로드하고, 생성 노드에 바로 연결할 레퍼런스 목록을 만듭니다."
    OUTPUT_NODE = True

    def upload(self, connection, image, target_media_type, role, project_id, references=None, selected_model=None):
        if len(image) != 1:
            raise DreamAXError("이미지 레퍼런스는 한 노드에 한 장씩 연결하세요. 여러 장은 레퍼런스 노드를 이어 연결합니다.")
        import numpy as np
        from PIL import Image as PILImage
        array = image[0].detach().cpu().numpy() if hasattr(image[0], "detach") else np.asarray(image[0])
        pixels = np.clip(array * 255.0, 0, 255).astype(np.uint8)
        source = BytesIO()
        PILImage.fromarray(pixels).save(source, format="PNG")
        project_id, selected_id = upload_context(selected_model, project_id)
        result = connection.upload_stream("comfyui-reference.png", source, "image", target_media_type, project_id, selected_id)
        output = append_reference(references, result, role, "image")
        return {"ui": {"text": [output[1]]}, "result": output}


class VideoReference:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "video": ("VIDEO",),
            "role": (["자동", "video"], {"tooltip": "영상 레퍼런스는 일반적으로 video 역할을 사용합니다."}),
            "project_id": ("STRING", {"default": ""}),
        }, "optional": {
            "references": ("DREAMAX_REFERENCES",),
            "selected_model": ("DREAMAX_MODEL",),
        }}
    RETURN_TYPES = ("DREAMAX_REFERENCES", "STRING")
    RETURN_NAMES = ("references", "upload_summary")
    FUNCTION = "upload"
    CATEGORY = "DreamAX/4. 레퍼런스"
    DESCRIPTION = "ComfyUI Load Video 결과를 MP4로 준비해 DreamAX에 업로드하고 레퍼런스 목록에 추가합니다."
    OUTPUT_NODE = True

    def upload(self, connection, video, role, project_id, references=None, selected_model=None):
        try:
            from comfy_api.latest import Types
        except (ImportError, AttributeError) as error:
            raise DreamAXError("VIDEO 레퍼런스를 지원하는 최신 ComfyUI가 필요합니다.") from error
        source = BytesIO()
        video.save_to(source, format=Types.VideoContainer.MP4, codec=Types.VideoCodec.H264)
        project_id, selected_id = upload_context(selected_model, project_id)
        result = connection.upload_stream("comfyui-reference.mp4", source, "video", "video", project_id, selected_id)
        output = append_reference(references, result, role, "video")
        return {"ui": {"text": [output[1]]}, "result": output}


class AudioReference:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "audio": ("AUDIO",),
            "project_id": ("STRING", {"default": ""}),
        }, "optional": {
            "references": ("DREAMAX_REFERENCES",),
            "selected_model": ("DREAMAX_MODEL",),
        }}
    RETURN_TYPES = ("DREAMAX_REFERENCES", "STRING")
    RETURN_NAMES = ("references", "upload_summary")
    FUNCTION = "upload"
    CATEGORY = "DreamAX/4. 레퍼런스"
    DESCRIPTION = "ComfyUI 오디오를 WAV로 변환해 영상 생성용 audio 레퍼런스로 추가합니다."
    OUTPUT_NODE = True

    def upload(self, connection, audio, project_id, references=None, selected_model=None):
        import numpy as np
        import wave
        waveform = audio.get("waveform") if isinstance(audio, dict) else None
        sample_rate = audio.get("sample_rate") if isinstance(audio, dict) else None
        if waveform is None or not sample_rate:
            raise DreamAXError("ComfyUI AUDIO 입력에서 waveform 또는 sample_rate를 확인할 수 없습니다.")
        data = waveform[0].detach().cpu().numpy() if hasattr(waveform[0], "detach") else np.asarray(waveform[0])
        if data.ndim == 1:
            data = data[None, :]
        pcm = (np.clip(data, -1.0, 1.0).T * 32767.0).astype("<i2")
        source = BytesIO()
        with wave.open(source, "wb") as target:
            target.setnchannels(pcm.shape[1])
            target.setsampwidth(2)
            target.setframerate(int(sample_rate))
            target.writeframes(pcm.tobytes())
        project_id, selected_id = upload_context(selected_model, project_id)
        result = connection.upload_stream("comfyui-reference.wav", source, "audio", "video", project_id, selected_id)
        output = append_reference(references, result, "audio", "audio")
        return {"ui": {"text": [output[1]]}, "result": output}


class Submit:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "model_id": ("STRING", {"default": "", "tooltip": "모델 목록 노드에서 확인한 model_id를 입력합니다."}),
            "prompt": ("STRING", {"default": "", "multiline": True, "tooltip": "이미지 또는 영상에 대한 생성 프롬프트입니다."}),
            "params_json": ("STRING", {"default": "{}", "multiline": True, "tooltip": "모델별 옵션입니다. 먼저 {}로 테스트하고 모델 input_schema에 따라 옵션을 추가합니다."}),
            "references_json": ("STRING", {"default": "[]", "multiline": True, "tooltip": "레퍼런스가 없으면 []를 유지합니다. 필요한 경우 모델 reference_schema에 맞게 입력합니다."}),
            "project_id": ("STRING", {"default": "", "tooltip": "프로젝트 작업일 때만 입력합니다."}),
            "run_id": ("STRING", {"default": "generation-001", "tooltip": "중복 차감을 방지하는 실행 구분값입니다. 새 결과가 필요할 때만 변경합니다."}),
            "confirm_credit_charge": ("BOOLEAN", {"default": False, "tooltip": "실제 Credit 차감에 동의할 때만 켭니다."})},
            "hidden": {"unique_id": "UNIQUE_ID"}}
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("job_id", "submission_json")
    FUNCTION = "submit"
    CATEGORY = "DreamAX/5. 생성"
    DESCRIPTION = "이미지 또는 영상 생성 작업을 요청합니다. 실행 시 실제 Credit이 차감되므로 확인 옵션은 기본적으로 꺼져 있습니다."
    OUTPUT_NODE = True

    def submit(self, connection, model_id, prompt, params_json, references_json,
               project_id, run_id, confirm_credit_charge, unique_id=None):
        if not confirm_credit_charge:
            raise DreamAXError("생성 전 과금 동의가 필요합니다. 생성 노드의 ‘Credit 차감 후 생성’을 켜거나 실행 시 확인 팝업에 동의하세요. 이 요청의 생성 API는 호출하지 않았습니다.")
        if not model_id.strip() or not run_id.strip():
            raise DreamAXError("model_id와 run_id를 입력하세요.")
        body = {"model_id": model_id.strip(), "prompt": prompt,
                "params": parse(params_json, dict, "params"),
                "references": parse(references_json, list, "references")}
        if project_id.strip():
            body["project_id"] = project_id.strip()
        # Stable across restart/retry. New run_id means a new paid generation.
        identity = json.dumps([connection.base, hashlib.sha256(connection.key.encode()).hexdigest(),
                               run_id, body], sort_keys=True, ensure_ascii=False)
        body["idempotency_key"] = "comfyui-" + hashlib.sha256(identity.encode()).hexdigest()
        import folder_paths
        receipt = Path(folder_paths.get_output_directory()) / "dreamax" / "receipts"
        receipt_file = receipt / (body["idempotency_key"] + ".json")
        notify = progress_reporter(unique_id)
        known_job = None
        try:
            previous = json.loads(receipt_file.read_text(encoding="utf-8"))
            if isinstance(previous, dict) and isinstance(previous.get("job_id"), str):
                known_job = previous["job_id"].strip() or None
        except (OSError, ValueError):
            pass
        if known_job:
            notify("reuse", "같은 입력·결과 번호의 기존 작업을 조회합니다. 새 생성 요청을 보내지 않습니다.", known_job)
            result = connection.job(known_job)
        else:
            notify("submitting", "생성 요청 중입니다. 연결이 끊겨도 결과 번호를 바꾸지 말고 확인하세요.")
            result = connection.request("POST", "/api/generate/jobs", json=body)
        result = dict(result, comfyui_reused=bool(known_job))
        job_id = result["job_id"]
        notify("reuse" if known_job else "accepted", "기존 작업 조회 완료" if known_job else "요청 접수 완료. 작업 번호로 복구할 수 있습니다.", job_id)
        try:
            receipt.mkdir(parents=True, exist_ok=True)
            # Only a minimal recovery receipt: no credential or prompt.
            receipt_file.write_text(encode({
                "job_id": job_id, "run_id": run_id, "idempotency_key": body["idempotency_key"]}), encoding="utf-8")
        except OSError:
            # Submission already succeeded: never hide the paid job or retry it.
            result = dict(result, comfyui_warning="영수증 저장 실패. 반환된 job_id를 따로 기록하세요.")
        output = encode(result)
        return {"ui": {"text": [output], "dreamax_job_id": [job_id]}, "result": (job_id, output)}


class Wait:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "job_id": ("STRING", {"default": "", "forceInput": False, "tooltip": "생성 요청에서 받은 Job ID입니다. 기존 작업을 이어서 조회할 때 직접 입력할 수도 있습니다."}),
            "timeout_seconds": ("INT", {"default": 1800, "min": 1, "max": 7200, "tooltip": "ComfyUI에서 결과를 기다릴 최대 시간입니다. 초과되어도 서버 작업은 취소되지 않습니다."}),
            "poll_seconds": ("INT", {"default": 5, "min": 2, "max": 60, "tooltip": "작업 상태를 다시 확인하는 간격입니다."})},
            "hidden": {"unique_id": "UNIQUE_ID"}}
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("job_json",)
    FUNCTION = "wait"
    CATEGORY = "DreamAX/6. 결과"
    DESCRIPTION = "작업이 완료·부분성공·실패·취소 상태가 될 때까지 안전한 간격으로 조회합니다."
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def wait(self, connection, job_id, timeout_seconds, poll_seconds, unique_id=None):
        if not job_id.strip():
            raise DreamAXError("job_id를 입력하세요.")
        notify = progress_reporter(unique_id)
        def progress(job):
            state = job.get("status")
            messages = {"pending": "서버 대기열에서 기다리는 중", "processing": "생성 처리 중", "completed": "생성 완료",
                        "partial": "일부 결과 생성 완료", "failed": "생성 실패. 오류 사유를 확인하세요.", "cancelled": "작업 취소됨",
                        "rate_limited": "조회 한도 대기 중. 서버 작업은 계속 진행됩니다."}
            notify(state, messages.get(state, "작업 상태 확인 중"), job_id.strip())
        result = connection.wait(job_id.strip(), timeout_seconds, poll_seconds, interrupted, progress=progress)
        output = encode(result)
        return {"ui": {"text": [output], "dreamax_job_id": [job_id.strip()]}, "result": (output,)}


class Download:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"connection": ("DREAMAX_CONNECTION",),
            "job_json": ("STRING", {"multiline": True, "default": "{}", "tooltip": "Job 조회 / 대기 노드의 결과를 연결합니다."}),
            "media_index": ("INT", {"default": 0, "min": 0, "max": 999, "tooltip": "여러 결과 중 다운로드할 순서입니다. 첫 번째 결과는 0입니다."})},
            "hidden": {"unique_id": "UNIQUE_ID"}}
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("local_file_path",)
    FUNCTION = "download"
    CATEGORY = "DreamAX/6. 결과"
    DESCRIPTION = "선택한 생성 결과를 ComfyUI output/dreamax 폴더로 안전하게 다운로드합니다."
    OUTPUT_NODE = True

    def download(self, connection, job_json, media_index, unique_id=None):
        job = parse(job_json, dict, "job")
        if job.get("status") == "cancelled":
            return cancelled_result(job, 1)
        media = job.get("media") or []
        if (not isinstance(media, list) or not isinstance(media_index, int) or isinstance(media_index, bool)
                or media_index < 0 or media_index >= len(media) or not isinstance(media[media_index], dict)
                or not media[media_index].get("file_path")):
            if job.get("status") in {"pending", "processing"}:
                raise DreamAXError("아직 생성이 완료되지 않았습니다. 09번 대기/복구 또는 12번 상태 조회 템플릿으로 확인하세요. 새 생성은 필요하지 않습니다.")
            raise DreamAXError(f"선택한 결과를 다운로드할 수 없습니다. 결과 순서: {media_index} (0이 첫 번째)\n"
                               f"작업 번호: {job.get('job_id', '조회 결과 확인')} / 상태: {job.get('status', '미확인')}\n"
                               "12번 상태 조회로 실패/승인 상태를 확인하거나 다른 결과 순서를 선택하세요. 생성 템플릿 재실행은 새 과금이 될 수 있습니다.")
        item = media[media_index]
        url = item["file_path"]
        suffix = Path(urlsplit(url).path).suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".mov", ".m4v", ".mkv", ".wav", ".mp3", ".flac", ".ogg"):
            suffix = {"image": ".png", "video": ".mp4", "audio": ".wav"}.get(item.get("media_type", job.get("media_type")), ".bin")
        import folder_paths
        # URL/job identifiers cannot escape the output directory.
        name = hashlib.sha256((str(job.get("job_id")) + str(item.get("media_id") or media_index)).encode()).hexdigest()[:24]
        target = Path(folder_paths.get_output_directory()) / "dreamax" / (name + suffix)
        notify = progress_reporter(unique_id)
        notify("downloading", f"결과 {media_index + 1}/{len(media)} 다운로드 중", job.get("job_id", ""))
        result = connection.download(url, target)
        notify("downloaded", "결과 다운로드 완료", job.get("job_id", ""))
        return {"ui": {"text": [result]}, "result": (result,)}


class Image:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"local_file_path": ("STRING", {"default": "", "tooltip": "결과 다운로드 노드의 파일 경로를 연결합니다."})}}
    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "load"
    CATEGORY = "DreamAX/6. 결과"
    DESCRIPTION = "다운로드한 이미지 파일을 ComfyUI IMAGE로 변환합니다."

    def load(self, local_file_path):
        if not isinstance(local_file_path, str) or not Path(local_file_path).expanduser().is_file():
            raise DreamAXError("이미지 파일을 찾을 수 없습니다. 다운로드 노드 연결과 저장 위치를 확인하세요. 생성 완료 작업은 복구 템플릿으로 다시 다운로드할 수 있습니다.")
        import numpy as np
        import torch
        from PIL import Image as PILImage, ImageOps
        try:
            with PILImage.open(local_file_path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                return (torch.from_numpy(np.array(image).astype(np.float32) / 255.0).unsqueeze(0),)
        except OSError:
            raise DreamAXError("다운로드한 파일을 이미지로 읽을 수 없습니다. 영상 결과에 이미지 템플릿을 쓰지 않았는지 확인하고, 파일이 손상됐다면 이미지 복구 템플릿으로 다시 다운로드하세요.") from None


class Video:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"local_file_path": ("STRING", {"default": "", "tooltip": "결과 다운로드 노드의 영상 파일 경로를 연결합니다."})}}
    RETURN_TYPES = ("VIDEO", "STRING")
    RETURN_NAMES = ("video", "local_file_path")
    FUNCTION = "load"
    CATEGORY = "DreamAX/6. 결과"
    DESCRIPTION = "다운로드한 영상 파일을 ComfyUI VIDEO로 변환하여 기본 Save Video 노드에 연결합니다."

    @classmethod
    def IS_CHANGED(cls, local_file_path):
        path = Path(local_file_path).expanduser()
        if not path.is_file():
            return "missing"
        stat = path.stat()
        return f"{path.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"

    def load(self, local_file_path):
        path = Path(local_file_path).expanduser()
        if not path.is_file():
            raise DreamAXError("다운로드된 영상 파일을 찾을 수 없습니다.")
        if path.suffix.lower() not in (".mp4", ".webm", ".mov", ".m4v", ".mkv"):
            raise DreamAXError("ComfyUI VIDEO로 불러올 수 있는 영상 파일이 아닙니다.")
        try:
            from comfy_api.latest import InputImpl
        except (ImportError, AttributeError) as error:
            raise DreamAXError(
                "VIDEO 타입을 지원하는 최신 ComfyUI가 필요합니다. ComfyUI를 업데이트한 후 다시 실행하세요."
            ) from error
        resolved = str(path.resolve())
        return (InputImpl.VideoFromFile(resolved), resolved)


class QuickImage:
    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Re-run the local GET/recovery path rather than showing a stale Comfy cache.
        # Submit uses receipts/idempotency to avoid a second paid generation.
        return float("nan")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "selected_model": ("DREAMAX_MODEL", {"tooltip": "이미지 모델 선택 노드와 연결합니다."}),
            "prompt": ("STRING", {"default": "A cinematic landscape at sunrise", "multiline": True, "tooltip": "생성할 이미지를 설명합니다."}),
            "params_json": ("STRING", {"default": "{}", "forceInput": True, "tooltip": "생성 옵션 노드와 연결합니다."}),
            "run_id": ("STRING", {"default": "image-001", "tooltip": "재시도 시 유지하고, 완전히 새로운 결과를 만들 때 변경합니다."}),
            "confirm_credit_charge": ("BOOLEAN", {"default": False, "tooltip": "실제 Credit 차감에 동의할 때만 켭니다."})},
            "optional": {"references": ("DREAMAX_REFERENCES",)}, "hidden": {"unique_id": "UNIQUE_ID"}}
    RETURN_TYPES = ("IMAGE", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("image", "job_id", "result_summary", "local_file_path")
    FUNCTION = "generate"
    CATEGORY = "DreamAX/7. 간편 생성"
    DESCRIPTION = "모델 선택부터 이미지 다운로드·표시까지 한 노드에서 처리하는 기본 고객용 노드입니다."
    OUTPUT_NODE = True

    def generate(self, connection, selected_model, prompt, params_json,
                 run_id, confirm_credit_charge, references=None, unique_id=None):
        if selected_model.get("media_type", "image") != "image":
            raise DreamAXError("이미지 생성에는 이미지 모델 선택 노드를 연결하세요.")
        references = validate_references(selected_model, references)
        params_json = prepare_params(selected_model, params_json, references)
        submission = Submit().submit(connection, model_id(selected_model), prompt, params_json,
                                     encode(references), selected_model.get("_dreamax_project_id", ""), run_id, confirm_credit_charge, unique_id=unique_id)
        job_id = submission["result"][0]
        job_json = Wait().wait(connection, job_id, 1800, 5, unique_id=unique_id)["result"][0]
        if parse(job_json, dict, "job").get("status") == "cancelled":
            return cancelled_result(dict(parse(job_json, dict, "job"), job_id=job_id), 4)
        path = Download().download(connection, job_json, first_downloadable(job_json), unique_id=unique_id)["result"][0]
        image = Image().load(path)[0]
        info = parse(submission["result"][1], dict, "submission")
        job = parse(job_json, dict, "job")
        if info.get("comfyui_warning"):
            job["comfyui_warning"] = info["comfyui_warning"]
        summary = generation_summary(job, job_id, path, "image", info.get("comfyui_reused", False))
        progress_reporter(unique_id)("complete", "이미지 미리보기 준비 완료", job_id)
        ui = dict(local_preview_ui(path, "image"), text=[summary], dreamax_job_id=[job_id])
        return {"ui": ui, "result": (image, job_id, summary, path)}


class QuickVideo:
    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "connection": ("DREAMAX_CONNECTION",),
            "selected_model": ("DREAMAX_MODEL", {"tooltip": "영상 모델 선택 노드와 연결합니다."}),
            "prompt": ("STRING", {"default": "A cinematic ocean wave at sunset, smooth camera movement", "multiline": True, "tooltip": "생성할 영상을 설명합니다."}),
            "params_json": ("STRING", {"default": "{}", "forceInput": True, "tooltip": "생성 옵션 노드와 연결합니다."}),
            "run_id": ("STRING", {"default": "video-001", "tooltip": "재시도 시 유지하고, 완전히 새로운 결과를 만들 때 변경합니다."}),
            "confirm_credit_charge": ("BOOLEAN", {"default": False, "tooltip": "실제 Credit 차감에 동의할 때만 켭니다."})},
            "optional": {"references": ("DREAMAX_REFERENCES",)}, "hidden": {"unique_id": "UNIQUE_ID"}}
    RETURN_TYPES = ("VIDEO", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("video", "job_id", "result_summary", "local_file_path")
    FUNCTION = "generate"
    CATEGORY = "DreamAX/7. 간편 생성"
    DESCRIPTION = "모델 선택부터 영상 다운로드·Save Video 연결까지 한 노드에서 처리하는 기본 고객용 노드입니다."
    OUTPUT_NODE = True

    def generate(self, connection, selected_model, prompt, params_json,
                 run_id, confirm_credit_charge, references=None, unique_id=None):
        if selected_model.get("media_type", "video") != "video":
            raise DreamAXError("영상 생성에는 영상 모델 선택 노드를 연결하세요.")
        references = validate_references(selected_model, references)
        params_json = prepare_params(selected_model, params_json, references)
        submission = Submit().submit(connection, model_id(selected_model), prompt, params_json,
                                     encode(references), selected_model.get("_dreamax_project_id", ""), run_id, confirm_credit_charge, unique_id=unique_id)
        job_id = submission["result"][0]
        job_json = Wait().wait(connection, job_id, 3600, 5, unique_id=unique_id)["result"][0]
        if parse(job_json, dict, "job").get("status") == "cancelled":
            return cancelled_result(dict(parse(job_json, dict, "job"), job_id=job_id), 4)
        path = Download().download(connection, job_json, first_downloadable(job_json), unique_id=unique_id)["result"][0]
        video = Video().load(path)[0]
        info = parse(submission["result"][1], dict, "submission")
        job = parse(job_json, dict, "job")
        if info.get("comfyui_warning"):
            job["comfyui_warning"] = info["comfyui_warning"]
        summary = generation_summary(job, job_id, path, "video", info.get("comfyui_reused", False))
        progress_reporter(unique_id)("complete", "영상 미리보기·저장 준비 완료", job_id)
        ui = dict(local_preview_ui(path, "video"), text=[summary], dreamax_job_id=[job_id])
        return {"ui": ui, "result": (video, job_id, summary, path)}


class JobStatus:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"connection": ("DREAMAX_CONNECTION",),
                             "job_id": ("STRING", {"default": ""})}}
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("job_json",)
    FUNCTION = "inspect"
    CATEGORY = "DreamAX/6. 결과"
    OUTPUT_NODE = True
    DESCRIPTION = "작업 상태·취소 가능 여부·환불 상태를 한 번 조회합니다. 생성 요청을 보내지 않습니다."

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def inspect(self, connection, job_id):
        if not job_id.strip():
            raise DreamAXError("조회할 작업 번호를 입력하세요.")
        result = encode(connection.job(job_id.strip()))
        return {"ui": {"text": [result]}, "result": (result,)}


class CancelJob(JobStatus):
    @classmethod
    def INPUT_TYPES(cls):
        fields = super().INPUT_TYPES()
        fields["required"]["confirm_cancel"] = ("BOOLEAN", {"default": False,
            "tooltip": "취소 요청은 환불 확정을 뜻하지 않습니다. 작업 상태를 다시 확인하세요."})
        return fields
    FUNCTION = "cancel"
    CATEGORY = "DreamAX/5. 생성"
    DESCRIPTION = "명시적으로 선택한 서버 작업을 취소합니다. ComfyUI 실행 중지와는 별도입니다."

    def cancel(self, connection, job_id, confirm_cancel):
        if not confirm_cancel or not isinstance(job_id, str) or not job_id.strip():
            raise DreamAXError("작업 번호를 확인하고 취소 동의를 켜세요. 서버 요청은 보내지 않았습니다.")
        current = connection.job(job_id.strip())
        if isinstance(current, dict) and current.get("status") in {"completed", "partial", "failed", "cancelled"}:
            result = encode(dict(current, job_id=job_id.strip(), comfyui_cancel_sent=False,
                                 comfyui_warning="이미 종료된 작업이므로 취소 요청은 보내지 않았습니다. 환불 여부는 조회 결과를 확인하세요."))
        else:
            reply = connection.cancel(job_id.strip())
            result = encode(dict(reply, job_id=reply.get("job_id") or job_id.strip(), comfyui_cancel_sent=True))
        return {"ui": {"text": [result]}, "result": (result,)}


class DraftEstimate(JobStatus):
    RETURN_TYPES = ("FLOAT", "STRING")
    RETURN_NAMES = ("estimated_credit", "estimate_summary")
    FUNCTION = "estimate"
    DESCRIPTION = "완료된 Draft를 1080p로 확정할 때의 별도 Credit을 조회합니다. 과금 요청은 하지 않습니다."

    def estimate(self, connection, job_id):
        if not job_id.strip():
            raise DreamAXError("완료된 Draft 작업 번호를 입력하세요.")
        result = connection.draft_estimate(job_id.strip())
        return {"ui": {"text": [encode(result)]},
                "result": (estimated_credit(result), encode(result))}


class FinalizeDraft(JobStatus):
    @classmethod
    def INPUT_TYPES(cls):
        fields = super().INPUT_TYPES()
        fields["required"].update({
            "max_credit": ("FLOAT", {"default": 0, "min": 0, "max": 1000000,
                "tooltip": "먼저 예상 비용을 조회한 뒤 허용할 최대 Credit을 입력하세요. 0은 실행하지 않습니다."}),
            "confirm_credit_charge": ("BOOLEAN", {"default": False,
                "tooltip": "480p와 차액 정산이 아닌 별도의 1080p 생성 요금에 동의합니다."})})
        return fields
    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("job_id", "submission_json")
    FUNCTION = "finalize"
    CATEGORY = "DreamAX/5. 생성"
    DESCRIPTION = "Draft를 같은 내용의 1080p 새 작업으로 생성합니다. 요청 본문과 자동 재시도는 없습니다."

    def finalize(self, connection, job_id, max_credit, confirm_credit_charge):
        if (not isinstance(job_id, str) or not job_id.strip() or not confirm_credit_charge
                or not isinstance(max_credit, (int, float)) or isinstance(max_credit, bool)
                or not math.isfinite(max_credit) or max_credit <= 0):
            raise DreamAXError("Draft 작업 번호·허용 최대 Credit을 지정하고 별도 과금 동의를 켜세요.")
        estimate = connection.draft_estimate(job_id.strip())
        if estimated_credit(estimate) > max_credit:
            raise DreamAXError(f"예상 Credit {estimate['estimated_credit']}이 허용 한도를 초과했습니다. 생성하지 않았습니다.")
        result = connection.finalize(job_id.strip())
        import folder_paths
        try:
            receipt = Path(folder_paths.get_output_directory()) / "dreamax" / "receipts"
            receipt.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha256((connection.base + job_id.strip()).encode()).hexdigest()
            (receipt / ("finalize-" + name + ".json")).write_text(encode({
                "job_id": result["job_id"], "draft_source_job_id": job_id.strip()}), encoding="utf-8")
        except OSError:
            result = dict(result, comfyui_warning="영수증 저장 실패. 반환된 새 작업 번호를 기록하세요.")
        return {"ui": {"text": [encode(result)]}, "result": (result["job_id"], encode(result))}


NODE_CLASS_MAPPINGS = {
    "DreamAXConnection": Connection, "DreamAXModels": Models,
    "DreamAXImageModelSelect": ImageModelSelect, "DreamAXImageEditModelSelect": ImageEditModelSelect,
    "DreamAXVideoModelSelect": VideoModelSelect, "DreamAXVideoReferenceModelSelect": VideoReferenceModelSelect,
    "DreamAXVideoFrameModelSelect": VideoFrameModelSelect,
    "DreamAXVideoEditModelSelect": VideoEditModelSelect,
    "DreamAXVideoAudioModelSelect": VideoAudioModelSelect,
    "DreamAXModelOptions": ModelOptions,
    "DreamAXUploadReference": Upload, "DreamAXImageReference": ImageReference,
    "DreamAXVideoReference": VideoReference, "DreamAXAudioReference": AudioReference,
    "DreamAXSubmitJob": Submit,
    "DreamAXWaitJob": Wait, "DreamAXDownloadMedia": Download, "DreamAXLoadImage": Image,
    "DreamAXLoadVideo": Video, "DreamAXQuickImage": QuickImage, "DreamAXQuickVideo": QuickVideo,
    "DreamAXJobStatus": JobStatus, "DreamAXCancelJob": CancelJob,
    "DreamAXDraftEstimate": DraftEstimate, "DreamAXFinalizeDraft": FinalizeDraft}
NODE_DISPLAY_NAME_MAPPINGS = {
    "DreamAXConnection": "DreamAX ① 연결 설정", "DreamAXModels": "DreamAX 모델 응답 확인 (고급)",
    "DreamAXImageModelSelect": "DreamAX ② 이미지 모델 선택",
    "DreamAXImageEditModelSelect": "DreamAX ② 이미지 편집 모델 선택",
    "DreamAXVideoModelSelect": "DreamAX ② 영상 모델 선택",
    "DreamAXVideoReferenceModelSelect": "DreamAX ② 레퍼런스 영상 모델 선택",
    "DreamAXVideoFrameModelSelect": "DreamAX ② 프레임 영상 모델 선택",
    "DreamAXVideoEditModelSelect": "DreamAX ② 영상 편집 모델 선택",
    "DreamAXVideoAudioModelSelect": "DreamAX ② 오디오 참조 영상 모델 선택",
    "DreamAXModelOptions": "DreamAX ③ 모델별 생성 옵션",
    "DreamAXUploadReference": "DreamAX 레퍼런스 파일 업로드 (고급)",
    "DreamAXImageReference": "DreamAX ④ 이미지 레퍼런스 등록",
    "DreamAXVideoReference": "DreamAX ④ 영상 레퍼런스 등록",
    "DreamAXAudioReference": "DreamAX ④ 오디오 레퍼런스 등록",
    "DreamAXSubmitJob": "DreamAX ⑤ 생성 요청 (Credit 차감)",
    "DreamAXWaitJob": "DreamAX ⑤ 완료까지 대기", "DreamAXDownloadMedia": "DreamAX ⑥ 결과 다운로드",
    "DreamAXLoadImage": "DreamAX ⑦ 이미지 표시", "DreamAXLoadVideo": "DreamAX ⑦ 영상 표시·저장",
    "DreamAXQuickImage": "DreamAX ⑤ 이미지 생성·편집", "DreamAXQuickVideo": "DreamAX ⑤ 영상 생성·편집",
    "DreamAXJobStatus": "DreamAX 작업 상태 확인",
    "DreamAXCancelJob": "DreamAX 작업 취소 (명시적 동의)",
    "DreamAXDraftEstimate": "DreamAX Draft → 1080p 비용 확인",
    "DreamAXFinalizeDraft": "DreamAX Draft → 1080p 생성 (별도 과금)"}
