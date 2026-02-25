"""
智能面试助手 - 主程序入口
"""

import os
import sys
import logging
from config import Config

def setup_logging():
    """设置日志配置"""
    logging.basicConfig(
        level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('interview_assistant.log', encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )

def create_directories():
    """创建必要的目录结构"""
    directories = [
        Config.UPLOAD_FOLDER,
        'modules',
        'logs'
    ]
    
    for directory in directories:
        os.makedirs(directory, exist_ok=True)

def validate_dependencies():
    """验证必要的依赖"""
    required_packages = [
        'streamlit',
        'PyPDF2',
        'docx',
        'speech_recognition'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package)
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print("缺少以下依赖包:")
        for pkg in missing_packages:
            print(f"  - {pkg}")
        print("\n请运行: pip install -r requirements.txt")
        return False
    
    return True

def main():
    """主函数"""
    # 设置控制台编码
    import sys
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
    
    print("智能面试助手启动中...")
    
    # 初始化配置
    Config.init_app()
    
    # 设置日志
    setup_logging()
    logger = logging.getLogger(__name__)
    
    # 创建目录
    create_directories()
    
    # 验证依赖
    if not validate_dependencies():
        sys.exit(1)
    
    logger.info("应用初始化完成")
    
    # 启动Streamlit应用
    try:
        import subprocess
        import sys
        
        print("🚀 启动Web应用...")
        print("请在浏览器中访问: http://localhost:8501")
        print("按 Ctrl+C 停止应用")
        
        # 启动Streamlit
        subprocess.run([
            sys.executable, "-m", "streamlit", "run", "app.py",
            "--server.port", "8501",
            "--browser.gatherUsageStats", "false"
        ])
        
    except KeyboardInterrupt:
        print("\n👋 应用已停止")
        logger.info("应用正常退出")
    except Exception as e:
        logger.error(f"应用启动失败: {str(e)}")
        print(f"❌ 应用启动失败: {str(e)}")

if __name__ == "__main__":
    main()