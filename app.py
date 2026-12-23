import hashlib
import json
import time
from pathlib import Path
import streamlit as st
from storyfactory.backup import create_backup, restore_backup
from storyfactory.source_intake import inspect_source_file, create_url_reference
from storyfactory.media_storage import store_audio_file, resolve_media_path, delete_media_file
from storyfactory.transcription import FasterWhisperAdapter, OpenAIWhisperAdapter
from storyfactory.audio_production import TTSStoryClient, format_manuscript
from storyfactory.audio_quality import build_quality_report
from storyfactory.secrets import get_secret, set_secret, delete_secret

from storyfactory.core import (
    create_project, create_story, get_project, get_story, list_chapters, list_projects,
    list_stories, load_api_key, load_style, save_api_key, save_chapter,
    update_story_analysis, update_story_outline, update_story_source,
    save_benchmark_run, list_benchmark_runs, list_benchmark_attempts, list_generation_records,
    add_source_document, list_source_documents, get_source_document,
    update_source_document_text, delete_source_document, update_source_rights,
    save_story_blueprint, get_story_blueprint, set_project_ai_model, list_project_model_history,
    create_transcription_record, finish_transcription_record, fail_transcription_record,
    list_transcription_records,
    create_audio_production, update_audio_production, list_audio_productions,
)
from storyfactory.writer import analyze_source, analyze_story_blueprint, create_short_version, generate_outline, summarize_chapter, write_chapter
from storyfactory.providers import PROVIDERS, load_keys, save_keys
from storyfactory.benchmark import run_benchmark
from storyfactory.core import APP_DIR
from storyfactory.integrations import EngineRegistry\nfrom storyfactory.usage_analytics import summarize_usage

st.set_page_config(page_title="Story Factory", page_icon="📚", layout="wide")
st.title("📚 Story Factory")
st.caption("AI Story Production · Tiếng Việt · Global Style Engine v1.0")
style, style_hash = load_style()

with st.sidebar:
    st.header("Backup & Restore")
    backup_dir = APP_DIR / "data" / "backups"
    if st.button("Tạo backup ngay", use_container_width=True):
        try:
            backup_file = create_backup(APP_DIR / "data" / "storyfactory.sqlite3", APP_DIR / "config" / "global_style" / "style_bible.md", backup_dir)
            st.success(f"Đã tạo backup: {backup_file.name}")
            st.session_state["latest_backup_path"] = str(backup_file)
        except Exception as exc:
            st.error(f"Backup thất bại: {exc}")
    latest_backup = st.session_state.get("latest_backup_path")
    if latest_backup and Path(latest_backup).is_file():
        st.download_button("Tải backup ZIP", data=Path(latest_backup).read_bytes(), file_name=Path(latest_backup).name, mime="application/zip", use_container_width=True)
    restore_upload = st.file_uploader("Chọn file backup để khôi phục", type=["zip"], key="restore_backup_upload")
    if restore_upload is not None:
        st.warning("Khôi phục sẽ thay thế dữ liệu dự án hiện tại. Hệ thống tự tạo backup an toàn trước khi thay thế.")
        if st.button("Xác nhận khôi phục", type="secondary", use_container_width=True):
            temp_restore = APP_DIR / "data" / "restore-upload.zip"
            temp_restore.parent.mkdir(parents=True, exist_ok=True)
            temp_restore.write_bytes(restore_upload.getvalue())
            try:
                safety = restore_backup(temp_restore, APP_DIR / "data" / "storyfactory.sqlite3", APP_DIR / "config" / "global_style" / "style_bible.md", backup_dir)
                temp_restore.unlink(missing_ok=True)
                st.success(f"Khôi phục thành công. Backup trạng thái trước khôi phục: {safety.name}")
                st.rerun()
            except Exception as exc:
                temp_restore.unlink(missing_ok=True)
                st.error(f"Không thể khôi phục: {exc}")
    st.divider()
    st.header("AI Provider")
    api_key = st.text_input("Gemini API Key", value=load_api_key(), type="password")
    if st.button("Lưu API Key", use_container_width=True):
        if api_key.strip():
            save_api_key(api_key)
            st.success("Đã lưu cục bộ.")
        else:
            st.warning("Hãy nhập API key.")
    st.caption("Chọn provider và model cho các tác vụ sáng tác bên dưới.")
    st.caption("API key được lưu trong Windows Credential Manager; key cũ được hỗ trợ chuyển đổi.")
    with st.expander("Cấu hình các AI Provider"):
        keys = load_keys()
        if not keys.get("gemini"):
            keys["gemini"] = load_api_key()
        for provider_id, cfg in PROVIDERS.items():
            if provider_id == "ollama":
                st.caption("Ollama Local: cần cài Ollama và tải model; không cần API key.")
                continue
            keys[provider_id] = st.text_input(
                f"{cfg['label']} API Key", value=keys.get(provider_id, ""),
                type="password", key=f"provider_key_{provider_id}")
        if st.button("Lưu cấu hình AI", use_container_width=True):
            save_keys(keys)
            if keys.get("gemini", "").strip():
                save_api_key(keys["gemini"])
            st.success("Đã lưu cấu hình provider cục bộ.")

    writer_provider = st.selectbox(
        "AI Provider cho sáng tác",
        list(PROVIDERS.keys()),
        format_func=lambda provider_id: PROVIDERS[provider_id]["label"],
    )
    writer_model = st.text_input("Model ID sáng tác", value=PROVIDERS[writer_provider]["models"][0], key=f"writer_model_{writer_provider}")
    writer_api_key = keys.get(writer_provider, "")
    writer_ready = writer_provider == "ollama" or bool(writer_api_key.strip())
    st.caption(f"Model đang chọn: {writer_provider} / {writer_model}")

with st.sidebar.expander("Engine Manager · Tình trạng module", expanded=False):
    registry = EngineRegistry(APP_DIR / "engines")
    for engine in registry.all_health():
        label = "Đã cài" if engine["installed"] else "Chưa cài"
        st.markdown(f"**{engine['display_name']}** · {label}")
        st.caption(engine["message"])
        st.caption("Capabilities: " + ", ".join(engine["capabilities"]))
        st.markdown(f"[GitHub source]({registry.ENGINE_SPECS[engine['engine_id']]['repository']})")

writer_tab, source_tab, manuscript_tab, audio_tab, style_tab, benchmark_tab, usage_tab = st.tabs(
    ["✍️ Sáng tác truyện", "📚 Nguồn & phân tích", "🎧 Bản Full / Short",
     "🔊 Audio Production", "Global Style", "🏁 So sánh AI", "📊 AI Usage"]
)

with writer_tab:
    st.subheader("Tạo truyện mới")
    projects = list_projects()
    with st.expander("Tạo dự án", expanded=not projects):
        with st.form("new_project"):
            pname = st.text_input("Tên dự án")
            genre = st.selectbox("Thể loại", ["Trinh thám", "Kinh dị", "Fantasy", "Tình cảm", "Đời sống", "Lịch sử", "Phiêu lưu", "Khác"])
            premise_new = st.text_area("Ý tưởng / premise", height=110)
            submitted = st.form_submit_button("Tạo dự án", type="primary")
        if submitted:
            if not pname.strip():
                st.error("Hãy nhập tên dự án.")
            elif not writer_provider.strip() or not writer_model.strip():
                st.error("Hãy chọn provider và nhập Model ID trước khi tạo dự án.")
            else:
                pid = create_project(pname, genre, premise_new, provider_id=writer_provider, model_id=writer_model)
                st.session_state["active_project_id"] = pid
                st.success("Đã tạo dự án.")
                st.rerun()

    projects = list_projects()
    if projects:
        labels = [f"#{p['id']} · {p['name']} ({p['genre']})" for p in projects]
        active = st.session_state.get("active_project_id")
        index = next((i for i,p in enumerate(projects) if p["id"] == active), 0)
        selected = st.selectbox("Dự án", labels, index=index, key="project_select")
        project_id = projects[labels.index(selected)]["id"]
        project = get_project(project_id)
        st.write(f"**Thể loại:** {project['genre']}")
        st.markdown("#### Cấu hình AI của dự án")
        if project.get("ai_provider_id") and project.get("ai_model_id"):
            st.success(f"Đã khóa: {project['ai_provider_id']} / {project['ai_model_id']}")
            st.caption(f"Khóa/cập nhật lúc: {project.get('ai_model_locked_at') or 'không rõ'}. Mọi tác vụ viết, phân tích, outline và tóm tắt trong dự án dùng cấu hình này.")
            with st.expander("Đổi model cho dự án (cần xác nhận)"):
                change_provider = st.selectbox("Provider mới", list(PROVIDERS.keys()),
                    index=list(PROVIDERS.keys()).index(project["ai_provider_id"])
                    if project["ai_provider_id"] in PROVIDERS else 0, key=f"change_project_provider_{project_id}")
                change_model = st.text_input("Model ID mới", value=project["ai_model_id"],
                    key=f"change_project_model_{project_id}")
                confirm_model_change = st.checkbox(
                    "Tôi xác nhận thay đổi model. Các lượt AI tiếp theo sẽ dùng cấu hình mới; lịch sử cũ được giữ nguyên.",
                    key=f"confirm_project_model_change_{project_id}")
                if st.button("Xác nhận đổi model", disabled=not confirm_model_change,
                             key=f"apply_project_model_change_{project_id}"):
                    try:
                        set_project_ai_model(project_id, change_provider, change_model, allow_change=True)
                        st.success("Đã cập nhật model dự án và lưu lịch sử thay đổi.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không thể đổi model: {exc}")
            model_history = list_project_model_history(project_id)
            if model_history:
                with st.expander("Lịch sử cấu hình model"):
                    st.dataframe([{
                        "Thời điểm": item["changed_at"],
                        "Từ": f"{item['previous_provider_id']} / {item['previous_model_id']}".strip(" /"),
                        "Đến": f"{item['provider_id']} / {item['model_id']}",
                    } for item in model_history], use_container_width=True, hide_index=True)
            project_writer_provider = project["ai_provider_id"]
            project_writer_model = project["ai_model_id"]
            project_writer_api_key = keys.get(project_writer_provider, "")
            project_writer_ready = project_writer_provider == "ollama" or bool(project_writer_api_key.strip())
        else:
            st.warning("Dự án cũ chưa khóa AI model. Hãy chọn và khóa model trước khi tạo bản thảo hoặc gọi AI; hệ thống không tự chọn thay bạn.")
            lock_provider = st.selectbox("Provider cho dự án", list(PROVIDERS.keys()),
                index=list(PROVIDERS.keys()).index(writer_provider), format_func=lambda x: PROVIDERS[x]["label"],
                key=f"lock_project_provider_{project_id}")
            lock_model = st.text_input("Model ID cho dự án",
                value=writer_model if lock_provider == writer_provider else PROVIDERS[lock_provider]["models"][0],
                key=f"lock_project_model_{project_id}")
            if st.button("Khóa provider/model cho dự án", type="primary",
                         disabled=not lock_model.strip(), key=f"lock_project_model_button_{project_id}"):
                try:
                    set_project_ai_model(project_id, lock_provider, lock_model)
                    st.success("Đã khóa model cho dự án.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Không thể khóa model: {exc}")
            project_writer_provider = ""
            project_writer_model = ""
            project_writer_api_key = ""
            project_writer_ready = False
        premise = st.text_area("Mô tả câu chuyện muốn viết", value=project["premise"], height=130, key=f"premise_{project_id}")
        mode_label = st.radio("Chế độ", [
            "Inspired Creation · Sáng tác nguyên bản từ kỹ thuật kể chuyện",
            "Adaptation · Chuyển thể nguồn có quyền sử dụng"
        ])
        mode = "inspired" if mode_label.startswith("Inspired") else "adaptation"
        chapter_count = st.slider("Số chương", 3, 20, 8)
        target_words = st.select_slider("Độ dài mỗi chương (từ)", [600, 900, 1200, 1600, 2000], value=1200)
        rights_ok = True
        if mode == "adaptation":
            rights_ok = st.checkbox("Tôi sở hữu, được cấp phép hoặc đã xác minh tác phẩm thuộc phạm vi công cộng.")
        else:
            st.info("Chỉ học kỹ thuật kể chuyện ở mức khái quát; không sao chép nhân vật, cảnh hay chuỗi sự kiện đặc trưng.")
        if st.button("Tạo bản thảo", type="primary", disabled=not project_writer_ready):
            if not premise.strip():
                st.error("Hãy nhập mô tả truyện.")
            elif not rights_ok:
                st.error("Cần xác nhận quyền chuyển thể.")
            else:
                sid = create_story(project_id, project["name"], mode)
                st.session_state["active_story_id"] = sid
                st.session_state[f"premise_for_{sid}"] = premise
                st.session_state[f"chapters_for_{sid}"] = chapter_count
                st.session_state[f"words_for_{sid}"] = target_words
                st.success("Đã tạo bản thảo. Tiếp tục ở tab Nguồn & phân tích.")
                st.rerun()
    else:
        st.info("Tạo dự án đầu tiên để bắt đầu.")

