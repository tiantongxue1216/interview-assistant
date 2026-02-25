# 智能面试助手

一个基于AI的智能面试准备工具，帮助求职者更好地准备面试。

## 🌟 功能特点

- **简历智能解析**: 自动识别求职目标、工作经验、技能等关键信息
- **个性化面试题生成**: 根据简历内容生成针对性的面试问题
- **多种答题方式**: 支持文字和语音输入
- **智能答案评估**: 提供详细的评价和改进建议
- **完整历史记录**: 保存所有面试记录和评估结果
- **美观界面设计**: 浅蓝色调，简洁大气的用户体验

## 🚀 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repository-url>
cd interview_assistant

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 文件为 `.env` 并填写您的API密钥：

```bash
cp .env.example .env
```

编辑 `.env` 文件：
```
# 配置阿里通义千问API密钥
QWEN_API_KEY=your_qwen_api_key_here
```

### 3. 启动应用

```bash
# 方法一：使用主程序启动
python main.py

# 方法二：直接启动Streamlit
streamlit run app.py
```

访问 `http://localhost:8501` 开始使用。

## 📁 项目结构

```
interview_assistant/
├── app.py                 # 主应用文件
├── main.py               # 程序入口
├── config.py             # 配置文件
├── requirements.txt      # 依赖列表
├── .env.example          # 环境变量模板
├── modules/              # 功能模块
│   ├── resume_parser.py        # 基础简历解析模块
│   ├── enhanced_resume_parser.py # 增强版简历解析模块
│   ├── question_generator.py   # 面试题生成模块
│   ├── answer_handler.py       # 答案处理模块
│   ├── answer_evaluator.py     # 答案评估模块
│   └── history_manager.py      # 历史记录模块
├── uploads/              # 上传文件目录
└── logs/                 # 日志文件目录
```

## 🔧 核心模块说明

### 简历解析模块 (ResumeParser)
- 支持PDF、DOCX、TXT格式简历解析
- 自动提取求职目标、工作经验、技能等信息
- 支持阿里通义千问AI引擎
- 智能降级机制，确保服务可用性

### 面试题生成模块 (QuestionGenerator)
- 基于简历内容生成个性化面试题
- 确保每次生成的题目都不重复
- 支持多种职位类型的题目生成
- 支持阿里通义千问AI引擎

### 答案处理模块 (AnswerHandler)
- 支持文字和语音两种输入方式
- 语音识别功能（需要麦克风支持）
- 答案验证和格式化

### 答案评估模块 (AnswerEvaluator)
- 多维度评估答案质量
- 提供具体的改进建议
- 生成最佳回答示例
- 支持阿里通义千问AI引擎

### 历史记录模块 (HistoryManager)
- SQLite数据库存储面试记录
- 支持会话管理和数据导出
- 提供统计分析功能

## 🎨 界面特色

- **浅蓝色主题**: #4A90E2 主色调，清新专业
- **响应式设计**: 适配不同屏幕尺寸
- **卡片式布局**: 清晰的信息层次结构
- **交互友好**: 直观的操作流程

## 🔒 安全说明

- 所有数据本地存储，保护用户隐私
- 上传的简历文件自动清理
- API密钥通过环境变量管理

## 🤝 贡献指南

欢迎提交Issue和Pull Request来改进项目！

## 📄 许可证

MIT License

## 🆘 常见问题

**Q: 需要API密钥吗？**
A: 推荐配置阿里通义千问API密钥获得更好的AI解析效果，但应用也提供了正则表达式备选方案。

**Q: 支持哪些文件格式？**
A: 目前支持PDF、DOCX、TXT格式的简历文件。

**Q: 语音功能如何使用？**
A: 需要浏览器支持和麦克风权限，建议使用Chrome浏览器获得最佳体验。

**Q: 数据安全吗？**
A: 所有数据都存储在本地，不会上传到任何外部服务器。