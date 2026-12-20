import streamlit as st
from storyfactory.core import create_project, diagnose, list_projects, load_style
st.set_page_config(page_title='Story Factory', page_icon='📚', layout='wide')
st.title('📚 Story Factory')
st.caption('Local-first workspace · Global Style Engine v1.0')
style, style_hash = load_style()
home, new, bible, check = st.tabs(['Tổng quan','Dự án mới','Global Style','Kiểm tra văn bản'])
with home:
    projects = list_projects(); a,b = st.columns(2); a.metric('Tổng dự án',len(projects)); b.metric('Style Bible','v1.0')
    if projects: st.dataframe([{'Tên dự án':p['name'],'Thể loại':p['genre'],'Ngày tạo':p['created_at'][:10]} for p in projects], use_container_width=True, hide_index=True)
    else: st.info('Chưa có dự án. Tạo dự án đầu tiên trong tab Dự án mới.')
with new:
    with st.form('new_project', clear_on_submit=True):
        name=st.text_input('Tên dự án'); genre=st.selectbox('Thể loại',['Trinh thám','Kinh dị','Fantasy','Tình cảm','Đời sống','Lịch sử','Khác']); premise=st.text_area('Ý tưởng / premise',height=140); submitted=st.form_submit_button('Tạo dự án',type='primary')
    if submitted:
        if not name.strip(): st.error('Vui lòng nhập tên dự án.')
        else: st.success(f'Đã tạo dự án #{create_project(name,genre,premise)}; đã lưu snapshot Global Style Bible v1.0.')
with bible:
    st.caption('SHA-256: '+style_hash); st.markdown(style)
with check:
    sample=st.text_area('Dán đoạn truyện cần kiểm tra',height=260)
    if st.button('Phân tích',type='primary'):
        result=diagnose(sample); x,y=st.columns(2); x.metric('Số từ (ước tính)',result['word_count']); y.metric('Số câu',result['sentence_count'])
        for note in result['notes']: st.warning(note)
        if not result['notes']: st.success('Không phát hiện cảnh báo heuristic cơ bản.')
        st.caption('Chẩn đoán heuristic sơ bộ, chưa phải điểm phong cách cuối cùng.')