with source_tab:
    st.subheader("Thư viện nguồn → phân tích → outline")
    stories = list_stories()
    if not stories:
        st.info("Tạo dự án và bản thảo trước. Nguồn sẽ được quản lý theo từng dự án.")
    else:
        labels = [f"#{s['id']} · {s['title']}" for s in stories]
        selected = st.selectbox("Bản thảo đang làm việc", labels, key="source_story")
        story_id = stories[labels.index(selected)]["id"]
        story = get_story(story_id)
        project = get_project(story["project_id"])
        project_style = project.get("style_snapshot") or style
        project_writer_provider = project.get("ai_provider_id") or ""
        project_writer_model = project.get("ai_model_id") or ""
        project_writer_api_key = keys.get(project_writer_provider, "")
        project_writer_ready = bool(project_writer_provider and project_writer_model) and (
            project_writer_provider == "ollama" or bool(project_writer_api_key.strip()))
        st.caption(f"Project AI lock: {project_writer_provider or 'chưa khóa'} / {project_writer_model or 'chưa khóa'}")

        st.markdown("### 1. Thêm nguồn vào dự án")
        with st.expander("Nhập file văn bản / phụ đề / audio / video", expanded=False):
            uploads = st.file_uploader(
                "TXT/MD/HTML/phụ đề và DOCX/EPUB/PDF: tối đa 5 MB · Audio: tối đa 250 MB · Video hiện chỉ nhận diện định dạng, chưa lưu/xử lý file gốc.",
                type=["txt", "md", "markdown", "html", "htm", "srt", "vtt", "docx", "epub", "pdf",
                      "mp3", "wav", "m4a", "aac", "flac", "ogg", "opus",
                      "mp4", "mov", "mkv", "webm"],
                accept_multiple_files=True, key="source_file_upload")
            if st.button("Lưu file vào thư viện", disabled=not uploads, key="save_source_files"):
                added, duplicates, errors, warnings = 0, 0, [], []
                for uploaded in uploads:
                    try:
                        raw_file = uploaded.getvalue()
                        doc = inspect_source_file(uploaded.name, raw_file).to_dict()
                        warnings.extend(f"{uploaded.name}: {warning}" for warning in doc.get("warnings", []))
                        if doc["kind"] == "audio":
                            doc["media_path"] = store_audio_file(
                                APP_DIR / "data", project["id"], uploaded.name, raw_file, doc["sha256"])
                        _, created = add_source_document(project["id"], doc)
                        added += int(created)
                        duplicates += int(not created)
                    except Exception as exc:
                        errors.append(f"{uploaded.name}: {exc}")
                if added:
                    st.success(f"Đã thêm {added} nguồn.")
                if duplicates:
                    st.info(f"Bỏ qua {duplicates} file trùng nội dung.")
                for warning in warnings:
                    st.warning(warning)
                for error in errors:
                    st.error(error)
                st.rerun()

        with st.expander("Dán văn bản / transcript", expanded=False):
            pasted_name = st.text_input("Tên nguồn", value="Ghi chú mới", key="pasted_source_name")
            pasted_text = st.text_area("Nội dung", height=160, key="pasted_source_text")
            if st.button("Lưu văn bản", key="save_pasted_source"):
                if not pasted_text.strip():
                    st.warning("Hãy nhập nội dung trước khi lưu.")
                else:
                    pasted_filename = pasted_name.strip() or "Ghi chú"
                    if not Path(pasted_filename).suffix:
                        pasted_filename += ".txt"
                    payload = inspect_source_file(
                        pasted_filename, pasted_text.encode("utf-8")).to_dict()
                    source_id, created = add_source_document(project["id"], payload)
                    st.success("Đã thêm văn bản." if created else f"Nội dung đã tồn tại (nguồn #{source_id}).")
                    st.rerun()

        with st.expander("Thêm URL tham khảo", expanded=False):
            source_url = st.text_input("URL nguồn (http/https)", key="source_url_input")
            if st.button("Lưu URL", key="save_source_url"):
                try:
                    payload = create_url_reference(source_url).to_dict()
                    source_id, created = add_source_document(project["id"], payload)
                    st.success("Đã lưu URL tham khảo." if created else f"URL này đã có trong thư viện (#{source_id}).")
                    st.caption("Hiện tại URL được lưu dưới dạng tham chiếu; hệ thống chưa tự tải nội dung website.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"URL không hợp lệ: {exc}")

        st.markdown("### 2. Thư viện nguồn của dự án")
        source_docs = list_source_documents(project["id"])
        if source_docs:
            st.dataframe([{
                "ID": d["id"], "Tên": d["name"], "Loại": d["kind"],
                "Dung lượng": f"{d['byte_size']:,} bytes",
                "Ngày thêm": d["created_at"][:19].replace("T", " "),
            } for d in source_docs], use_container_width=True, hide_index=True)
            source_options = [f"#{d['id']} · {d['name']} [{d['kind']}]" for d in source_docs]
            chosen_source = st.selectbox("Xem / chỉnh sửa nguồn", source_options, key="source_library_selection")
            source_id = source_docs[source_options.index(chosen_source)]["id"]
            source_doc = get_source_document(source_id)
            st.caption(f"SHA-256: {source_doc['sha256']}")
            st.markdown("#### Provenance & quyền sử dụng nguồn")
            origin_options = ["unknown", "original", "user_upload", "website", "book", "audiobook", "video", "other"]
            rights_options = ["unknown", "owned", "licensed", "public_domain", "permission_pending", "prohibited"]
            origin_labels = {"unknown": "Chưa rõ", "original": "Tác phẩm do tôi tạo", "user_upload": "File do tôi tải lên", "website": "Website", "book": "Sách", "audiobook": "Sách nói", "video": "Video", "other": "Khác"}
            rights_labels = {"unknown": "Chưa xác minh", "owned": "Tôi sở hữu quyền", "licensed": "Được cấp phép", "public_domain": "Đã xác minh public domain", "permission_pending": "Đang xin phép", "prohibited": "Không được phép sử dụng"}
            with st.form(f"source_rights_form_{source_id}"):
                origin_value = st.selectbox("Nguồn gốc", origin_options, index=origin_options.index(source_doc.get("source_origin") or "unknown"), format_func=lambda x: origin_labels[x])
                author_value = st.text_input("Tác giả / chủ sở hữu (nếu biết)", value=source_doc.get("author_name") or "")
                rights_value = st.selectbox("Quyền sử dụng", rights_options, index=rights_options.index(source_doc.get("rights_status") or "unknown"), format_func=lambda x: rights_labels[x])
                rights_notes_value = st.text_area("Bằng chứng / ghi chú quyền sử dụng", value=source_doc.get("rights_notes") or "", max_chars=2000, height=80)
                rights_confirm_value = st.checkbox("Tôi xác nhận đã kiểm tra và có quyền sử dụng nguồn này cho mục đích chuyển thể.", value=bool(source_doc.get("rights_confirmed")))
                rights_saved = st.form_submit_button("Lưu provenance & quyền sử dụng")
            if rights_saved:
                try:
                    update_source_rights(source_id, source_origin=origin_value, author_name=author_value, rights_status=rights_value, rights_notes=rights_notes_value, rights_confirmed=rights_confirm_value)
                    st.success("Đã lưu thông tin nguồn và xác nhận quyền sử dụng.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Không lưu được thông tin quyền: {exc}")
            if source_doc.get("rights_confirmed"):
                st.caption(f"Đã xác nhận lúc: {source_doc.get('rights_confirmed_at') or 'không rõ'}")
            else:
                st.warning("Nguồn chưa được xác nhận quyền sử dụng. URL công khai hoặc file tải lên không tự động đồng nghĩa với quyền chuyển thể.")
            source_rights_ok = bool(source_doc.get("rights_confirmed")) and source_doc.get("rights_status") in {"owned", "licensed", "public_domain"}
            if source_doc["source_url"]:
                st.markdown(f"**URL:** {source_doc['source_url']}")
            if source_doc["kind"] == "audio":
                st.markdown("#### Chuyển audio thành transcript")
                media_path_value = source_doc.get("media_path", "")
                if not media_path_value:
                    st.warning("Nguồn audio cũ chưa có file media lưu cục bộ. Hãy nhập lại file audio để sử dụng Transcription Engine.")
                else:
                    st.caption("File audio được lưu cục bộ. Local CPU không gửi file ra ngoài; OpenAI Whisper sẽ tải audio lên dịch vụ OpenAI.")
                    engine_choice = st.radio(
                        "Engine chuyển giọng nói thành văn bản",
                        ["Local CPU · Faster-Whisper", "Cloud · OpenAI Whisper API"],
                        horizontal=True, key=f"transcription_engine_{source_id}")
                    if engine_choice.startswith("Local"):
                        local_python = APP_DIR / "engines" / "transcription" / ".venv" / "Scripts" / "python.exe"
                        if not local_python.is_file():
                            st.info("Chưa cài engine local. Đóng Story Factory và chạy setup_transcription_local.bat trong thư mục portable.")
                    language = st.text_input(
                        "Ngôn ngữ audio (mã ISO, để trống = tự nhận diện)",
                        value="vi", key=f"transcription_language_{source_id}")
                    local_model = st.selectbox(
                        "Model local", ["base", "small", "medium"],
                        index=1, key=f"local_whisper_model_{source_id}")
                    cloud_key = keys.get("openai", "")
                    cloud_disabled = engine_choice.startswith("Cloud") and not cloud_key.strip()
                    if cloud_disabled:
                        st.warning("Cần cấu hình OpenAI API Key trong sidebar để dùng Cloud Whisper.")
                    if st.button(
                        "Bắt đầu transcription", type="primary", disabled=cloud_disabled,
                        key=f"transcribe_source_{source_id}"):
                        engine_id = "openai" if engine_choice.startswith("Cloud") else "faster-whisper"
                        model_id = "whisper-1" if engine_id == "openai" else local_model
                        record_id = create_transcription_record(source_id, engine_id, model_id, language.strip())
                        started = time.perf_counter()
                        try:
                            audio_path = resolve_media_path(APP_DIR / "data", media_path_value)
                            adapter = (OpenAIWhisperAdapter(cloud_key) if engine_id == "openai"
                                       else FasterWhisperAdapter(model_id=local_model, device="cpu", compute_type="int8"))
                            result = adapter.transcribe(audio_path, language.strip() or None)
                            elapsed = int((time.perf_counter() - started) * 1000)
                            finish_transcription_record(record_id, result, elapsed)
                            update_source_document_text(source_id, result.text)
                            st.success(f"Transcription hoàn tất · {result.language or 'không rõ ngôn ngữ'} · {result.duration_seconds:.1f}s audio.")
                            st.rerun()
                        except Exception as exc:
                            elapsed = int((time.perf_counter() - started) * 1000)
                            fail_transcription_record(record_id, str(exc), elapsed)
                            st.error(f"Transcription thất bại: {exc}")
                transcription_history = list_transcription_records(source_id)
                if transcription_history:
                    st.markdown("##### Lịch sử transcription")
                    for item in transcription_history[:5]:
                        label = f"#{item['id']} · {item['engine_id']} / {item['model_id']} · {item['status']}"
                        with st.expander(label, expanded=(item["status"] == "success" and not source_doc["text_content"])):
                            if item["status"] == "success":
                                transcript_edit = st.text_area(
                                    "Transcript (có thể chỉnh sửa)",
                                    value=source_doc["text_content"] or item["transcript_text"], height=220,
                                    key=f"transcript_edit_{item['id']}")
                                left, right = st.columns(2)
                                with left:
                                    if st.button("Lưu transcript", key=f"save_transcript_{item['id']}"):
                                        update_source_document_text(source_id, transcript_edit)
                                        st.success("Đã lưu transcript vào thư viện nguồn.")
                                        st.rerun()
                                with right:
                                    if st.button("Đưa transcript vào bản thảo", type="primary", disabled=(story["mode"] == "adaptation" and not source_rights_ok), key=f"attach_transcript_{item['id']}"):
                                        update_story_source(story_id, transcript_edit)
                                        st.success("Đã đưa transcript vào bản thảo.")
                                        st.rerun()
                                if story["mode"] == "adaptation" and not source_rights_ok:
                                    st.caption("Chế độ chuyển thể đang khóa thao tác đưa transcript vào bản thảo cho đến khi xác nhận quyền hợp lệ.")
                                st.caption(f"Ngôn ngữ: {item['language'] or 'không rõ'} · Thời lượng: {item['duration_seconds']:.1f}s · Xử lý: {item['processing_ms']} ms")
                            else:
                                st.error(item["error_message"] or "Transcription chưa hoàn tất.")
            elif source_doc["text_content"]:
                edited_source = st.text_area(
                    "Nội dung xem trước / chỉnh sửa",
                    value=source_doc["text_content"], height=220,
                    key=f"edit_source_{source_id}")
                left, right = st.columns(2)
                with left:
                    if st.button("Lưu chỉnh sửa nguồn", key=f"update_source_{source_id}"):
                        update_source_document_text(source_id, edited_source)
                        st.success("Đã cập nhật nội dung nguồn.")
                        st.rerun()
                with right:
                    if st.button("Đưa nội dung vào bản thảo", type="primary", disabled=(story["mode"] == "adaptation" and not source_rights_ok), key=f"attach_source_{source_id}"):
                        update_story_source(story_id, edited_source)
                        st.success("Đã đưa nội dung nguồn vào bản thảo đang chọn.")
                        st.rerun()
                if story["mode"] == "adaptation" and not source_rights_ok:
                    st.caption("Chế độ chuyển thể đang khóa thao tác đưa nguồn vào bản thảo cho đến khi xác nhận quyền hợp lệ.")
            elif source_doc["kind"] == "video":
                st.info("Phiên bản này chỉ nhận diện phần mở rộng video, chưa lưu file gốc hoặc trích xuất audio. Hãy dùng file audio riêng (MP3/WAV/M4A...) để transcription.")
            else:
                st.info("URL đang được lưu dưới dạng tham chiếu. Chưa tự động tải hoặc trích xuất trang web.")
            if st.button("Xóa nguồn khỏi thư viện", key=f"delete_source_{source_id}"):
                if source_doc.get("media_path"):
                    delete_media_file(APP_DIR / "data", source_doc["media_path"])
                delete_source_document(source_id)
                st.success("Đã xóa nguồn.")
                st.rerun()
        else:
            st.caption("Dự án chưa có nguồn nào.")

        st.markdown("### 3. Nội dung phân tích của bản thảo")
        source_text = st.text_area(
            "Nội dung sẽ gửi cho AI phân tích",
            value=story["source_text"], height=220,
            help="Có thể ghép/chỉnh sửa nội dung từ nhiều nguồn trước khi phân tích.")
        if st.button("Lưu nội dung phân tích"):
            update_story_source(story_id, source_text)
            st.success("Đã lưu nội dung.")
        if st.button("Phân tích nguồn bằng AI", type="primary", disabled=not project_writer_ready):
            try:
                update_story_source(story_id, source_text)
                result = analyze_source(source_text, story["mode"], project_style, project_writer_api_key, model=project_writer_model, provider_id=project_writer_provider, generation_context={"project_id": project["id"], "story_id": story_id, "style_hash": project["style_hash"]})
                update_story_analysis(story_id, result)
                st.success("Phân tích hoàn tất.")
                st.rerun()
            except Exception as exc:
                st.error(f"Phân tích thất bại: {exc}")
        if story["source_analysis"]:
            st.markdown("#### Phân tích")
            st.markdown(story["source_analysis"])
        st.markdown("### 4. Story Blueprint · Hồ sơ phát triển truyện")
        st.caption("Phân tích cấu trúc, nhân vật, thế giới, nhịp truyện và từng chapter beat. Bạn có thể chỉnh sửa và xác nhận trước khi tạo outline.")
        blueprint = get_story_blueprint(story_id)
        current_source_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        blueprint_current = bool(blueprint and blueprint["source_hash"] == current_source_hash and blueprint["style_hash"] == project["style_hash"])
        if st.button("Tạo Story Blueprint bằng AI", type="primary", disabled=(not project_writer_ready or not source_text.strip())):
            try:
                update_story_source(story_id, source_text)
                data = analyze_story_blueprint(
                    source_text, project["genre"], story["mode"], project_style, project_writer_api_key,
                    model=project_writer_model, chapter_count=int(st.session_state.get(f"chapters_for_{story_id}", 8)),
                    source_analysis=story["source_analysis"], provider_id=project_writer_provider,
                    generation_context={"project_id": project["id"], "story_id": story_id, "style_hash": project["style_hash"]})
                save_story_blueprint(story_id, data, current_source_hash, project["style_hash"], project_writer_provider, project_writer_model, "draft")
                st.success("Đã tạo Story Blueprint ở trạng thái nháp. Hãy kiểm tra và xác nhận.")
                st.rerun()
            except Exception as exc:
                st.error(f"Phân tích Story Blueprint thất bại: {exc}")
        blueprint = get_story_blueprint(story_id)
        blueprint_current = bool(blueprint and blueprint["source_hash"] == current_source_hash and blueprint["style_hash"] == project["style_hash"])
        if blueprint:
            if not blueprint_current:
                st.warning("Nguồn hoặc Global Style đã thay đổi. Blueprint cũ không còn hợp lệ; hãy phân tích lại.")
            else:
                st.caption(f"Model: {blueprint['provider_id']} / {blueprint['model_id']} · Cập nhật: {blueprint['updated_at'][:19]}")
                st.write("Trạng thái: " + ("Đã xác nhận" if blueprint["status"] == "approved" else "Bản nháp — cần duyệt"))
                blueprint_text = st.text_area("Story Blueprint (JSON có thể chỉnh sửa)", value=blueprint["content_json"], height=420, key=f"blueprint_editor_{story_id}_{blueprint['updated_at']}")
                if st.button("Lưu và xác nhận Story Blueprint", key=f"approve_blueprint_{story_id}"):
                    try:
                        edited = json.loads(blueprint_text)
                        required_fields = ("title", "logline", "core_premise", "synopsis")
                        if not isinstance(edited, dict) or any(not isinstance(edited.get(k), str) or not edited[k].strip() for k in required_fields):
                            raise ValueError("Blueprint cần có title, logline, core_premise và synopsis.")
                        if not isinstance(edited.get("chapter_beats"), list) or not edited["chapter_beats"]:
                            raise ValueError("Blueprint cần có chapter_beats.")
                        save_story_blueprint(story_id, edited, current_source_hash, project["style_hash"], blueprint["provider_id"], blueprint["model_id"], "approved")
                        st.success("Đã lưu và xác nhận Blueprint.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không thể xác nhận Blueprint: {exc}")
        premise_default = (json.loads(blueprint["content_json"]).get("core_premise", project["premise"]) if blueprint and blueprint_current else project["premise"])
        premise = st.text_area("Premise tạo outline", value=st.session_state.get(f"premise_for_{story_id}", premise_default), height=100)
        count = int(st.session_state.get(f"chapters_for_{story_id}", 8))
        require_blueprint_approval = bool(blueprint and (not blueprint_current or blueprint["status"] != "approved"))
        if require_blueprint_approval:
            st.info("Hãy tạo lại hoặc xác nhận Story Blueprint trước khi tạo outline.")
        if st.button("Tạo outline bằng AI", type="primary", disabled=(not project_writer_ready or require_blueprint_approval)):
            try:
                outline_context = story["source_analysis"]
                if blueprint and blueprint_current and blueprint["status"] == "approved":
                    outline_context += "\n\nApproved Story Blueprint (source of truth):\n" + blueprint["content_json"]
                outline = generate_outline(premise, project["genre"], story["mode"], outline_context,
                                           project_style, project_writer_api_key, model=project_writer_model, chapter_count=count, provider_id=project_writer_provider, generation_context={"project_id": project["id"], "story_id": story_id, "style_hash": project["style_hash"]})
                update_story_outline(story_id, json.dumps(outline, ensure_ascii=False), outline["title"])
                st.success("Đã tạo outline.")
                st.rerun()
            except Exception as exc:
                st.error(f"Tạo outline thất bại: {exc}")
        story = get_story(story_id)
        if story["outline_json"]:
            outline = json.loads(story["outline_json"])
            st.markdown(f"### {outline['title']}")
            st.write(outline.get("logline", ""))
            st.write(outline.get("synopsis", ""))
            with st.expander("Nhân vật"):
                st.json(outline.get("characters", []))
            for ch in outline["chapters"]:
                with st.expander(f"Chương {ch['number']}: {ch['title']}"):
                    st.write(ch["summary"])
                    st.caption(ch.get("turning_point", ""))

with manuscript_tab:
    st.subheader("Viết từng chương · Xuất bản Full · Rút gọn Short")
    stories = list_stories()
    if stories:
        labels = [f"#{s['id']} · {s['title']}" for s in stories]
        selected = st.selectbox("Bản thảo", labels, key="manuscript_story")
        story_id = stories[labels.index(selected)]["id"]
        story = get_story(story_id)
        project = get_project(story["project_id"])
        project_style = project.get("style_snapshot") or style
        project_writer_provider = project.get("ai_provider_id") or ""
        project_writer_model = project.get("ai_model_id") or ""
        project_writer_api_key = keys.get(project_writer_provider, "")
        project_writer_ready = bool(project_writer_provider and project_writer_model) and (
            project_writer_provider == "ollama" or bool(project_writer_api_key.strip()))
        st.caption(f"Project AI lock: {project_writer_provider or 'chưa khóa'} / {project_writer_model or 'chưa khóa'}")
        if not story["outline_json"]:
            st.warning("Tạo outline trước.")
        else:
            outline = json.loads(story["outline_json"])
            chapters = list_chapters(story_id)
            saved = {c["chapter_number"]: c for c in chapters}
            options = [f"{c['number']} · {c['title']}" for c in outline["chapters"]]
            chosen = st.selectbox("Chương cần viết / viết lại", options)
            number = int(chosen.split(" · ", 1)[0])
            target = st.number_input("Số từ mục tiêu", 400, 3000, int(st.session_state.get(f"words_for_{story_id}", 1200)), 100)
            if st.button("Viết chương bằng AI", type="primary", disabled=not project_writer_ready):
                try:
                    previous = [saved[n]["summary"] for n in sorted(saved) if n < number]
                    content = write_chapter(outline, number, previous, project_style, project_writer_api_key, model=project_writer_model, target_words=int(target), provider_id=project_writer_provider, generation_context={"project_id": project["id"], "story_id": story_id, "chapter_number": number, "style_hash": project["style_hash"]})
                    summary = summarize_chapter(content, project_writer_api_key, model=project_writer_model, provider_id=project_writer_provider, generation_context={"project_id": project["id"], "story_id": story_id, "chapter_number": number, "style_hash": project["style_hash"]})
                    spec = next(c for c in outline["chapters"] if int(c["number"]) == number)
                    save_chapter(story_id, number, spec["title"], summary, content)
                    st.success(f"Đã lưu chương {number}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Viết chương thất bại: {exc}")
            if number in saved:
                st.markdown(saved[number]["content"])
            with st.expander("Lịch sử AI của bản thảo"):
                history = list_generation_records(story_id=story_id, limit=50)
                if history:
                    st.dataframe([{"Thời điểm": r["created_at"], "Tác vụ": r["task_type"],
                        "Provider": r["provider_id"], "Model": r["model_id"],
                        "Trạng thái": r["status"], "Thời gian (ms)": r["duration_ms"],
                        "Prompt SHA-256": r["prompt_hash"][:12], "Output SHA-256": (r.get("output_hash") or "")[:12],
                        "Style SHA-256": (r["style_hash"] or "")[:12],
                        "Token usage": r.get("usage_json", "null"), "Cost": r.get("cost_json", "null"),
                        "Model version": r.get("model_version") or r["model_id"],
                        "Lỗi": r["error_message"]} for r in history], use_container_width=True, hide_index=True)
                else:
                    st.caption("Chưa có lượt gọi AI được ghi nhận cho bản thảo này.")
            if chapters:
                st.progress(len(chapters) / len(outline["chapters"]))
                st.caption(f"Đã viết {len(chapters)}/{len(outline['chapters'])} chương.")
                full = "\n\n".join(c["content"] for c in chapters)
                st.download_button("Tải bản Full (.md)", full, file_name=f"story-{story_id}-full.md")
                if st.button("Rút gọn bản Full thành Short (<10 phút) bằng AI", type="primary", disabled=not project_writer_ready):
                    try:
                        st.session_state[f"short_{story_id}"] = create_short_version(full, project_writer_api_key, model=project_writer_model, provider_id=project_writer_provider, generation_context={"project_id": project["id"], "story_id": story_id, "style_hash": project["style_hash"]})
                    except Exception as exc:
                        st.error(f"Rút gọn thất bại: {exc}")
                short = st.session_state.get(f"short_{story_id}")
                if short:
                    st.markdown("#### Bản Short")
                    st.markdown(short)
                    st.download_button("Tải bản Short (.md)", short, file_name=f"story-{story_id}-short.md")
    else:
        st.info("Chưa có bản thảo.")


with audio_tab:
    st.subheader("Audio Production · Tạo audiobook")
    st.caption("Story Factory điều phối TTS-Story như một engine riêng. EXE chính không cài các model TTS nặng; bạn cài/chạy TTS-Story độc lập rồi kết nối qua API.")
    with st.expander("1. Kết nối TTS-Story", expanded=True):
        tts_url = st.text_input("TTS-Story URL", value=st.session_state.get("tts_story_url", "http://127.0.0.1:5000"), key="tts_story_url_input")
        tts_key = st.text_input("Network API key (nếu đã bật bảo vệ API)", value=get_secret("tts_story_api_key") or "", type="password", key="tts_story_api_key_input")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Kiểm tra kết nối", key="tts_check_connection"):
                try:
                    client = TTSStoryClient(tts_url, tts_key)
                    status = client.status()
                    st.session_state["tts_story_url"] = client.base_url
                    st.session_state["tts_status"] = status
                    st.success("Đã kết nối TTS-Story.")
                except Exception as exc:
                    st.error(f"Không kết nối được: {exc}")
        with c2:
            if st.button("Lưu API key an toàn", key="tts_save_api_key"):
                try:
                    if tts_key.strip():
                        set_secret("tts_story_api_key", tts_key.strip())
                        st.success("Đã lưu key trong Windows Credential Manager.")
                    else:
                        delete_secret("tts_story_api_key")
                        st.info("Đã xóa key đã lưu.")
                except Exception as exc:
                    st.error(f"Không thể lưu key: {exc}")
        if st.session_state.get("tts_status"):
            st.json(st.session_state["tts_status"])
        if st.button("Xem engines và voices đang có", key="tts_discover_catalog"):
            try:
                catalog_client = TTSStoryClient(tts_url, tts_key)
                st.session_state["tts_engine_catalog"] = catalog_client.engines()
                st.session_state["tts_voice_catalog"] = catalog_client.voices()
            except Exception as exc:
                st.error(f"Không lấy được danh sách engines/voices: {exc}")
        if st.session_state.get("tts_engine_catalog") is not None:
            with st.expander("TTS engines hiện có"):
                st.json(st.session_state["tts_engine_catalog"])
        if st.session_state.get("tts_voice_catalog") is not None:
            with st.expander("Voice catalog hiện có"):
                st.json(st.session_state["tts_voice_catalog"])
    stories = list_stories()
    if not stories:
        st.info("Tạo bản thảo và viết ít nhất một chương trước khi tạo audiobook.")
    else:
        story_labels = [f"#{s['id']} · {s['title']}" for s in stories]
        selected_story_label = st.selectbox("Bản thảo cần chuyển thành audio", story_labels, key="audio_story_selection")
        audio_story = stories[story_labels.index(selected_story_label)]
        audio_story_id = audio_story["id"]
        audio_chapters = list_chapters(audio_story_id)
        audio_outline = json.loads(audio_story["outline_json"]) if audio_story.get("outline_json") else {}
        if not audio_chapters:
            st.warning("Bản thảo chưa có nội dung chương. Hãy viết và lưu chương trong tab Bản Full / Short trước.")
        else:
            audio_title = audio_outline.get("title") or audio_story["title"]
            manuscript = format_manuscript(audio_chapters, audio_title)
            st.caption(f"{len(audio_chapters)} chương · {sum(len(ch['content']) for ch in audio_chapters):,} ký tự.")
            manuscript = st.text_area("Kịch bản audio (có thể chỉnh sửa speaker tags)", value=manuscript, height=320, key=f"audio_script_{audio_story_id}")
            st.markdown("Speaker tags: [narrator] lời dẫn [/narrator] · [alice] lời thoại [/alice]. Không gắn tag thì dùng voice assignment default.")
            with st.expander("Cấu hình TTS engine và voice assignments", expanded=True):
                engine_id = st.text_input("TTS engine ID (phải có trong TTS-Story)", value="kokoro", key=f"tts_engine_{audio_story_id}")
                default_assignments = json.dumps({"default": {"voice": "af_bella", "lang_code": "a"}}, ensure_ascii=False, indent=2)
                assignments_text = st.text_area("Voice assignments · JSON", value=st.session_state.get(f"tts_assignments_{audio_story_id}", default_assignments), height=180, key=f"tts_assignments_editor_{audio_story_id}")
                output_format = st.selectbox("Định dạng đầu ra", ["mp3", "wav", "ogg"], key=f"tts_format_{audio_story_id}")
                split_chapters = st.checkbox("Tạo file riêng cho từng chương", value=True, key=f"tts_split_{audio_story_id}")
                full_audio = st.checkbox("Đồng thời tạo một file Full Story", value=True, key=f"tts_full_{audio_story_id}")
            try:
                voice_assignments = json.loads(assignments_text)
                assignments_valid = isinstance(voice_assignments, dict) and bool(voice_assignments)
                if not assignments_valid:
                    st.error("Voice assignments phải là JSON object không rỗng.")
            except json.JSONDecodeError as exc:
                voice_assignments, assignments_valid = {}, False
                st.error(f"Voice assignments JSON không hợp lệ: {exc}")
            st.warning("Cloud TTS có thể tính phí và nhận nội dung bản thảo. Local TTS cần tải model riêng. Hãy xác minh quyền sử dụng giọng đọc và voice samples.")
            if st.button("Tạo audiobook", type="primary", disabled=(not manuscript.strip() or not assignments_valid or not engine_id.strip()), key=f"tts_generate_{audio_story_id}"):
                production_id = None
                try:
                    client = TTSStoryClient(tts_url, tts_key)
                    production_id = create_audio_production(
                        audio_story_id, engine_id.strip(), client.base_url, "",
                        status="queued", output_format=output_format,
                        metadata={"title": audio_title, "split_by_chapter": split_chapters,
                                  "generate_full_story": full_audio, "voice_assignments": voice_assignments})
                    st.session_state["last_audio_production_id"] = production_id
                    job = client.generate(manuscript, engine_id.strip(), voice_assignments,
                                          output_format=output_format, split_by_chapter=split_chapters,
                                          generate_full_story=full_audio)
                    update_audio_production(production_id, job_id=job["job_id"], status="queued")
                    st.success(f"Đã gửi job {job['job_id']}. Không gửi lại trước khi kiểm tra trạng thái job này.")
                    st.rerun()
                except Exception as exc:
                    if production_id is not None:
                        update_audio_production(production_id, status="error", error_message=str(exc))
                    st.error(f"Không thể tạo job audio: {exc}")
            st.markdown("### Lịch sử audiobook")
            for production in list_audio_productions(audio_story_id):
                meta = json.loads(production["metadata_json"] or "{}")
                label = f"#{production['id']} · {meta.get('title', audio_title)} · {production['engine_id']} · {production['status']}"
                with st.expander(label, expanded=(production["id"] == st.session_state.get("last_audio_production_id"))):
                    st.write(f"TTS job ID: {production['job_id']}")
                    st.caption(f"Service: {production['service_url']} · {production['created_at'][:19]}")
                    client = TTSStoryClient(production["service_url"], tts_key)
                    col_status, col_download, col_m4b = st.columns(3)
                    with col_status:
                        if st.button("Cập nhật trạng thái", key=f"tts_refresh_{production['id']}"):
                            try:
                                state = client.job_details(production["job_id"])
                                raw_status = str(state.get("status", "running")).lower()
                                mapped = ("completed" if raw_status in {"completed", "complete", "success"}
                                          else ("error" if raw_status in {"failed", "error"}
                                          else ("queued" if raw_status in {"queued", "pending"} else "running")))
                                update_audio_production(production["id"], status=mapped, error_message=str(state.get("error", "")))
                                st.json(state)
                                st.rerun()
                            except Exception as exc:
                                st.error(f"Không lấy được trạng thái: {exc}")
                    with col_download:
                        if production["status"] == "completed" and not production["output_path"]:
                            if st.button("Tải audio về Story Factory", key=f"tts_download_{production['id']}"):
                                try:
                                    ext = production["output_format"]
                                    target = APP_DIR / "data" / "audio_productions" / f"story_{audio_story_id}" / f"production_{production['id']}.{ext}"
                                    client.download(production["job_id"], target)
                                    relative = target.relative_to(APP_DIR / "data").as_posix()
                                    update_audio_production(production["id"], output_path=relative)
                                    st.success(f"Đã lưu: {relative}")
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"Tải audio thất bại: {exc}")
                        elif production["output_path"]:
                            local_audio = APP_DIR / "data" / production["output_path"]
                            if local_audio.is_file():
                                st.audio(local_audio.read_bytes(), format=f"audio/{production['output_format']}")
                                st.download_button("Tải file audio", local_audio.read_bytes(), file_name=local_audio.name, key=f"tts_local_download_{production['id']}")
                        if production["status"] == "completed" and meta.get("split_by_chapter"):
                            chapter_zip_path = meta.get("chapters_zip_path", "")
                            if not chapter_zip_path or not (APP_DIR / "data" / chapter_zip_path).is_file():
                                if st.button("Tải ZIP các chương", key=f"tts_chapters_zip_{production['id']}"):
                                    try:
                                        target = APP_DIR / "data" / "audio_productions" / f"story_{audio_story_id}" / f"production_{production['id']}_chapters.zip"
                                        client.download_chapters_zip(production["job_id"], target)
                                        meta["chapters_zip_path"] = target.relative_to(APP_DIR / "data").as_posix()
                                        update_audio_production(production["id"], metadata=meta)
                                        st.success("Đã tải ZIP audio các chương.")
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(f"Tải ZIP chương thất bại: {exc}")
                            else:
                                zip_file = APP_DIR / "data" / chapter_zip_path
                                st.download_button("Tải lại ZIP các chương", zip_file.read_bytes(), file_name=zip_file.name, mime="application/zip", key=f"tts_chapters_zip_local_{production['id']}")
                    with col_m4b:
                        if production["status"] == "completed" and meta.get("split_by_chapter"):
                            if not meta.get("m4b_requested"):
                                if st.button("Yêu cầu M4B", key=f"tts_m4b_{production['id']}"):
                                    try:
                                        result = client.request_m4b(production["job_id"])
                                        meta["m4b_requested"] = True
                                        meta["m4b_request_result"] = result
                                        update_audio_production(production["id"], metadata=meta)
                                        st.json(result)
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(f"Không thể yêu cầu M4B: {exc}")
                            else:
                                st.caption("Đã gửi yêu cầu đóng gói M4B.")
                                if st.button("Kiểm tra tiến độ M4B", key=f"tts_m4b_progress_{production['id']}"):
                                    try:
                                        progress = client.m4b_progress(production["job_id"])
                                        meta["m4b_progress"] = progress
                                        update_audio_production(production["id"], metadata=meta)
                                        st.json(progress)
                                        st.rerun()
                                    except Exception as exc:
                                        st.error(f"Không lấy được tiến độ M4B: {exc}")
                                progress = meta.get("m4b_progress") or {}
                                progress_status = str(progress.get("status", "")).lower() if isinstance(progress, dict) else ""
                                m4b_ready = (progress_status in {"completed", "complete", "success", "ready"}
                                             or (isinstance(progress, dict) and progress.get("ready") is True))
                                m4b_path = meta.get("m4b_path", "")
                                if m4b_ready and not m4b_path:
                                    if st.button("Tải M4B về Story Factory", key=f"tts_m4b_download_{production['id']}"):
                                        try:
                                            target = APP_DIR / "data" / "audio_productions" / f"story_{audio_story_id}" / f"production_{production['id']}.m4b"
                                            client.download_m4b(production["job_id"], target)
                                            meta["m4b_path"] = target.relative_to(APP_DIR / "data").as_posix()
                                            update_audio_production(production["id"], metadata=meta)
                                            st.success("Đã tải file M4B.")
                                            st.rerun()
                                        except Exception as exc:
                                            st.error(f"Tải M4B thất bại: {exc}")
                                elif m4b_path and (APP_DIR / "data" / m4b_path).is_file():
                                    m4b_file = APP_DIR / "data" / m4b_path
                                    st.download_button("Tải lại M4B", m4b_file.read_bytes(), file_name=m4b_file.name, mime="audio/mp4", key=f"tts_m4b_local_{production['id']}")
                    if production["error_message"]:
                        st.error(production["error_message"])

                    if production["status"] == "completed" and production["job_id"]:
                        with st.expander("Chunk Review & Repair · Nghe thử và tạo lại từng đoạn", expanded=False):
                            st.caption("Tải metadata chunk từ TTS-Story, mở chế độ review, nghe từng đoạn và chỉ tạo lại đoạn cần sửa. Sau khi sửa, rebuild chapter/Full Story để cập nhật file audiobook.")
                            rebuilt_full_path = meta.get("rebuilt_full_story_path", "")
                            if rebuilt_full_path and (APP_DIR / "data" / rebuilt_full_path).is_file():
                                rebuilt_full_file = APP_DIR / "data" / rebuilt_full_path
                                st.audio(rebuilt_full_file.read_bytes(), format="audio/mpeg" if rebuilt_full_file.suffix.lower() == ".mp3" else f"audio/{rebuilt_full_file.suffix.lstrip('.')}")
                                st.download_button("Tải lại Full Story đã rebuild", rebuilt_full_file.read_bytes(), file_name=rebuilt_full_file.name, key=f"tts_saved_rebuilt_full_{production['id']}")
                            for saved_chapter_index, saved_path in (meta.get("rebuilt_chapters") or {}).items():
                                saved_chapter_file = APP_DIR / "data" / saved_path
                                if saved_chapter_file.is_file():
                                    st.download_button(
                                        f"Tải lại chapter {saved_chapter_index} đã rebuild",
                                        saved_chapter_file.read_bytes(), file_name=saved_chapter_file.name,
                                        key=f"tts_saved_rebuilt_chapter_{production['id']}_{saved_chapter_index}")
                            review_key = f"tts_chunk_review_{production['id']}"
                            review_state = st.session_state.get(review_key)
                            if st.button("Mở / tải lại danh sách chunks", key=f"tts_open_review_{production['id']}"):
                                try:
                                    client.library_chunks(production["job_id"])
                                    client.restore_library_review(production["job_id"])
                                    review_state = client.review_chunks(production["job_id"])
                                    st.session_state[review_key] = review_state
                                    st.success(f"Đã tải {len(review_state.get('chunks') or [])} chunks.")
                                    st.rerun()
                                except Exception as exc:
                                    st.error(f"Không mở được Chunk Review: {exc}")
                            if review_state:
                                chunks = review_state.get("chunks") or []
                                bulk_has_active_regen = bool((review_state.get("review") or {}).get("has_active_regen")) or any(
                                    str(task.get("status", "")).lower() in {"queued", "running"}
                                    for task in (review_state.get("regen_tasks") or {}).values()
                                    if isinstance(task, dict))
                                # Speaker-wide regeneration uses the upstream per-chunk endpoint,
                                # preserving each chunk's text and delivery direction.
                                speaker_names = sorted({str(item.get("speaker") or "default") for item in chunks})
                                with st.expander("Speaker-wide Bulk Regeneration · Tạo lại toàn bộ lời của một speaker", expanded=False):
                                    if not speaker_names:
                                        st.caption("Chưa có speaker/chunk để xử lý.")
                                    else:
                                        bulk_speaker = st.selectbox(
                                            "Speaker cần tạo lại", speaker_names,
                                            key=f"tts_bulk_speaker_{production['id']}")
                                        speaker_chunks = [
                                            item for item in chunks
                                            if str(item.get("speaker") or "default") == bulk_speaker
                                        ]
                                        first_assignment = next(
                                            (item.get("voice_assignment") for item in speaker_chunks
                                             if isinstance(item.get("voice_assignment"), dict)
                                             and item.get("voice_assignment")),
                                            None)
                                        if first_assignment is None:
                                            first_voice = next((item.get("voice") for item in speaker_chunks if item.get("voice")), "")
                                            first_assignment = {"voice": first_voice} if first_voice else {}
                                        st.caption(f"{len(speaker_chunks)} chunk thuộc speaker này. Hệ thống sẽ gửi từng chunk riêng để giữ nguyên nội dung và voice direction.")
                                        bulk_engine = st.text_input(
                                            "Engine override (để trống = engine gốc của job)",
                                            value=str(next((item.get("engine") for item in speaker_chunks if item.get("engine")), production.get("engine_id") or "")),
                                            key=f"tts_bulk_engine_{production['id']}_{bulk_speaker}")
                                        bulk_voice_text = st.text_area(
                                            "Voice assignment áp dụng cho speaker · JSON",
                                            value=json.dumps(first_assignment, ensure_ascii=False, indent=2),
                                            height=110,
                                            key=f"tts_bulk_voice_{production['id']}_{bulk_speaker}")
                                        bulk_regen_confirm = st.checkbox(
                                            f"Xác nhận tạo lại {len(speaker_chunks)} chunk cho speaker {bulk_speaker}",
                                            key=f"tts_bulk_confirm_{production['id']}_{bulk_speaker}")
                                        if st.button(
                                            "Tạo lại toàn bộ speaker",
                                            type="primary",
                                            disabled=(bulk_has_active_regen or not bulk_regen_confirm or not speaker_chunks),
                                            key=f"tts_bulk_regen_{production['id']}_{bulk_speaker}"):
                                            try:
                                                bulk_voice_payload = json.loads(bulk_voice_text)
                                                if not isinstance(bulk_voice_payload, dict) or not bulk_voice_payload:
                                                    raise ValueError("Voice assignment phải là JSON object không rỗng.")
                                                client.restore_library_review(production["job_id"])
                                                bulk_result = client.regenerate_speaker(
                                                    production["job_id"], bulk_speaker, speaker_chunks,
                                                    voice_payload=bulk_voice_payload,
                                                    engine=bulk_engine.strip() or None)
                                                st.session_state[review_key] = client.review_chunks(production["job_id"])
                                                st.success(f"Đã gửi {len(bulk_result['queued'])}/{bulk_result['total']} chunk cho speaker {bulk_speaker}.")
                                                if bulk_result["failed"]:
                                                    st.warning("Có lỗi giữa chừng; không tự gửi lại để tránh tạo job trùng: " + json.dumps(bulk_result["failed"], ensure_ascii=False))
                                                st.rerun()
                                            except Exception as exc:
                                                st.error(f"Bulk regeneration thất bại: {exc}")
                                        st.divider()
                                        st.markdown("**Áp dụng FX cho toàn bộ speaker**")
                                        bulk_fx_speed = st.slider(
                                            "Speed", 0.5, 2.0, 1.0, 0.05,
                                            key=f"tts_bulk_fx_speed_{production['id']}_{bulk_speaker}")
                                        bulk_fx_pitch = st.slider(
                                            "Pitch (semitones)", -6.0, 6.0, 0.0, 0.5,
                                            key=f"tts_bulk_fx_pitch_{production['id']}_{bulk_speaker}")
                                        bulk_fx_confirm = st.checkbox(
                                            "Tôi hiểu FX sẽ ghi đè trực tiếp lên audio chunk hiện tại.",
                                            key=f"tts_bulk_fx_confirm_{production['id']}_{bulk_speaker}")
                                        if st.button(
                                            f"Áp dụng FX cho {len(speaker_chunks)} chunk",
                                            disabled=(not bulk_fx_confirm or not speaker_chunks or
                                                      (abs(bulk_fx_speed - 1.0) < 0.001 and abs(bulk_fx_pitch) < 0.001) or
                                                      bulk_has_active_regen),
                                            key=f"tts_bulk_fx_apply_{production['id']}_{bulk_speaker}"):
                                            try:
                                                client.restore_library_review(production["job_id"])
                                                fx_result = client.apply_speaker_fx(
                                                    production["job_id"], bulk_speaker, speaker_chunks,
                                                    speed=bulk_fx_speed, pitch=bulk_fx_pitch)
                                                st.session_state[review_key] = client.review_chunks(production["job_id"])
                                                st.success(f"Đã áp dụng FX cho {fx_result.get('processed', 0)} chunk.")
                                                if fx_result.get("errors"):
                                                    st.warning("Một số chunk không được xử lý: " + "; ".join(fx_result["errors"]))
                                                st.rerun()
                                            except Exception as exc:
                                                st.error(f"Không áp dụng được FX cho speaker: {exc}")
                                with st.expander("Audio Quality Control · Kiểm tra file và chunk", expanded=False):
                                    st.caption("Kiểm tra file, WAV PCM và metadata chunk. Nếu ffprobe.exe + ffmpeg.exe có trong PATH, MP3/M4A/OGG cũng được decode để kiểm tra silence, mức âm lượng và peak/clipping risk. Story Factory không tự cài hoặc bundle FFmpeg.")
                                    qc_paths = []
                                    saved_full = meta.get("rebuilt_full_story_path")
                                    if saved_full:
                                        qc_paths.append(APP_DIR / "data" / saved_full)
                                    for saved_rel in (meta.get("rebuilt_chapters") or {}).values():
                                        qc_paths.append(APP_DIR / "data" / saved_rel)
                                    if st.button("Chạy kiểm tra chất lượng", key=f"tts_run_qc_{production['id']}"):
                                        report = build_quality_report(qc_paths, chunks)
                                        st.session_state[f"tts_qc_report_{production['id']}"] = report
                                    qc_report = st.session_state.get(f"tts_qc_report_{production['id']}")
                                    if qc_report:
                                        qc_status = qc_report.get("status")
                                        if qc_status == "passed":
                                            st.success("Không phát hiện lỗi trong các hạng mục đã kiểm tra.")
                                        elif qc_status == "warning":
                                            st.warning("Có cảnh báo cần xem lại.")
                                        else:
                                            st.error("Phát hiện lỗi audio cần xử lý.")
                                        qc_chunks = qc_report.get("chunks") or {}
                                        st.caption(
                                            f"File đã kiểm tra: {qc_report.get('file_count', 0)} · "
                                            f"Chunk: {qc_chunks.get('chunk_count', 0)} · "
                                            f"Chunk có duration: {qc_chunks.get('timed_chunk_count', 0)} · "
                                            f"Median: {qc_chunks.get('median_duration_seconds') or 'N/A'} giây"
                                        )
                                        for qc_issue in qc_report.get("issues") or []:
                                            st.write(f"- [{qc_issue.get('severity', '').upper()}] {qc_issue.get('message', '')}")
                                        for qc_file in qc_report.get("files") or []:
                                            st.caption(
                                                f"{Path(qc_file.get('path', '')).name}: "
                                                f"{qc_file.get('size_bytes', 0)} bytes · "
                                                f"{qc_file.get('duration_seconds') or 'duration N/A'} giây · "
                                                f"{qc_file.get('codec') or qc_file.get('format', 'unknown')} · "
                                                f"{qc_file.get('sample_rate') or 'N/A'} Hz · "
                                                f"{qc_file.get('channels') or 'N/A'} ch · "
                                                f"peak {qc_file.get('peak_dbfs') if qc_file.get('peak_dbfs') is not None else 'N/A'} dBFS · "
                                                f"mean {qc_file.get('mean_dbfs') if qc_file.get('mean_dbfs') is not None else 'N/A'} dBFS · "
                                                f"{qc_file.get('status', 'unknown')}"
                                            )
                                if not chunks:
                                    st.warning("TTS-Story không tìm thấy chunk audio có thể review.")
                                else:
                                    if st.button("Làm mới trạng thái chunks", key=f"tts_refresh_chunks_{production['id']}"):
                                        try:
                                            review_state = client.review_chunks(production["job_id"])
                                            st.session_state[review_key] = review_state
                                            st.rerun()
                                        except Exception as exc:
                                            st.error(f"Không cập nhật được chunks: {exc}")
                                    chunk_labels = [
                                        f"Ch {chunk.get('chapter_index', '?')} · #{chunk.get('order_index') if chunk.get('order_index') is not None else i} · {chunk.get('speaker') or 'default'} · {str(chunk.get('text') or '')[:72]}"
                                        for i, chunk in enumerate(chunks)
                                    ]
                                    selected_chunk_label = st.selectbox(
                                        "Chọn đoạn audio", chunk_labels,
                                        key=f"tts_chunk_select_{production['id']}")
                                    selected_chunk = chunks[chunk_labels.index(selected_chunk_label)]
                                    chunk_id = str(selected_chunk.get("id") or "")
                                    st.caption(
                                        f"Chunk ID: {chunk_id} · Speaker: {selected_chunk.get('speaker') or 'default'} · "
                                        f"Thời lượng: {selected_chunk.get('duration_seconds') or 'chưa rõ'} giây")
                                    if selected_chunk.get("file_url"):
                                        try:
                                            chunk_audio = client.fetch_chunk_audio(production["job_id"], selected_chunk["file_url"])
                                            chunk_path = str(selected_chunk.get("relative_file") or selected_chunk.get("file_url") or "").lower()
                                            chunk_format = "audio/mpeg" if chunk_path.endswith(".mp3") else ("audio/ogg" if chunk_path.endswith(".ogg") else "audio/wav")
                                            st.audio(chunk_audio, format=chunk_format)
                                        except Exception as exc:
                                            st.warning(f"Không nghe thử được chunk hiện tại: {exc}")
                                    edited_chunk_text = st.text_area(
                                        "Nội dung lời thoại của chunk",
                                        value=str(selected_chunk.get("text") or ""),
                                        height=130,
                                        key=f"tts_chunk_text_{production['id']}_{chunk_id}")
                                    edited_direction = st.text_area(
                                        "Voice direction (không bắt buộc)",
                                        value=str(selected_chunk.get("delivery_instruction") or selected_chunk.get("emotion") or ""),
                                        height=70,
                                        key=f"tts_chunk_direction_{production['id']}_{chunk_id}")
                                    st.markdown("#### FX Preview & Edit · Thử và áp dụng hiệu ứng")
                                    fx_speed = st.slider(
                                        "Speed của chunk", 0.5, 2.0, 1.0, 0.05,
                                        key=f"tts_chunk_fx_speed_{production['id']}_{chunk_id}")
                                    fx_pitch = st.slider(
                                        "Pitch của chunk (semitones)", -6.0, 6.0, 0.0, 0.5,
                                        key=f"tts_chunk_fx_pitch_{production['id']}_{chunk_id}")
                                    fx_col_preview, fx_col_apply = st.columns(2)
                                    with fx_col_preview:
                                        if st.button(
                                            "Preview FX (không ghi đè audio)",
                                            disabled=(abs(fx_speed - 1.0) < 0.001 and abs(fx_pitch) < 0.001),
                                            key=f"tts_chunk_fx_preview_{production['id']}_{chunk_id}"):
                                            try:
                                                preview_bytes = client.preview_chunk_fx(
                                                    production["job_id"], chunk_id,
                                                    speed=fx_speed, pitch=fx_pitch)
                                                st.session_state[f"tts_fx_preview_{production['id']}_{chunk_id}"] = preview_bytes
                                            except Exception as exc:
                                                st.error(f"Preview FX thất bại: {exc}")
                                    preview_bytes = st.session_state.get(f"tts_fx_preview_{production['id']}_{chunk_id}")
                                    if preview_bytes:
                                        st.audio(preview_bytes, format="audio/wav")
                                    with fx_col_apply:
                                        apply_fx_confirm = st.checkbox(
                                            "Xác nhận ghi đè audio chunk",
                                            key=f"tts_chunk_fx_confirm_{production['id']}_{chunk_id}")
                                        if st.button(
                                            "Apply FX vào chunk",
                                            disabled=(not apply_fx_confirm or bulk_has_active_regen or
                                                      (abs(fx_speed - 1.0) < 0.001 and abs(fx_pitch) < 0.001)),
                                            key=f"tts_chunk_fx_apply_{production['id']}_{chunk_id}"):
                                            try:
                                                client.restore_library_review(production["job_id"])
                                                fx_result = client.apply_chunk_fx(
                                                    production["job_id"],
                                                    [{"chunk_id": chunk_id, "speed": fx_speed, "pitch": fx_pitch}])
                                                st.session_state[review_key] = client.review_chunks(production["job_id"])
                                                st.success(f"Đã áp dụng FX cho {fx_result.get('processed', 0)} chunk.")
                                                st.rerun()
                                            except Exception as exc:
                                                st.error(f"Apply FX thất bại: {exc}")
                                    regen_tasks = review_state.get("regen_tasks") or {}
                                    chunk_task = regen_tasks.get(chunk_id) or {}
                                    review_meta = review_state.get("review") or {}
                                    has_active_regen = bool(review_meta.get("has_active_regen")) or any(
                                        str(task.get("status", "")).lower() in {"queued", "running"}
                                        for task in regen_tasks.values() if isinstance(task, dict))
                                    if chunk_task:
                                        st.caption(f"Trạng thái tạo lại: {chunk_task.get('status', 'unknown')} · {chunk_task.get('error') or ''}")
                                    if has_active_regen:
                                        st.warning("Đang có chunk được tạo lại. Chờ hoàn tất và làm mới trạng thái trước khi rebuild để tránh ghép file cũ.")
                                    if st.button("Tạo lại riêng chunk này", type="primary", disabled=has_active_regen, key=f"tts_regen_chunk_{production['id']}_{chunk_id}"):
                                        try:
                                            client.regenerate_chunk(
                                                production["job_id"], chunk_id, edited_chunk_text,
                                                delivery_instruction=edited_direction)
                                            st.session_state[review_key] = client.review_chunks(production["job_id"])
                                            st.success("Đã gửi yêu cầu tạo lại chunk. Làm mới trạng thái để theo dõi.")
                                            st.rerun()
                                        except Exception as exc:
                                            st.error(f"Không tạo lại được chunk: {exc}")
                                    chapter_index = selected_chunk.get("chapter_index")
                                    col_rebuild_chapter, col_rebuild_full = st.columns(2)
                                    with col_rebuild_chapter:
                                        if chapter_index is not None and st.button(
                                            "Rebuild chapter này", disabled=has_active_regen, key=f"tts_rebuild_chapter_{production['id']}_{chapter_index}"):
                                            try:
                                                result = client.rebuild_chapter(production["job_id"], int(chapter_index))
                                                chapter_result = result.get("chapter") or {}
                                                chapter_ext = Path(chapter_result.get("relative_path") or "chapter.mp3").suffix.lstrip(".") or "mp3"
                                                chapter_target = APP_DIR / "data" / "audio_productions" / f"story_{audio_story_id}" / f"production_{production['id']}_chapter_{chapter_index}.{chapter_ext}"
                                                client.download_static_audio(production["job_id"], chapter_result.get("file_url"), chapter_target)
                                                meta.setdefault("rebuilt_chapters", {})[str(chapter_index)] = chapter_target.relative_to(APP_DIR / "data").as_posix()
                                                update_audio_production(production["id"], metadata=meta)
                                                st.success("Đã rebuild và tải chapter mới về Story Factory.")
                                                st.audio(chapter_target.read_bytes(), format="audio/mpeg" if chapter_ext == "mp3" else f"audio/{chapter_ext}")
                                                st.download_button("Tải chapter đã rebuild", chapter_target.read_bytes(), file_name=chapter_target.name, key=f"tts_download_rebuilt_chapter_{production['id']}_{chapter_index}")
                                            except Exception as exc:
                                                st.error(f"Rebuild chapter thất bại: {exc}")
                                    with col_rebuild_full:
                                        if st.button("Rebuild Full Story", disabled=has_active_regen, key=f"tts_rebuild_full_{production['id']}"):
                                            try:
                                                result = client.rebuild_full_story(production["job_id"])
                                                full_result = result.get("full_story") or {}
                                                full_ext = Path(full_result.get("relative_path") or "full_story.mp3").suffix.lstrip(".") or "mp3"
                                                full_target = APP_DIR / "data" / "audio_productions" / f"story_{audio_story_id}" / f"production_{production['id']}_full_story.{full_ext}"
                                                client.download_static_audio(production["job_id"], full_result.get("file_url"), full_target)
                                                meta["rebuilt_full_story_path"] = full_target.relative_to(APP_DIR / "data").as_posix()
                                                update_audio_production(production["id"], metadata=meta)
                                                st.success("Đã rebuild và tải Full Story mới về Story Factory.")
                                                st.audio(full_target.read_bytes(), format="audio/mpeg" if full_ext == "mp3" else f"audio/{full_ext}")
                                                st.download_button("Tải Full Story đã rebuild", full_target.read_bytes(), file_name=full_target.name, key=f"tts_download_rebuilt_full_{production['id']}")
                                            except Exception as exc:
                                                st.error(f"Rebuild Full Story thất bại: {exc}")

