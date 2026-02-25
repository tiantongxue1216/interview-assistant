"""
简化版面试助手 - 快速演示版本
"""

import streamlit as st
import json
import time
import random
from datetime import datetime
import tempfile
import os
from modules.resume_parser import ResumeParser

# 简化配置
THEME_COLOR = "#4A90E2"
BACKGROUND_COLOR = "#F8FBFF"

def apply_simple_css():
    """应用简化版CSS"""
    st.markdown(f"""
    <style>
    .stApp {{
        background-color: {BACKGROUND_COLOR};
    }}
    h1, h2, h3 {{
        color: {THEME_COLOR} !important;
    }}
    .stButton > button {{
        background-color: {THEME_COLOR} !important;
        color: white !important;
    }}
    .card {{
        background: white;
        border-radius: 12px;
        padding: 20px;
        margin: 10px 0;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        border-left: 4px solid {THEME_COLOR};
    }}
    </style>
    """, unsafe_allow_html=True)

class SimpleInterviewAssistant:
    def __init__(self):
        # 初始化会话状态
        if 'current_question' not in st.session_state:
            st.session_state.current_question = None
        if 'interview_history' not in st.session_state:
            st.session_state.interview_history = []
        if 'uploaded_resume' not in st.session_state:
            st.session_state.uploaded_resume = None
        if 'resume_data' not in st.session_state:
            st.session_state.resume_data = None
        
        # 初始化简历解析器
        self.resume_parser = ResumeParser()
    
    def handle_resume_upload(self, uploaded_file):
        """处理简历上传和解析"""
        try:
            # 保存临时文件
            with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_file.name.split('.')[-1]}") as tmp_file:
                tmp_file.write(uploaded_file.getvalue())
                temp_path = tmp_file.name
            
            # 解析简历
            with st.spinner("正在解析简历..."):
                resume_data = self.resume_parser.parse_resume(temp_path)
                st.session_state.resume_data = resume_data
                st.session_state.uploaded_resume = uploaded_file.name
                
                st.success("✅ 简历解析成功！")
                st.info(f"已识别目标职位: {resume_data.get('target_position', '未指定')}")
            
            # 清理临时文件
            os.unlink(temp_path)
            
            return True
            
        except Exception as e:
            st.error(f"简历解析失败: {str(e)}")
            return False
    
    def generate_sample_question(self):
        """生成示例问题"""
        sample_questions = [
            "请介绍一下你在最近项目中遇到的技术挑战以及解决方案。",
            "你如何理解和实践微服务架构？",
            "在团队协作中，你如何确保代码质量和项目进度？",
            "请分享一次你优化系统性能的成功经验。",
            "你对新技术的学习方法是什么？举个具体例子。"
        ]
        return random.choice(sample_questions)
    
    def evaluate_sample_answer(self, answer):
        """评估示例答案"""
        # 简单的评分逻辑
        word_count = len(answer.strip())
        score = min(word_count / 20, 10)  # 基于字数评分
        
        return {
            "overall_score": round(score, 1),
            "strengths": ["回答内容完整", "表达清晰"],
            "weaknesses": ["可以增加更多技术细节"],
            "improvement_suggestions": [
                "建议结合具体的项目经验",
                "可以量化成果和影响",
                "增加技术实现细节"
            ],
            "best_practices": [
                "使用STAR法则组织回答",
                "提供具体的数据支撑",
                "展现解决问题的思路"
            ]
        }
    
    def run(self):
        """运行简化版应用"""
        apply_simple_css()
        
        st.title("💼 智能面试助手 (演示版)")
        st.markdown("---")
        
        # 创建标签页
        tab1, tab2, tab3, tab4 = st.tabs(["📁 简历上传", "🎯 面试练习", "📊 答案评估", "📚 历史记录"])
        
        with tab1:
            self.render_resume_upload()
        
        with tab2:
            self.render_interview_practice()
        
        with tab3:
            self.render_evaluation()
        
        with tab4:
            self.render_history()
        
        # 侧边栏
        self.render_sidebar()
    
    def render_resume_upload(self):
        """渲染简历上传界面"""
        st.header("📝 简历上传与解析")
        st.info("💡 请先上传您的简历文件，系统将智能解析其中的关键信息")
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
                if self.handle_resume_upload(uploaded_file):
                    st.rerun()
            elif parse_button and not uploaded_file:
                st.warning("请先选择简历文件")
        
        # 显示解析结果
        if st.session_state.resume_data:
            self.display_parsed_resume(st.session_state.resume_data)
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def display_parsed_resume(self, resume_data):
        """显示解析后的简历信息"""
        st.subheader("📋 解析结果")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown(f"**🎯 目标职位:** {resume_data.get('target_position', '未指定')}")
            st.markdown("**🔧 技能栈:**")
            skills = resume_data.get('skills', [])
            if skills:
                st_tags = " ".join([f"`{skill}`" for skill in skills[:8]])
                st.markdown(st_tags)
            
            st.markdown("**🎓 教育背景:**")
            education = resume_data.get('education', [])
            for edu in education[:2]:
                st.success(edu)
        
        with col2:
            st.markdown("**💼 工作经验:**")
            work_exp = resume_data.get('work_experience', [])
            for exp in work_exp[:3]:
                st.info(exp)
            
            st.markdown("**🚀 项目经验:**")
            projects = resume_data.get('project_experience', [])
            for proj in projects[:2]:
                st.warning(proj)
    
    def render_interview_practice(self):
        """渲染面试练习界面"""
        st.header("面试练习")
        
        # 检查是否已上传简历
        if not st.session_state.resume_data:
            st.warning("⚠️ 请先在'简历上传'标签页上传并解析简历")
            st.info("系统需要根据您的简历内容生成个性化的面试问题")
            return
        
        st.markdown('<div class="card">', unsafe_allow_html=True)
        
        # 显示当前简历信息
        st.subheader("📋 基于您的简历生成面试题")
        resume = st.session_state.resume_data
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown(f"**目标职位:** {resume.get('target_position', '未指定')}")
            skills = resume.get('skills', [])
            if skills:
                st.markdown("**技能匹配:**")
                st_tags = " ".join([f"`{skill}`" for skill in skills[:5]])
                st.markdown(st_tags)
        
        with col2:
            st.markdown(f"**已上传文件:** {st.session_state.uploaded_resume}")
            work_exp_count = len(resume.get('work_experience', []))
            st.markdown(f"**工作经验条目:** {work_exp_count} 项")
        
        st.markdown("---")
        
        # 面试控制
        col1, col2 = st.columns([1, 1])
        
        with col1:
            if st.button("🎲 生成面试题", type="primary"):
                st.session_state.current_question = self.generate_sample_question()
                st.success("新问题已生成！")
        
        with col2:
            if st.button("🔄 重新生成"):
                st.session_state.current_question = self.generate_sample_question()
                st.info("问题已更新")
        
        # 显示当前问题
        if st.session_state.current_question:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.subheader("❓ 面试问题")
            st.markdown(f"### {st.session_state.current_question}")
            st.markdown('</div>', unsafe_allow_html=True)
            
            # 答案输入
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.subheader("✍️ 你的回答")
            answer = st.text_area(
                "请输入你的回答:",
                height=150,
                placeholder="在这里输入你的详细回答..."
            )
            
            if st.button("📤 提交答案", type="primary"):
                if answer.strip():
                    # 评估答案
                    evaluation = self.evaluate_sample_answer(answer)
                    
                    # 保存记录
                    record = {
                        "question": st.session_state.current_question,
                        "answer": answer,
                        "evaluation": evaluation,
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    }
                    st.session_state.interview_history.append(record)
                    
                    st.success("答案提交成功！请切换到'答案评估'标签页查看结果")
                    st.session_state.current_question = None  # 清空当前问题
                else:
                    st.warning("请输入回答内容")
            
            st.markdown('</div>', unsafe_allow_html=True)
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def render_evaluation(self):
        """渲染评估界面"""
        st.header("答案评估")
        
        if not st.session_state.interview_history:
            st.info("还没有面试记录，请先进行面试练习")
            return
        
        # 显示最新记录
        latest_record = st.session_state.interview_history[-1]
        evaluation = latest_record['evaluation']
        
        st.markdown('<div class="card">', unsafe_allow_html=True)
        
        # 基本评分
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("总体评分", f"{evaluation['overall_score']}/10")
        with col2:
            st.metric("回答字数", len(latest_record['answer']))
        with col3:
            st.metric("评估时间", latest_record['timestamp'])
        
        # 详细评价
        st.subheader("📝 详细评价")
        
        tab1, tab2, tab3 = st.tabs(["🌟 优点", "⚠️ 不足", "💡 建议"])
        
        with tab1:
            for strength in evaluation['strengths']:
                st.success(f"• {strength}")
        
        with tab2:
            for weakness in evaluation['weaknesses']:
                st.warning(f"• {weakness}")
        
        with tab3:
            for suggestion in evaluation['improvement_suggestions']:
                st.info(f"• {suggestion}")
        
        # 最佳实践
        st.subheader("🏆 最佳实践")
        for practice in evaluation['best_practices']:
            st.markdown(f"- {practice}")
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    def render_history(self):
        """渲染历史记录"""
        st.header("历史记录")
        
        if not st.session_state.interview_history:
            st.info("还没有面试记录")
            return
        
        # 统计信息
        total_records = len(st.session_state.interview_history)
        avg_score = sum(r['evaluation']['overall_score'] for r in st.session_state.interview_history) / total_records
        
        col1, col2 = st.columns(2)
        with col1:
            st.metric("总记录数", total_records)
        with col2:
            st.metric("平均分", f"{avg_score:.1f}/10")
        
        # 详细记录
        st.subheader("详细记录")
        for i, record in enumerate(reversed(st.session_state.interview_history), 1):
            with st.expander(f"记录 #{len(st.session_state.interview_history)-i+1} - {record['timestamp']}"):
                st.markdown(f"**问题:** {record['question']}")
                st.markdown(f"**回答:** {record['answer'][:100]}{'...' if len(record['answer']) > 100 else ''}")
                st.markdown(f"**评分:** {record['evaluation']['overall_score']}/10")
    
    def render_sidebar(self):
        """渲染侧边栏"""
        with st.sidebar:
            st.image("https://img.icons8.com/color/96/000000/interview.png", width=80)
            st.title("面试助手")
            st.markdown("---")
            
            # 显示当前状态
            if st.session_state.resume_data:
                st.success("✅ 简历已解析")
                st.caption(f"文件: {st.session_state.uploaded_resume}")
                st.caption(f"职位: {st.session_state.resume_data.get('target_position', '未指定')}")
            else:
                st.warning("⚠️ 请上传简历")
            
            st.markdown("---")
            
            st.subheader("应用查看")
            st.info("这是完整功能演示版本")
            
            st.subheader("核心功能")
            st.markdown("""
            - 📁 简历上传解析
            - 🎯 智能问题生成  
            - ✍️ 文字答题
            - 📊 实时评估
            - 📚 历史记录
            """)
            
            st.subheader("技术特点")
            st.markdown("""
            - AI驱动的简历解析
            - 个性化面试题生成
            - 多维度答案评估
            - 完整数据追踪
            """)

# 运行应用
if __name__ == "__main__":
    app = SimpleInterviewAssistant()
    app.run()