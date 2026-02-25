import streamlit as st
import streamlit.components.v1 as components
from modules.resume_parser import ResumeParser
from modules.question_generator import QuestionGenerator
from modules.answer_handler import AnswerHandler, VoiceCallbackHandler
from modules.answer_evaluator import AnswerEvaluator
from modules.history_manager import HistoryManager
from config import Config
import time
import json

# 页面配置
st.set_page_config(
    page_title=Config.APP_TITLE,
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 自定义CSS样式
def apply_custom_css():
    st.markdown(f"""
    <style>
    /* 主题色 */
    :root {{
        --primary-color: {Config.THEME_COLOR};
        --background-color: {Config.BACKGROUND_COLOR};
        --text-color: {Config.TEXT_COLOR};
    }}
    
    /* 主体背景 */
    .stApp {{
        background-color: var(--background-color);
    }}
    
    /* 标题样式 */
    h1, h2, h3 {{
        color: var(--primary-color) !important;
    }}
    
    /* 按钮样式 */
    .stButton > button {{
        background-color: var(--primary-color) !important;
        color: white !important;
        border: none !important;
        border-radius: 8px !important;
        padding: 10px 20px !important;
    }}
    
    .stButton > button:hover {{
        background-color: #357abd !important;
    }}
    
    /* 输入框样式 */
    .stTextInput > div > div > input {{
        border-color: var(--primary-color) !important;
    }}
    
    /* 文本区域样式 */
    .stTextArea > div > div > textarea {{
        border-color: var(--primary-color) !important;
    }}
    
    /* 卡片样式 */
    .card {{
        background: white;
        border-radius: 12px;
        padding: 20px;
        margin: 10px 0;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        border-left: 4px solid var(--primary-color);
    }}
    
    /* 进度条样式 */
    .stProgress > div > div > div {{
        background-color: var(--primary-color) !important;
    }}
    
    /* 侧边栏样式 */
    .sidebar .sidebar-content {{
        background-color: #f0f8ff;
    }}
    
    /* 响应式设计 */
    @media (max-width: 768px) {{
        .stApp {{
            padding: 10px;
        }}
    }}
    </style>
    """, unsafe_allow_html=True)

class InterviewAssistantApp:
    def __init__(self):
        # 初始化各模块
        self.resume_parser = ResumeParser()
        self.question_generator = QuestionGenerator()
        self.answer_handler = AnswerHandler()
        self.evaluator = AnswerEvaluator()
        self.history_manager = HistoryManager()
        
        # 初始化会话状态
        if 'current_session' not in st.session_state:
            st.session_state.current_session = None
        if 'current_question' not in st.session_state:
            st.session_state.current_question = None
        if 'resume_data' not in st.session_state:
            st.session_state.resume_data = None
        if 'interview_history' not in st.session_state:
            st.session_state.interview_history = []
        if 'is_recording' not in st.session_state:
            st.session_state.is_recording = False
    
    def run(self):
        """运行主应用"""
        apply_custom_css()
        
        # 显示标题
        st.title("💼 智能面试助手")
        st.markdown("---")
        
        # 创建标签页
        tab1, tab2, tab3, tab4 = st.tabs(["📝 简历上传", "🎯 面试练习", "📊 答案评估", "📚 历史记录"])
        
        with tab1:
            self.render_resume_upload()
        
        with tab2:
            self.render_interview_practice()
        
        with tab3:
            self.render_answer_evaluation()
        
        with tab4:
            self.render_history()
        
        # 侧边栏
        self.render_sidebar()
    
    def render_resume_upload(self):
        """渲染简历上传界面"""
        st.header("📝 简历上传与解析")
        st.info("💡 请先上传您的简历文件，然后点击解析按钮进行智能分析")
        st.markdown('<div class="card">', unsafe_allow_html=True)
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            uploaded_file = st.file_uploader(
                "📁 选择简历文件",
                type=['pdf', 'docx', 'txt'],
                help="支持PDF、Word、TXT格式"
            )
            
            # 显示文件选择状态
            if uploaded_file:
                st.success(f"✅ 已选择文件: {uploaded_file.name}")
                st.caption(f"文件大小: {uploaded_file.size} bytes")
            else:
                st.warning("⚠️ 请先选择简历文件")
        
        with col2:
            st.markdown("<br>", unsafe_allow_html=True)
            parse_button = st.button("🔍 智能解析简历", type="primary", disabled=not uploaded_file)
            
            if parse_button and uploaded_file:
                self.handle_resume_upload(uploaded_file)
            elif parse_button and not uploaded_file:
                st.warning("请先选择简历文件")
        
        # 显示解析结果
        if st.session_state.resume_data:
            self.display_resume_info(st.session_state.resume_data)
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def handle_resume_upload(self, uploaded_file):
        """处理简历上传"""
        try:
            # 保存临时文件
            import tempfile
            import os
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_file.name.split('.')[-1]}") as tmp_file:
                tmp_file.write(uploaded_file.getvalue())
                temp_path = tmp_file.name
            
            # 解析简历
            with st.spinner("正在解析简历..."):
                resume_data = self.resume_parser.parse_resume(temp_path)
                st.session_state.resume_data = resume_data
                
                # 创建新的面试会话
                session_id = self.history_manager.create_session(
                    candidate_name="候选人",
                    target_position=resume_data.get('target_position', '未指定'),
                    resume_summary=json.dumps(resume_data, ensure_ascii=False)[:200]
                )
                st.session_state.current_session = session_id
                
                st.success("简历解析成功！")
            
            # 清理临时文件
            os.unlink(temp_path)
            
        except Exception as e:
            st.error(f"简历解析失败: {str(e)}")
    
    def display_resume_info(self, resume_data):
        """显示简历信息"""
        st.subheader("📋 简历解析结果")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("**🎯 求职目标:**")
            st.info(resume_data.get('target_position', '未指定'))
            
            st.markdown("**🎓 教育背景:**")
            for edu in resume_data.get('education', []):
                st.success(edu)
        
        with col2:
            st.markdown("**🔧 技能栈:**")
            skills = resume_data.get('skills', [])
            if skills:
                st_tags = " ".join([f"`{skill}`" for skill in skills[:5]])
                st.markdown(st_tags)
            
            st.markdown("**💼 工作经历:**")
            work_experience = resume_data.get('work_experience', [])
            if work_experience:
                for i, exp in enumerate(work_experience, 1):
                    with st.expander(f"第{i}段工作经历"):
                        st.markdown(f"**公司:** {exp.get('company', '未知')}")
                        st.markdown(f"**职位:** {exp.get('position', '未知')}")
                        st.markdown(f"**时间段:** {exp.get('period', '未知')}")
                        
                        responsibilities = exp.get('responsibilities', [])
                        if responsibilities:
                            st.markdown("**工作职责:**")
                            for resp in responsibilities:
                                st.markdown(f"• {resp}")
                        
                        achievements = exp.get('achievements', [])
                        if achievements:
                            st.markdown("**主要成就:**")
                            for ach in achievements:
                                st.markdown(f"• {ach}")
            else:
                st.info("暂无工作经历信息")
    
    def render_interview_practice(self):
        """渲染面试练习界面"""
        st.header("面试练习")
        
        if not st.session_state.resume_data:
            st.warning("请先上传并解析简历")
            return
        
        # 面试控制面板
        st.markdown('<div class="card">', unsafe_allow_html=True)
        col1, col2, col3 = st.columns([2, 1, 1])
        
        with col1:
            if st.button("🎲 生成面试题", type="primary", key="generate_btn"):
                self.generate_next_question()
        
        with col2:
            if st.button("⏹️ 结束面试"):
                self.end_interview()
        
        with col3:
            if st.button("🔄 重置题目"):
                self.reset_questions()
        
        st.markdown('</div>', unsafe_allow_html=True)
        
        # 显示当前问题
        if st.session_state.current_question:
            self.display_current_question()
            self.render_answer_input()
    
    def generate_next_question(self):
        """生成下一个面试问题"""
        try:
            with st.spinner("正在生成面试题..."):
                question = self.question_generator.generate_interview_question(
                    st.session_state.resume_data
                )
                st.session_state.current_question = question
                st.success("新问题已生成！")
        except Exception as e:
            st.error(f"问题生成失败: {str(e)}")
    
    def display_current_question(self):
        """显示当前面试问题"""
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.subheader("❓ 面试问题")
        st.markdown(f"### {st.session_state.current_question}")
        st.markdown('</div>', unsafe_allow_html=True)
    
    def render_answer_input(self):
        """渲染答案输入界面"""
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.subheader("✍️ 你的回答")
        
        # 文字输入选项卡
        text_tab, voice_tab = st.tabs(["⌨️ 文字输入", "🎤 语音输入"])
        
        with text_tab:
            answer_text = st.text_area(
                "请输入你的回答:",
                height=150,
                placeholder="在这里输入你的详细回答..."
            )
            
            if st.button("📤 提交文字答案", key="submit_text"):
                if answer_text.strip():
                    self.submit_answer(answer_text, "text")
                else:
                    st.warning("请输入回答内容")
        
        with voice_tab:
            st.info("语音输入功能需要浏览器支持和麦克风权限")
            
            if not st.session_state.is_recording:
                if st.button("⏺️ 开始录音", key="start_record"):
                    self.start_voice_recording()
            else:
                if st.button("⏹️ 停止录音", key="stop_record"):
                    self.stop_voice_recording()
            
            # 显示录音状态
            if st.session_state.is_recording:
                st.progress(50)
                st.caption("正在录音中...")
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def start_voice_recording(self):
        """开始语音录制"""
        try:
            success, message = self.answer_handler.start_voice_recording(
                callback=self.voice_callback
            )
            if success:
                st.session_state.is_recording = True
                st.info(message)
            else:
                st.error(message)
        except Exception as e:
            st.error(f"录音启动失败: {str(e)}")
    
    def stop_voice_recording(self):
        """停止语音录制并转录"""
        try:
            self.answer_handler.stop_voice_recording()
            st.session_state.is_recording = False
            
            with st.spinner("正在转录音频..."):
                answer_data = self.answer_handler.transcribe_voice_answer()
                self.submit_answer(answer_data['content'], "voice")
                
        except Exception as e:
            st.error(f"语音处理失败: {str(e)}")
    
    def voice_callback(self, event, data=None):
        """语音录制回调"""
        if event == "recording_complete":
            st.session_state.is_recording = False
            st.experimental_rerun()
    
    def submit_answer(self, answer_content, answer_type):
        """提交答案"""
        try:
            # 处理答案
            if answer_type == "text":
                answer_data = self.answer_handler.submit_text_answer(answer_content)
            else:
                answer_data = {
                    "answer_type": "voice",
                    "content": answer_content,
                    "word_count": len(answer_content)
                }
            
            # 评估答案 - 添加加载状态
            with st.spinner("🤖 正在智能分析您的回答..."):
                evaluation = self.evaluator.evaluate_answer(
                    st.session_state.current_question,
                    answer_content,
                    st.session_state.resume_data
                )
            
            # 保存记录
            self.history_manager.save_interview_record(
                st.session_state.current_session,
                st.session_state.current_question,
                answer_data,
                evaluation,
                st.session_state.resume_data
            )
            
            # 添加到历史记录
            record = {
                "question": st.session_state.current_question,
                "answer": answer_data,
                "evaluation": evaluation,
                "timestamp": time.time()
            }
            st.session_state.interview_history.append(record)
            
            st.success("答案提交成功！请查看评估结果")
            
            # 清空当前问题
            st.session_state.current_question = None
            
        except Exception as e:
            st.error(f"答案提交失败: {str(e)}")
    
    def render_answer_evaluation(self):
        """渲染答案评估界面"""
        st.header("答案评估")
        
        if not st.session_state.interview_history:
            st.info("还没有面试记录，请先进行面试练习")
            return
        
        # 显示最新记录
        latest_record = st.session_state.interview_history[-1]
        self.display_evaluation_result(latest_record)
    
    def display_evaluation_result(self, record):
        """显示评估结果"""
        st.markdown('<div class="card">', unsafe_allow_html=True)
        
        # 基本信息
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("总体评分", f"{record['evaluation']['overall_score']}/10")
        with col2:
            st.metric("回答类型", record['answer']['answer_type'])
        with col3:
            st.metric("字数统计", record['answer']['word_count'])
        
        # 详细评价
        st.subheader("📝 详细评价")
        
        eval_details = record['evaluation']
        
        tab1, tab2, tab3 = st.tabs(["🌟 优点", "⚠️ 不足", "💡 建议"])
        
        with tab1:
            for strength in eval_details.get('strengths', []):
                st.success(f"• {strength}")
        
        with tab2:
            for weakness in eval_details.get('weaknesses', []):
                st.warning(f"• {weakness}")
        
        with tab3:
            for suggestion in eval_details.get('improvement_suggestions', []):
                st.info(f"• {suggestion}")
        
        # 最佳实践
        st.subheader("🏆 最佳实践")
        for practice in eval_details.get('best_practices', []):
            st.markdown(f"- {practice}")
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def render_history(self):
        """渲染历史记录界面"""
        st.header("历史记录")
        
        if not st.session_state.current_session:
            st.info("还没有面试会话记录")
            return
        
        # 获取会话历史
        history = self.history_manager.get_session_history(st.session_state.current_session)
        
        if not history:
            st.info("该会话暂无记录")
            return
        
        # 显示统计信息
        session_info = self.history_manager.get_session_info(st.session_state.current_session)
        if session_info:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("总题数", session_info['total_questions'])
            with col2:
                st.metric("平均分", f"{session_info['avg_score']}/10")
            with col3:
                st.metric("会话ID", session_info['session_id'][:8] + "...")
        
        # 显示详细记录
        st.subheader("详细记录")
        for i, record in enumerate(history, 1):
            with st.expander(f"第{i}题 - {record['timestamp'][:19]}"):
                st.markdown(f"**问题:** {record['question']}")
                st.markdown(f"**回答:** {record['answer']}")
                st.markdown(f"**评分:** {record['overall_score']}/10")
    
    def render_sidebar(self):
        """渲染侧边栏"""
        with st.sidebar:
            st.image("https://img.icons8.com/color/96/000000/interview.png", width=80)
            st.title("面试助手")
            
            # 会话信息
            if st.session_state.current_session:
                st.subheader("当前会话")
                st.code(st.session_state.current_session[:12] + "...")
            
            # 快捷操作
            st.subheader("快捷操作")
            if st.button("📊 查看统计"):
                self.show_statistics()
            
            if st.button("💾 导出记录"):
                self.export_records()
            
            # 应用信息
            st.subheader("应用信息")
            st.info(f"版本: {Config.APP_VERSION}")
            st.caption("Powered by Streamlit & 通义千问")
    
    def show_statistics(self):
        """显示统计信息"""
        st.sidebar.subheader("📊 统计数据")
        stats = self.history_manager.get_statistics(7)
        if stats:
            for stat in stats[:5]:
                st.sidebar.markdown(f"**{stat['date']}**")
                st.sidebar.caption(f"会话: {stat['sessions']}, 平均分: {stat['avg_score']}")
    
    def export_records(self):
        """导出记录"""
        if st.session_state.current_session:
            export_data = self.history_manager.export_session_data(st.session_state.current_session)
            st.sidebar.download_button(
                label="📥 下载JSON",
                data=export_data,
                file_name=f"interview_{st.session_state.current_session[:8]}.json",
                mime="application/json"
            )
    
    def reset_questions(self):
        """重置题目池"""
        self.question_generator.reset_question_pool()
        st.session_state.current_question = None
        st.success("题目池已重置")
    
    def end_interview(self):
        """结束面试"""
        st.session_state.current_session = None
        st.session_state.current_question = None
        st.session_state.interview_history = []
        st.success("面试已结束")

# 运行应用
if __name__ == "__main__":
    Config.init_app()
    app = InterviewAssistantApp()
    app.run()