with style_tab:
    st.subheader("Global Style Engine")
    st.caption("SHA-256: " + style_hash)
    st.markdown(style)


with benchmark_tab:
    st.subheader("AI Benchmark Studio")
    st.caption("Chạy 3 model trên cùng một đề bài. Kết quả heuristic chỉ là điểm sơ bộ, không phải đánh giá văn học khách quan.")
    keys = load_keys()
    keys.setdefault("gemini", load_api_key())
    premise_b = st.text_area("Đề bài / premise", height=120, key="benchmark_premise")
    genre_b = st.selectbox("Thể loại", ["Tiên hiệp", "Fantasy", "Trinh thám", "Kinh dị", "Tình cảm", "Đời sống", "Phiêu lưu", "Khác"], key="benchmark_genre")
    mode_b = st.radio("Chế độ benchmark", [
        "Cùng outline, cùng chương · So sánh năng lực viết",
        "Sáng tác độc lập · So sánh năng lực sáng tạo"
    ], key="benchmark_mode")
    mode_key = "same_outline" if mode_b.startswith("Cùng") else "independent"
    st.markdown("#### Chọn 3 model")
    provider_ids = list(PROVIDERS.keys())
    selected_models = []
    cols = st.columns(3)
    for idx, col in enumerate(cols):
        with col:
            default_provider = ["gemini", "groq", "openrouter"][idx]
            provider_id = st.selectbox(f"Provider {idx+1}", provider_ids,
                index=provider_ids.index(default_provider), key=f"bench_provider_{idx}")
            model_options = PROVIDERS[provider_id]["models"]
            model_id = st.text_input(f"Model ID {idx+1}", value=model_options[0], key=f"bench_model_{idx}_{provider_id}")
            selected_models.append({"provider": provider_id, "model": model_id})
    evaluator_provider = st.selectbox("AI Judge (đánh giá ẩn danh)", provider_ids, index=provider_ids.index("gemini"), key="judge_provider")
    evaluator_model = st.text_input("Model ID đánh giá", value=PROVIDERS[evaluator_provider]["models"][0], key=f"judge_model_{evaluator_provider}")
    evaluator = {"provider": evaluator_provider, "model": evaluator_model}
    st.caption("Ưu tiên free: Gemini Free, Groq, OpenRouter Free và Ollama. Free tier có quota/giới hạn riêng; cần API key của từng dịch vụ. AI Judge là lượt gọi bổ sung.")
    if st.button("🚀 Chạy benchmark 3 AI", type="primary", disabled=not premise_b.strip()):
        try:
            with st.spinner("Đang chạy 3 model tuần tự để tránh quá tải và giới hạn đồng thời..."):
                result = run_benchmark(selected_models, mode_key, premise_b, genre_b, style, keys, evaluator=evaluator)
            st.session_state["latest_benchmark"] = result
            save_benchmark_run(mode_key, premise_b, json.dumps(result, ensure_ascii=False))
        except Exception as exc:
            st.error(f"Benchmark không hoàn tất: {exc}")
    result = st.session_state.get("latest_benchmark")
    if result:
        st.markdown("### Kết quả lần chạy gần nhất")
        st.caption(f"Tổng thời gian: {result['seconds']} giây · Chế độ: {result['mode']}")
        if result.get("setup_error"):
            st.error(f"Không thể tạo outline chung: {result['setup_error']}")
        attempts = result.get("attempts", [])
        if attempts:
            st.markdown("#### Dấu vết từng lượt gọi model")
            st.dataframe([{
                "Giai đoạn": item.get("stage", ""),
                "Provider": item.get("provider", ""),
                "Model": item.get("model", ""),
                "Trạng thái": item.get("status", ""),
                "Thời gian (ms)": item.get("duration_ms", 0),
                "Prompt SHA-256": item.get("prompt_hash", "")[:12],
                "Output SHA-256": (item.get("output_hash") or "")[:12],
                "Usage": "Chưa được provider adapter cung cấp" if item.get("usage") is None else json.dumps(item["usage"]),
                "Cost": "Chưa được provider adapter cung cấp" if item.get("cost") is None else json.dumps(item["cost"]),
            } for item in attempts], use_container_width=True, hide_index=True)
        if result.get("evaluation"):
            st.markdown("#### Đánh giá so sánh từ AI Judge")
            st.markdown(result["evaluation"])
        successful = [r for r in result["results"] if r["status"] == "success"]
        if successful:
            rows = []
            for item in successful:
                metrics = item["metrics"]
                rows.append({"Provider": item["provider"], "Model": item["model"],
                    "Điểm sơ bộ": metrics["total"], "Số từ": metrics["word_count"],
                    "Thời gian (s)": item["seconds"]})
            st.dataframe(rows, use_container_width=True, hide_index=True)
            for item in successful:
                with st.expander(f"{item['provider']} · {item['model']} — {item['metrics']['total']}/100"):
                    st.json(item["metrics"])
                    st.markdown(item["content"])
                    st.download_button("Tải bản truyện (.md)", item["content"],
                        file_name=f"benchmark-{item['provider']}-{item['model'].replace('/', '-')}.md")
        for item in result["results"]:
            if item["status"] == "error":
                st.error(f"{item['provider']} / {item['model']}: {item['error']}")
    with st.expander("Lịch sử benchmark đã lưu"):
        for run in list_benchmark_runs():
            attempts = list_benchmark_attempts(run["id"])
            st.markdown(f"**#{run['id']} · {run['mode']} · {run['created_at']}**")
            st.caption(run["premise"][:200])
            if attempts:
                st.dataframe([{
                    "Giai đoạn": item["stage"], "Provider": item["provider_id"],
                    "Model": item["model_id"], "Trạng thái": item["status"],
                    "Thời gian (ms)": item["duration_ms"],
                    "Prompt hash": item["prompt_hash"][:12],
                    "Output hash": item["output_hash"][:12],
                } for item in attempts], use_container_width=True, hide_index=True)
            else:
                st.caption("Lượt chạy cũ chưa có dữ liệu provenance chi tiết.")


