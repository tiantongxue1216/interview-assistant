#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
修复编码问题的主应用启动脚本
"""

import os
import sys
import locale
import logging

def setup_environment():
    """设置运行环境"""
    # 设置环境变量
    os.environ['PYTHONIOENCODING'] = 'utf-8'
    
    # 设置区域
    try:
        locale.setlocale(locale.LC_ALL, 'zh_CN.UTF-8')
    except:
        try:
            locale.setlocale(locale.LC_ALL, 'Chinese_China.UTF-8')
        except:
            pass  # 使用系统默认
    
    # 配置标准流编码
    if hasattr(sys.stdout, 'reconfigure'):
        try:
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except:
            pass
    
    # 设置日志
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('app_debug.log', encoding='utf-8')
        ]
    )

def main():
    """主函数"""
    setup_environment()
    
    print("智能面试助手启动中...")
    print("环境配置完成")
    
    # 直接运行Streamlit应用
    try:
        import subprocess
        import sys
        
        # 启动Streamlit应用
        subprocess.run([
            sys.executable, "-m", "streamlit", "run", "app.py",
            "--server.port", "8503",
            "--logger.level", "debug",
            "--browser.gatherUsageStats", "false"
        ])
        
    except Exception as e:
        print(f"应用启动失败: {e}")
        logging.exception("应用启动异常")

if __name__ == "__main__":
    main()