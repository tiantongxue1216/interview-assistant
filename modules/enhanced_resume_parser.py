"""
增强版简历解析器 - 改进错误处理和降级机制
"""

import re
import PyPDF2
from docx import Document
from config import Config
import logging
import time
import httpx
import json
from typing import Optional, Dict, Any

class EnhancedResumeParser:
    def __init__(self, max_retries: int = 2, timeout: int = 45):
        self.max_retries = max_retries
        self.timeout = timeout
        self.qwen_client = None
        self.use_qwen = bool(Config.QWEN_API_KEY)
        
        # 初始化日志
        self.logger = logging.getLogger(__name__)
        
        if self.use_qwen and Config.QWEN_API_KEY:
            self._initialize_qwen_client()
        
    def _initialize_qwen_client(self):
        """初始化通义千问客户端"""
        try:
            # 配置HTTP客户端
            headers = {
                "Authorization": f"Bearer {Config.QWEN_API_KEY}",
                "Content-Type": "application/json"
            }
            
            # 添加代理配置
            if Config.HTTP_PROXY or Config.HTTPS_PROXY:
                proxies = {}
                if Config.HTTP_PROXY:
                    proxies["http://"] = Config.HTTP_PROXY
                if Config.HTTPS_PROXY:
                    proxies["https://"] = Config.HTTPS_PROXY
                self.qwen_client = httpx.Client(
                    timeout=self.timeout,
                    proxies=proxies,
                    headers=headers
                )
            else:
                self.qwen_client = httpx.Client(
                    timeout=self.timeout,
                    headers=headers
                )
            
            self.logger.info("阿里通义千问客户端初始化成功")
            
        except Exception as e:
            self.logger.error(f"阿里通义千问客户端初始化失败: {e}")
            self.qwen_client = None
    
    def parse_resume(self, file_path: str) -> Dict[str, Any]:
        """
        解析简历文件，提取关键信息
        支持PDF、DOCX、TXT格式
        """
        try:
            self.logger.info(f"开始解析简历文件: {file_path}")
            
            # 读取文件内容
            content = self._read_file(file_path)
            self.logger.debug(f"文件读取成功，内容长度: {len(content)} 字符")
            
            # 使用AI提取关键信息
            parsed_data = self._extract_resume_info(content)
            
            self.logger.info("简历解析完成")
            return parsed_data
            
        except Exception as e:
            self.logger.error(f"简历解析失败: {str(e)}")
            raise Exception(f"简历解析失败: {str(e)}")
    
    def _read_file(self, file_path: str) -> str:
        """读取不同格式的文件"""
        try:
            if file_path.endswith('.pdf'):
                return self._read_pdf(file_path)
            elif file_path.endswith('.docx'):
                return self._read_docx(file_path)
            elif file_path.endswith('.txt'):
                return self._read_txt(file_path)
            else:
                raise ValueError(f"不支持的文件格式: {file_path}")
        except Exception as e:
            raise Exception(f"文件读取失败: {str(e)}")
    
    def _read_pdf(self, file_path: str) -> str:
        """读取PDF文件"""
        try:
            text = ""
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                for page_num, page in enumerate(pdf_reader.pages):
                    page_text = page.extract_text()
                    if page_text.strip():  # 只添加非空页面
                        text += page_text + "\n"
            return text
        except Exception as e:
            raise Exception(f"PDF文件读取失败: {str(e)}")
    
    def _read_docx(self, file_path: str) -> str:
        """读取DOCX文件"""
        try:
            doc = Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():  # 只添加非空段落
                    text += paragraph.text + "\n"
            return text
        except Exception as e:
            raise Exception(f"DOCX文件读取失败: {str(e)}")
    
    def _read_txt(self, file_path: str) -> str:
        """读取TXT文件"""
        try:
            encodings = ['utf-8', 'gbk', 'gb2312', 'ascii']
            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as file:
                        return file.read()
                except UnicodeDecodeError:
                    continue
            raise Exception("无法使用任何编码读取文件")
        except Exception as e:
            raise Exception(f"TXT文件读取失败: {str(e)}")
    
    def _extract_resume_info(self, content: str) -> Dict[str, Any]:
        """
        使用AI从简历内容中提取关键信息
        """
        if self.use_qwen:
            if not self.qwen_client:
                self.logger.warning("无通义千问客户端，直接使用正则表达式备选方案")
                return self._extract_with_regex(content)
            result = self._extract_with_qwen(content)
        else:
            # 如果没有配置任何AI服务，直接使用正则表达式
            self.logger.warning("未配置AI服务，直接使用正则表达式备选方案")
            return self._extract_with_regex(content)
        
        # 确保返回结果不为None
        if result is None:
            self.logger.warning("AI解析返回None，使用正则表达式备选方案")
            return self._extract_with_regex(content)
        
        return result
        
    def _extract_with_qwen(self, content: str) -> Dict[str, Any]:
        """
        使用阿里通义千问从简历内容中提取关键信息
        """
        prompt = f"""
        根据简历内容，梳理并总结出以下相关信息，并以JSON格式返回：
        
        提取字段：
        1. target_position: 求职目标岗位
        2. work_experience: 职业经历（公司、职位、时间段）
        3. project_experience: 项目经历（项目名称、职责、技术栈）
        4. skills: 个人技能和能力
        5. education: 教育背景
        6. personal_info: 其他关键个人信息
        
        简历内容：
        {content}
        
        请严格按照以下JSON格式返回，不要包含其他内容：
        {{
            "target_position": "字符串",
            "work_experience": ["字符串数组"],
            "project_experience": ["字符串数组"],
            "skills": ["字符串数组"],
            "education": ["字符串数组"],
            "personal_info": {{}}
        }}
        """
        
        # 实现重试机制
        for attempt in range(self.max_retries):
            try:
                self.logger.debug(f"通义千问解析第{attempt + 1}次尝试")
                
                # 构造请求数据
                request_data = {
                    "model": "qwen3.5-plus",
                    "input": {
                        "prompt": prompt
                    },
                    "parameters": {
                        "temperature": 0.3,
                        "max_tokens": 1000
                    }
                }
                
                # 发送请求到阿里云通义千问API
                response = self.qwen_client.post(
                    "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                    json=request_data
                )
                
                # 检查响应状态
                if response.status_code == 200:
                    result_data = response.json()
                    if "output" in result_data and "text" in result_data["output"]:
                        result = result_data["output"]["text"].strip()
                        
                        # 清理JSON格式
                        if result.startswith("```json"):
                            result = result[7:]
                        if result.endswith("```"):
                            result = result[:-3]
                        
                        parsed_result = json.loads(result)
                        self.logger.info(f"通义千问解析成功，第{attempt + 1}次尝试")
                        return parsed_result
                    else:
                        raise Exception(f"API响应格式不正确: {result_data}")
                else:
                    raise Exception(f"API请求失败: {response.status_code} - {response.text}")
                
            except Exception as e:
                self.logger.warning(f"通义千问解析第{attempt + 1}次尝试失败: {str(e)}")
                
                if attempt < self.max_retries - 1:
                    # 指数退避
                    wait_time = (2 ** attempt) + 1
                    self.logger.info(f"等待{wait_time}秒后重试...")
                    time.sleep(wait_time)
                else:
                    self.logger.error(f"通义千问解析最终失败: {str(e)}")
        
        # 如果所有重试都失败，使用备选方案
        self.logger.warning("使用正则表达式备选方案")
        return self._extract_with_regex(content)
    

    
    def _extract_with_regex(self, content: str) -> Dict[str, Any]:
        """
        使用正则表达式作为备选方案提取简历信息
        """
        self.logger.info("使用正则表达式提取简历信息")
        
        # 基础信息提取规则
        patterns = {
            'target_position': [
                r'(?:应聘|求职|目标|意向).*?(?:职位|岗位|方向)[:：]?\s*(.+?)(?:\n|$)',
                r'(?:期望|希望).*?(?:职位|岗位|工作)[:：]?\s*(.+?)(?:\n|$)'
            ],
            'education': [
                r'(?:学历|教育背景|毕业院校).*?[:：]?\s*(.+?)(?:\n\n|$)',
                r'(\d{4}[-~—至]{1,2}\d{4}.*?(?:大学|学院|学校).+?)\n'
            ],
            'skills': [
                r'(?:技能|专业技能|技术栈|掌握).*?[:：]?\s*((?:.|\n)*?)(?:\n\n|$)',
                r'(?:精通|熟悉|掌握|使用).*?([A-Za-z]+(?:,\s*[A-Za-z]+)*)'
            ]
        }
        
        extracted = {
            'target_position': '',
            'work_experience': [],
            'project_experience': [],
            'skills': [],
            'education': [],
            'personal_info': {}
        }
        
        # 提取基本信息
        for key, pattern_list in patterns.items():
            for pattern in pattern_list:
                match = re.search(pattern, content, re.IGNORECASE | re.DOTALL)
                if match:
                    extracted[key] = match.group(1).strip()
                    break
        
        # 提取工作经验（更详细的版本）
        exp_patterns = [
            r'(?:工作经历|工作经验|职业经历).*?((?:.|\n)*?)(?:项目经历|技能|\Z)',
            r'(\d{4}[-~—至]{1,2}\d{4}(?:至今)?\s+.+?(?:公司|企业).+?)\n\n'
        ]
        
        for pattern in exp_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
            if matches:
                extracted['work_experience'] = [match.strip() for match in matches]
                break
        
        # 提取项目经验
        proj_patterns = [
            r'(?:项目经历|项目经验|项目).*?((?:.|\n)*?)(?:技能|自我评价|\Z)',
            r'(?:项目名称|项目描述).*?((?:.|\n)*?)(?:技术栈|职责|\n\n)'
        ]
        
        for pattern in proj_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
            if matches:
                extracted['project_experience'] = [match.strip() for match in matches]
                break
        
        # 智能技能提取
        if not extracted['skills']:
            skill_keywords = ['Python', 'Java', 'JavaScript', 'C++', 'React', 'Vue', 'Django', 
                            'Spring', 'MySQL', 'PostgreSQL', 'Redis', 'Docker', 'Git', 'Linux']
            found_skills = []
            for skill in skill_keywords:
                if re.search(skill, content, re.IGNORECASE):
                    found_skills.append(skill)
            extracted['skills'] = found_skills
        
        self.logger.info("正则表达式提取完成")
        return extracted

# 测试代码
if __name__ == "__main__":
    # 配置日志
    logging.basicConfig(level=logging.INFO)
    
    parser = EnhancedResumeParser()
    
    # 测试用例
    test_content = """
    李四
    求职意向：高级前端开发工程师
    
    工作经历：
    2020-2023 ABC互联网公司 高级前端工程师
    负责React/Vue项目开发，使用TypeScript和Webpack
    
    项目经验：
    电商平台前端重构项目
    技术栈：React, TypeScript, Redux, Webpack, Ant Design
    
    技能：
    JavaScript, TypeScript, React, Vue, Node.js, Webpack, Git
    
    教育背景：
    2016-2020 XX大学 软件工程 本科
    """
    
    result = parser._extract_with_regex(test_content)
    print("解析结果:", result)