with usage_tab:
    st.subheader("AI Usage · Theo dõi mức sử dụng")
    st.caption(
        "Tổng hợp telemetry từ các lượt sáng tác và benchmark đã lưu. "
        "Chỉ hiển thị token do provider báo cáo; không ước tính chi phí khi thiếu dữ liệu billing."
    )
    with st.spinner("Đang tổng hợp lịch sử AI..."):
        generation_rows = list_generation_records(limit=10000)
        benchmark_attempt_rows = []
        for saved_run in list_benchmark_runs(limit=1000):
            benchmark_attempt_rows.extend(list_benchmark_attempts(saved_run["id"]))
        usage_report = summarize_usage(generation_rows, benchmark_attempt_rows)
    totals = usage_report["totals"]
    metric_cols = st.columns(4)
    metric_cols[0].metric("Tổng lượt gọi", f'{totals["calls"]:,}')
    metric_cols[1].metric("Lượt thành công", f'{totals["success"]:,}')
    metric_cols[2].metric("Tổng token đã báo cáo", f'{totals["total_tokens"]:,}')
    metric_cols[3].metric("Lượt thiếu usage", f'{totals["usage_unavailable"]:,}')
    detail_cols = st.columns(3)
    detail_cols[0].metric("Input tokens", f'{totals["input_tokens"]:,}')
    detail_cols[1].metric("Output tokens", f'{totals["output_tokens"]:,}')
    detail_cols[2].metric("Thời gian xử lý", f'{totals["duration_ms"] / 1000:,.1f} giây')
    st.caption(
        f'Lượt lỗi: {totals["errors"]:,}. Dữ liệu hiện có không cung cấp chi phí thực tế đồng nhất; '
        "các trường cost chưa được quy đổi hoặc suy đoán."
    )
    if usage_report["by_model_task"]:
        st.markdown("#### Chi tiết theo provider / model / tác vụ")
        st.dataframe([{
            "Provider": item["provider"],
            "Model": item["model"],
            "Tác vụ": item["task"],
            "Lượt gọi": item["calls"],
            "Thành công": item["success"],
            "Lỗi": item["errors"],
            "Input tokens": item["input_tokens"],
            "Output tokens": item["output_tokens"],
            "Tổng tokens": item["total_tokens"],
            "Thiếu usage": item["usage_unavailable"],
            "Thời gian (giây)": round(item["duration_ms"] / 1000, 1),
        } for item in usage_report["by_model_task"]], use_container_width=True, hide_index=True)
    else:
        st.info("Chưa có lịch sử AI. Hãy tạo outline/chapter hoặc chạy benchmark để bắt đầu ghi nhận.")
    with st.expander("Giới hạn và cách hiểu dữ liệu"):
        st.markdown(
            "- Token chỉ được cộng khi provider trả metadata usage; lượt không có metadata được đếm riêng.\n"
            "- Benchmark và sáng tác được tách theo loại tác vụ, tránh gộp nhầm stage.\n"
            "- Chi phí tiền tệ chưa được tính vì các provider không trả billing metadata theo cùng một chuẩn.\n"
            "- Bảng này đọc dữ liệu local trong SQLite; không gửi lịch sử sang dịch vụ phân tích bên ngoài."
        )
