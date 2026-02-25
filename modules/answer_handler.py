import speech_recognition as sr
import threading
import time
from config import Config
import logging

class AnswerHandler:
    def __init__(self):
        try:
            self.recognizer = sr.Recognizer()
            self.microphone = sr.Microphone()
            self._setup_microphone()
        except Exception as e:
            print(f"语音功能初始化失败: {e}")
            print("语音输入功能将不可用，但仍可使用文字输入")
            self.recognizer = None
            self.microphone = None
        
        self.is_listening = False
        self.audio_thread = None
        self.current_audio = None
    
    def _setup_microphone(self):
        """初始化麦克风配置"""
        try:
            with self.microphone as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=1)
                logging.info("麦克风初始化完成")
        except Exception as e:
            logging.warning(f"麦克风初始化失败: {str(e)}")
    
    def submit_text_answer(self, answer_text):
        """
        提交文字答案
        """
        if not answer_text or not answer_text.strip():
            raise ValueError("答案不能为空")
        
        return {
            "answer_type": "text",
            "content": answer_text.strip(),
            "timestamp": time.time(),
            "word_count": len(answer_text.strip())
        }
    
    def start_voice_recording(self, callback=None):
        """
        开始语音录制
        """
        if self.is_listening:
            return False, "已经在录音中"
        
        self.is_listening = True
        self.current_audio = None
        
        def record_audio():
            try:
                with self.microphone as source:
                    logging.info("开始录音...")
                    audio = self.recognizer.listen(source, timeout=30, phrase_time_limit=60)
                    self.current_audio = audio
                    logging.info("录音结束")
                    
                    if callback:
                        callback("recording_complete")
                        
            except sr.WaitTimeoutError:
                logging.warning("录音超时")
                if callback:
                    callback("timeout")
            except Exception as e:
                logging.error(f"录音出错: {str(e)}")
                if callback:
                    callback("error", str(e))
            finally:
                self.is_listening = False
        
        self.audio_thread = threading.Thread(target=record_audio)
        self.audio_thread.daemon = True
        self.audio_thread.start()
        
        return True, "开始录音"
    
    def stop_voice_recording(self):
        """
        停止语音录制
        """
        self.is_listening = False
        return True, "停止录音"
    
    def transcribe_voice_answer(self, language='zh-CN'):
        """
        将语音转换为文字
        """
        if not self.current_audio:
            raise ValueError("没有录音数据")
        
        try:
            # 首先尝试使用Google语音识别（需要网络）
            text = self.recognizer.recognize_google(
                self.current_audio, 
                language=language
            )
            
            return {
                "answer_type": "voice",
                "content": text,
                "timestamp": time.time(),
                "word_count": len(text),
                "transcription_method": "google"
            }
            
        except sr.UnknownValueError:
            # 如果Google识别失败，尝试离线识别或其他方法
            logging.warning("语音识别无法理解音频内容")
            raise Exception("无法识别语音内容，请重新录音")
            
        except sr.RequestError as e:
            # Google服务不可用时的备选方案
            logging.warning(f"Google语音识别服务不可用: {str(e)}")
            return self._fallback_transcription()
    
    def _fallback_transcription(self):
        """
        备选的文字转录方案
        """
        # 这里可以集成其他的语音识别服务
        # 如百度语音识别、讯飞语音识别等
        raise Exception("当前环境下无法进行语音识别，请使用文字输入")
    
    def get_recording_status(self):
        """
        获取录音状态
        """
        return {
            "is_listening": self.is_listening,
            "has_audio": self.current_audio is not None,
            "thread_alive": self.audio_thread.is_alive() if self.audio_thread else False
        }
    
    def clear_current_audio(self):
        """
        清除当前录音数据
        """
        self.current_audio = None
    
    def validate_answer(self, answer_data):
        """
        验证答案的有效性
        """
        if not answer_data:
            return False, "答案数据为空"
        
        content = answer_data.get('content', '')
        if not content or len(content.strip()) < 5:
            return False, "答案内容过短，至少需要5个字符"
        
        if answer_data.get('word_count', 0) < 3:
            return False, "答案字数过少"
        
        return True, "答案有效"
    
    def format_answer_display(self, answer_data):
        """
        格式化答案显示
        """
        if not answer_data:
            return "暂无答案"
        
        answer_type = answer_data.get('answer_type', 'unknown')
        content = answer_data.get('content', '')
        word_count = answer_data.get('word_count', 0)
        
        if answer_type == 'text':
            return f"📝 文字回答 ({word_count}字):\n{content}"
        elif answer_type == 'voice':
            return f"🎤 语音回答 ({word_count}字):\n{content}"
        else:
            return f"❓ 未知类型回答:\n{content}"

# 语音识别回调处理器
class VoiceCallbackHandler:
    def __init__(self, ui_callback=None):
        self.ui_callback = ui_callback
        self.recording_status = "idle"  # idle, recording, processing, complete
    
    def on_recording_event(self, event, data=None):
        """处理录音事件"""
        self.recording_status = event
        
        if self.ui_callback:
            if event == "recording_complete":
                self.ui_callback("录音完成，正在转录...")
            elif event == "timeout":
                self.ui_callback("录音超时")
            elif event == "error":
                self.ui_callback(f"录音错误: {data}")
            elif event == "processing":
                self.ui_callback("正在处理语音...")

# 测试代码
if __name__ == "__main__":
    import time
    
    def test_callback(message):
        print(f"[回调] {message}")
    
    handler = AnswerHandler()
    callback_handler = VoiceCallbackHandler(test_callback)
    
    print("=== 答案处理模块测试 ===")
    
    # 测试文字答案
    print("\n1. 测试文字答案:")
    text_answer = handler.submit_text_answer("这是一个测试答案，用来验证文字输入功能。")
    print(f"文字答案: {handler.format_answer_display(text_answer)}")
    
    # 测试录音状态
    print(f"\n2. 录音状态: {handler.get_recording_status()}")
    
    # 测试答案验证
    print(f"\n3. 答案验证:")
    is_valid, message = handler.validate_answer(text_answer)
    print(f"验证结果: {is_valid} - {message}")
    
    # 注意：语音功能需要实际的麦克风设备才能测试
    print("\n4. 语音功能需要实际硬件支持才能完整测试")
    print("请确保有麦克风设备连接后再测试语音功能")