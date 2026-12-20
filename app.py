import json
import streamlit as st

from storyfactory.core import (
    create_project, create_story, get_project, get_story, list_chapters, list_projects,
    list_stories, load_api_key, load_style, save_api_key, save_chapter,
    update_story_analysis, update_story_outline, update_story_source,
)
from storyfactory.writer import analyze_source, create_short_version, generate_outline, summarize_chapter, write_chapter

st.set_page_config(page_title="Story Factory", page_icon="📚", layout="wide")
st.title("📚 Story Factory")
st.caption("AI Story Production · Tiếng Việt · Global Style Engine v1.0")
style, style_hash = load_style()

with st.sidebar:
    st.header("Gemini AI")
    api_key = st.text_input("Gemini API Key", value=load_api_key(), type="password")
    if st.button("Lưu API Key", use_container_width=True):
        if api_key.strip():
            save_api_key(api_key)
            st.success("Đã lưu cục bộ.")
        else:
            st.warning("Hãy nhập API key.")
    st.caption("Model mặc định: gemini-3.8-flash")
    st.caption("Key lưu dạng văn bản trong data/gemini_api_key.txt. Không chia sẻ thư mục data/.")

writer_tab, source_tab, manuscript_tab, style_tab = st.tabs(
    ["✍️ Sáng tác truyện", "📚 Nguồn & phân tích", "🎧 Bản Full / Short", "Global Style"]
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
            else:
                pid = create_project(pname, genre, premise_new)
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
        if st.button("Tạo bản thảo", type="primary", disabled=not api_key.strip()):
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
    st.subheader("Nguồn tham khảo → phân tích → outline")
    stories = list_stories()
    if not stories:
        st.info("Tạo dự án và bản thảo trước.")
    else:
        labels = [f"#{s['id']} · {s['title']}" for s in stories]
        selected = st.selectbox("Bản thảo", labels, key="source_story")
        story_id = stories[labels.index(selected)]["id"]
        story = get_story(story_id)
        source_text = st.text_area("Dán transcript / nội dung nguồn / ghi chú", value=story["source_text"], height=220,
                                   help="Bản đầu nhận văn bản dán vào. Nhập URL và tự động chuyển audio thành transcript sẽ bổ sung sau.")
        if st.button("Lưu nguồn"):
            update_story_source(story_id, source_text)
            st.success("Đã lưu nguồn.")
        if st.button("Phân tích nguồn bằng Gemini", type="primary", disabled=not api_key.strip()):
            try:
                update_story_source(story_id, source_text)
                result = analyze_source(source_text, story["mode"], style, api_key)
                update_story_analysis(story_id, result)
                st.success("Phân tích hoàn tất.")
                st.rerun()
            except Exception as exc:
                st.error(f"Phân tích thất bại: {exc}")
        if story["source_analysis"]:
            st.markdown("#### Phân tích")
            st.markdown(story["source_analysis"])
        project = get_project(story["project_id"])
        premise = st.text_area("Premise tạo outline", value=st.session_state.get(f"premise_for_{story_id}", project["premise"]), height=100)
        count = int(st.session_state.get(f"chapters_for_{story_id}", 8))
        if st.button("Tạo outline bằng Gemini", type="primary", disabled=not api_key.strip()):
            try:
                outline = generate_outline(premise, project["genre"], story["mode"], story["source_analysis"],
                                           style, api_key, chapter_count=count)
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
            if st.button("Viết chương bằng Gemini", type="primary", disabled=not api_key.strip()):
                try:
                    previous = [saved[n]["summary"] for n in sorted(saved) if n < number]
                    content = write_chapter(outline, number, previous, style, api_key, target_words=int(target))
                    summary = summarize_chapter(content, api_key)
                    spec = next(c for c in outline["chapters"] if int(c["number"]) == number)
                    save_chapter(story_id, number, spec["title"], summary, content)
                    st.success(f"Đã lưu chương {number}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Viết chương thất bại: {exc}")
            if number in saved:
                st.markdown(saved[number]["content"])
            if chapters:
                st.progress(len(chapters) / len(outline["chapters"]))
                st.caption(f"Đã viết {len(chapters)}/{len(outline['chapters'])} chương.")
                full = "\n\n".join(c["content"] for c in chapters)
                st.download_button("Tải bản Full (.md)", full, file_name=f"story-{story_id}-full.md")
                if st.button("Rút gọn bản Full thành Short (<10 phút)", type="primary", disabled=not api_key.strip()):
                    try:
                        st.session_state[f"short_{story_id}"] = create_short_version(full, api_key)
                    except Exception as exc:
                        st.error(f"Rút gọn thất bại: {exc}")
                short = st.session_state.get(f"short_{story_id}")
                if short:
                    st.markdown("#### Bản Short")
                    st.markdown(short)
                    st.download_button("Tải bản Short (.md)", short, file_name=f"story-{story_id}-short.md")
    else:
        st.info("Chưa có bản thảo.")

with style_tab:
    st.subheader("Global Style Engine")
    st.caption("SHA-256: " + style_hash)
    st.markdown(style)
