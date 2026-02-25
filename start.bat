@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo    智能面试助手 - 启动脚本
echo ========================================
echo.

REM 检查Python环境
echo 🔍 检查Python环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ❌ 未检测到Python环境
    echo 请先安装Python 3.8或更高版本
    pause
    exit /b 1
)

echo ✅ Python环境正常

echo 🔍 检查依赖包...
REM 检查并安装必要的依赖
for %%i in (streamlit python-dotenv PyPDF2 python-docx SpeechRecognition) do (
    python -c "import %%i" >nul 2>&1
    if !errorlevel! neq 0 (
        echo ⚠️  缺少依赖包 %%i，正在安装...
        pip install %%i
        if !errorlevel! neq 0 (
            echo ❌ %%i 安装失败
            pause
            exit /b 1
        )
    )
)

echo ✅ 依赖检查通过
echo.

REM 选择启动模式
echo 请选择启动模式:
echo 1. 演示版应用 (快速体验，无需API密钥)
echo 2. 完整版应用 (需要OpenAI API密钥)
echo 3. 功能测试
echo 4. 退出
echo.

choice /c 1234 /m "请输入选择 (1/2/3/4)"

if %errorlevel% equ 1 (
    echo 🚀 启动演示版应用...
    echo 应用将在浏览器中打开: http://localhost:8501
    timeout /t 2 >nul
    start "" "http://localhost:8501"
    streamlit run demo_app.py --server.port 8501 --browser.gatherUsageStats false
) else if %errorlevel% equ 2 (
    echo 🚀 启动完整版应用(大模型版本)...
    echo 请确保已在.env文件中配置OpenAI API密钥
    if not exist ".env" (
        echo ⚠️  未找到.env配置文件
        echo 请复制 .env.example 为 .env 并配置API密钥
        pause
        exit /b 1
    )
    echo 检查API密钥配置...
    findstr "OPENAI_API_KEY" .env >nul
    if errorlevel 1 (
        echo ⚠️  未配置OpenAI API密钥
        echo 请在.env文件中设置有效的API密钥以启用大模型功能
    )
    timeout /t 2 >nul
    start "" "http://localhost:8503"
    streamlit run app.py --server.port 8503 --browser.gatherUsageStats false
) else if %errorlevel% equ 3 (
    echo 🧪 运行功能测试...
    python test_app.py
    pause
) else (
    echo 👋 再见！
    exit /b 0
)

endlocal