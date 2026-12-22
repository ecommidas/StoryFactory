"""Client adapter for an optional, separately installed TTS-Story service."""
from __future__ import annotations

import ipaddress
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import requests


class AudioProductionError(RuntimeError):
    pass


def validate_tts_url(value: str) -> str:
    raw = (value or "").strip().rstrip("/")
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("TTS-Story URL phải là HTTP(S) URL hợp lệ.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Không đặt thông tin đăng nhập, query hoặc fragment trong TTS-Story URL.")
    host = parsed.hostname.lower()
    loopback = host == "localhost"
    try:
        loopback = loopback or ipaddress.ip_address(host).is_loopback
    except ValueError:
        pass
    if parsed.scheme == "http" and not loopback:
        raise ValueError("Kết nối TTS-Story ngoài máy này phải dùng HTTPS.")
    return raw


class TTSStoryClient:
    def __init__(self, base_url="http://127.0.0.1:5000", api_key="", timeout=30):
        self.base_url = validate_tts_url(base_url)
        self.timeout = max(1, int(timeout))
        self.session = requests.Session()
        if api_key and api_key.strip():
            self.session.headers["X-TTS-Story-API-Key"] = api_key.strip()

    def _request(self, method, path, **kwargs):
        if not path.startswith("/api/"):
            raise ValueError("TTS-Story API path không hợp lệ.")
        try:
            response = self.session.request(
                method, self.base_url + path, timeout=self.timeout,
                allow_redirects=False, **kwargs)
            if 300 <= response.status_code < 400:
                raise AudioProductionError("TTS-Story API redirect bị chặn để bảo vệ API key.")
            response.raise_for_status()
        except requests.RequestException as exc:
            response_text = ""
            if getattr(exc, "response", None) is not None:
                response_text = (exc.response.text or "")[:500]
            raise AudioProductionError(
                f"TTS-Story không thể xử lý yêu cầu ({type(exc).__name__}). {response_text}"
            ) from exc
        return response

    def status(self):
        data = self._request("GET", "/api/system/status").json()
        if not isinstance(data, dict):
            raise AudioProductionError("TTS-Story status trả về dữ liệu không hợp lệ.")
        return data

    def engines(self):
        data = self._request("GET", "/api/engines/status").json()
        return data

    def voices(self):
        return self._request("GET", "/api/voices").json()

    def analyze(self, text, engine_id):
        if not text or not text.strip():
            raise ValueError("Chưa có nội dung để tạo audio.")
        return self._request("POST", "/api/analyze",
                             json={"text": text, "tts_engine": engine_id}).json()

    def generate(self, text, engine_id, voice_assignments, *,
                 output_format="mp3", split_by_chapter=True, generate_full_story=True):
        if not text or not text.strip():
            raise ValueError("Chưa có nội dung để tạo audio.")
        if output_format not in {"mp3", "wav", "ogg"}:
            raise ValueError("Định dạng audio không được hỗ trợ.")
        if not isinstance(voice_assignments, dict) or not voice_assignments:
            raise ValueError("Cần ít nhất một voice assignment.")
        payload = {
            "text": text,
            "tts_engine": engine_id,
            "voice_assignments": voice_assignments,
            "output_format": output_format,
            "split_by_chapter": bool(split_by_chapter),
            "generate_full_story": bool(generate_full_story),
        }
        data = self._request("POST", "/api/generate", json=payload).json()
        if not isinstance(data, dict) or not data.get("job_id"):
            raise AudioProductionError("TTS-Story không trả về job_id; không tự gửi lại để tránh tạo job trùng.")
        return data

    def job_details(self, job_id):
        safe_id = _safe_job_id(job_id)
        data = self._request("GET", f"/api/jobs/{safe_id}/details",
                             params={"include_text": "0"}).json()
        if not isinstance(data, dict):
            raise AudioProductionError("Job status trả về dữ liệu không hợp lệ.")
        return data.get("job", data)

    def download(self, job_id, destination):
        safe_id = _safe_job_id(job_id)
        response = self._request("GET", f"/api/download/{safe_id}", stream=True)
        content_type = str(getattr(response, "headers", {}).get("Content-Type", "")).lower()
        if content_type and not (content_type.startswith("audio/") or "application/octet-stream" in content_type):
            response.close()
            raise AudioProductionError("TTS-Story download không trả về dữ liệu audio.")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".download-tmp")
        try:
            with temporary.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
            if temporary.stat().st_size == 0:
                raise AudioProductionError("TTS-Story trả về file audio rỗng.")
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            response.close()
        return destination

    def download_chapters_zip(self, job_id, destination):
        safe_id = _safe_job_id(job_id)
        return self._download_binary(
            f"/api/download/{safe_id}/zip", destination,
            allowed_types=("application/zip", "application/octet-stream"))

    def download_m4b(self, job_id, destination):
        safe_id = _safe_job_id(job_id)
        return self._download_binary(
            f"/api/download/{safe_id}/m4b", destination,
            allowed_types=("audio/mp4", "audio/x-m4b", "application/octet-stream"))

    def _download_binary(self, path, destination, allowed_types):
        response = self._request("GET", path, stream=True)
        content_type = str(getattr(response, "headers", {}).get("Content-Type", "")).lower()
        if content_type and not any(content_type.startswith(item) for item in allowed_types):
            response.close()
            raise AudioProductionError("TTS-Story download trả về định dạng file không hợp lệ.")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".download-tmp")
        try:
            with temporary.open("wb") as handle:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        handle.write(chunk)
            if temporary.stat().st_size == 0:
                raise AudioProductionError("TTS-Story trả về file rỗng.")
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            response.close()
        return destination

    def library_chunks(self, job_id):
        safe_id = _safe_job_id(job_id)
        data = self._request("GET", f"/api/library/{safe_id}/chunks").json()
        if not isinstance(data, dict) or data.get("success") is False:
            raise AudioProductionError("Không đọc được danh sách chunk từ TTS-Story.")
        return data

    def restore_library_review(self, job_id):
        safe_id = _safe_job_id(job_id)
        data = self._request("POST", f"/api/library/{safe_id}/restore-review", json={}).json()
        if not isinstance(data, dict) or data.get("success") is False:
            raise AudioProductionError(str((data or {}).get("error", "Không mở được chế độ review.")))
        return data

    def review_chunks(self, job_id):
        safe_id = _safe_job_id(job_id)
        data = self._request("GET", f"/api/jobs/{safe_id}/chunks").json()
        if not isinstance(data, dict) or data.get("success") is False:
            raise AudioProductionError(str((data or {}).get("error", "Không đọc được chunk review.")))
        return data

    def regenerate_chunk(self, job_id, chunk_id, text, *, delivery_instruction=None):
        safe_id = _safe_job_id(job_id)
        chunk_id = str(chunk_id or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,160}", chunk_id):
            raise ValueError("Chunk ID không hợp lệ.")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Nội dung chunk không được để trống.")
        payload = {"chunk_id": chunk_id, "text": text.strip()}
        if delivery_instruction is not None:
            if not isinstance(delivery_instruction, str):
                raise ValueError("Voice direction phải là văn bản.")
            payload["delivery_instruction"] = delivery_instruction.strip()
        data = self._request("POST", f"/api/jobs/{safe_id}/review/regen", json=payload).json()
        if not isinstance(data, dict) or data.get("success") is not True:
            raise AudioProductionError(str((data or {}).get("error", "Không gửi được yêu cầu tạo lại chunk.")))
        return data

    def rebuild_chapter(self, job_id, chapter_index):
        safe_id = _safe_job_id(job_id)
        if isinstance(chapter_index, bool) or not isinstance(chapter_index, int) or chapter_index < 0:
            raise ValueError("Chapter index không hợp lệ.")
        data = self._request(
            "POST", f"/api/library/{safe_id}/rebuild/chapter",
            json={"chapter_index": chapter_index}).json()
        if not isinstance(data, dict) or data.get("success") is not True:
            raise AudioProductionError(str((data or {}).get("error", "Không rebuild được chapter.")))
        return data

    def rebuild_full_story(self, job_id):
        safe_id = _safe_job_id(job_id)
        data = self._request("POST", f"/api/library/{safe_id}/rebuild/full-story", json={}).json()
        if not isinstance(data, dict) or data.get("success") is not True:
            raise AudioProductionError(str((data or {}).get("error", "Không rebuild được Full Story.")))
        return data

    def _static_audio_path(self, file_url, job_id):
        safe_id = _safe_job_id(job_id)
        value = str(file_url or "")
        parsed = urlsplit(value)
        decoded_path = unquote(parsed.path)
        prefix = f"/static/audio/{safe_id}/"
        if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
                or not decoded_path.startswith(prefix) or "\\\\" in decoded_path
                or any(part in {".", ".."} for part in decoded_path.split("/"))):
            raise ValueError("Đường dẫn audio TTS-Story không hợp lệ.")
        return decoded_path

    def fetch_chunk_audio(self, job_id, file_url):
        path = self._static_audio_path(file_url, job_id)
        response = self._request_static(path, stream=False)
        content_type = str(response.headers.get("Content-Type", "")).lower()
        if content_type and not content_type.startswith("audio/"):
            response.close()
            raise AudioProductionError("TTS-Story chunk preview không phải file audio.")
        try:
            content = response.content
            if not content:
                raise AudioProductionError("TTS-Story chunk audio rỗng.")
            return content
        finally:
            response.close()

    def download_static_audio(self, job_id, file_url, destination):
        path = self._static_audio_path(file_url, job_id)
        response = self._request_static(path, stream=True)
        content_type = str(response.headers.get("Content-Type", "")).lower()
        if content_type and not content_type.startswith("audio/"):
            response.close()
            raise AudioProductionError("TTS-Story output không phải file audio.")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".download-tmp")
        try:
            with temporary.open("wb") as handle:
                for block in response.iter_content(chunk_size=1024 * 1024):
                    if block:
                        handle.write(block)
            if temporary.stat().st_size == 0:
                raise AudioProductionError("TTS-Story output audio rỗng.")
            os.replace(temporary, destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            response.close()
        return destination

    def _request_static(self, path, *, stream=False):
        if not path.startswith("/static/audio/") or ".." in path.split("/"):
            raise ValueError("TTS-Story asset path không hợp lệ.")
        try:
            response = self.session.request(
                "GET", self.base_url + path, timeout=self.timeout,
                allow_redirects=False, stream=stream)
            if 300 <= response.status_code < 400:
                raise AudioProductionError("TTS-Story asset redirect bị chặn để bảo vệ API key.")
            response.raise_for_status()
            return response
        except requests.RequestException as exc:
            raise AudioProductionError(
                f"Không tải được audio asset từ TTS-Story ({type(exc).__name__})."
            ) from exc

    def request_m4b(self, job_id):
        safe_id = _safe_job_id(job_id)
        return self._request("POST", f"/api/download/{safe_id}/m4b").json()

    def m4b_progress(self, job_id):
        safe_id = _safe_job_id(job_id)
        return self._request("GET", f"/api/download/{safe_id}/m4b/progress").json()


def _safe_job_id(value):
    result = str(value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", result):
        raise ValueError("TTS-Story job ID không hợp lệ.")
    return result


def format_manuscript(chapters, title=""):
    """Create a speaker-tag-ready manuscript with explicit chapter boundaries."""
    parts = []
    if title.strip():
        parts.append(title.strip())
    for chapter in chapters:
        content = str(chapter.get("content", "")).strip()
        if not content:
            continue
        number = int(chapter.get("chapter_number", chapter.get("number", 0)) or 0)
        chapter_title = str(chapter.get("title", "")).strip()
        heading = f"Chapter {number}: {chapter_title}".strip(": ") if number else chapter_title
        if heading:
            parts.append(heading)
        parts.append(content)
    return "\n\n".join(parts).strip()
