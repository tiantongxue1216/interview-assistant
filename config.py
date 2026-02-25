import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

class Config:
    # 阿里通义千问API配置
    QWEN_API_KEY = os.getenv('QWEN_API_KEY', '')
    
    # 代理配置
    HTTP_PROXY = os.getenv('HTTP_PROXY', '')
    HTTPS_PROXY = os.getenv('HTTPS_PROXY', '')
    ALL_PROXY = os.getenv('ALL_PROXY', '')
    
    # 数据库配置
    DATABASE_PATH = 'interview_data.db'
    
    # 文件上传配置
    UPLOAD_FOLDER = 'uploads'
    ALLOWED_EXTENSIONS = {'pdf', 'docx', 'txt'}
    
    # 应用配置
    APP_TITLE = "智能面试助手"
    APP_VERSION = "1.0.0"
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    
    # 界面配置
    THEME_COLOR = "#4A90E2"  # 浅蓝色主题
    BACKGROUND_COLOR = "#F8FBFF"
    TEXT_COLOR = "#333333"
    
    # 面试配置
    MAX_HISTORY_RECORDS = 100
    DEFAULT_QUESTION_COUNT = 5
    
    @classmethod
    def init_app(cls):
        """初始化应用配置"""
        # 创建必要的目录
        os.makedirs(cls.UPLOAD_FOLDER, exist_ok=True)
        
        # 验证必要配置
        if not cls.QWEN_API_KEY:
            print("警告: 未设置阿里通义千问API密钥")
        else:
            print("信息: 使用阿里通义千问API")
        
        # 设置代理
        if cls.HTTP_PROXY:
            os.environ['HTTP_PROXY'] = cls.HTTP_PROXY
        if cls.HTTPS_PROXY:
            os.environ['HTTPS_PROXY'] = cls.HTTPS_PROXY
        if cls.ALL_PROXY:
            os.environ['ALL_PROXY'] = cls.ALL_PROXY