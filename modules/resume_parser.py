import re
import PyPDF2
from docx import Document
from config import Config
import logging
import time
import httpx
import json
from typing import Optional

class ResumeParser:
    def __init__(self, max_retries: int = 3, timeout: int = 30):
        self.max_retries = max_retries
        self.timeout = timeout
        self.qwen_client = None
        self.use_qwen = bool(Config.QWEN_API_KEY)
        
        if self.use_qwen and Config.QWEN_API_KEY:
            self._initialize_qwen_client()
        
    def parse_resume(self, file_path):
        """
        解析简历文件，提取关键信息
        支持PDF、DOCX、TXT格式
        """
        try:
            # 读取文件内容
            content = self._read_file(file_path)
            
            # 使用AI提取关键信息
            parsed_data = self._extract_resume_info(content)
            
            return parsed_data
            
        except Exception as e:
            logging.error(f"简历解析失败: {str(e)}")
            raise Exception(f"简历解析失败: {str(e)}")
    
    def _read_file(self, file_path):
        """读取不同格式的文件"""
        try:
            if file_path.endswith('.pdf'):
                return self._read_pdf(file_path)
            elif file_path.endswith('.docx'):
                return self._read_docx(file_path)
            elif file_path.endswith('.txt'):
                return self._read_txt(file_path)
            else:
                raise ValueError("不支持的文件格式")
        except Exception as e:
            raise Exception(f"文件读取失败: {str(e)}")
    
    def _read_pdf(self, file_path):
        """读取PDF文件"""
        text = ""
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            for page in pdf_reader.pages:
                text += page.extract_text()
        return text
    
    def _read_docx(self, file_path):
        """读取DOCX文件"""
        doc = Document(file_path)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + "\n"
        return text
    
    def _read_txt(self, file_path):
        """读取TXT文件"""
        with open(file_path, 'r', encoding='utf-8') as file:
            return file.read()
    
    def _initialize_qwen_client(self):
        """初始化通义千问客户端"""
        try:
            import openai
            
            # 使用新的OpenAI兼容格式
            client_kwargs = {
                "api_key": Config.QWEN_API_KEY,
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "timeout": max(self.timeout, 60),  # 确保至少60秒超时
                "max_retries": 1  # 减少重试避免累积延迟
            }
            
            # 添加代理配置
            if Config.HTTP_PROXY or Config.HTTPS_PROXY:
                import httpx
                proxies = {}
                if Config.HTTP_PROXY:
                    proxies["http://"] = Config.HTTP_PROXY
                if Config.HTTPS_PROXY:
                    proxies["https://"] = Config.HTTPS_PROXY
                client_kwargs["http_client"] = httpx.Client(proxies=proxies, timeout=max(self.timeout, 60))
            
            self.qwen_client = openai.OpenAI(**client_kwargs)
            
            logging.info("阿里通义千问客户端初始化成功")
            
        except Exception as e:
            logging.error(f"阿里通义千问客户端初始化失败: {e}")
            self.qwen_client = None
    
    def _extract_resume_info(self, content):
        """
        使用AI从简历内容中提取关键信息
        """
        if self.use_qwen:
            if not self.qwen_client:
                logging.warning("无通义千问客户端，使用正则表达式备选方案")
                return self._extract_with_regex(content)
            result = self._extract_with_qwen(content)
        else:
            # 如果没有配置任何AI服务，直接使用正则表达式
            logging.warning("未配置AI服务，直接使用正则表达式备选方案")
            return self._extract_with_regex(content)
        
        # 确保返回结果不为None
        if result is None:
            logging.warning("AI解析返回None，使用正则表达式备选方案")
            return self._extract_with_regex(content)
        
        return result
        
    def _extract_with_qwen(self, content):
        """
        使用阿里通义千问从简历内容中提取关键信息
        """
        prompt = f"""
        根据简历内容，梳理并总结出以下相关信息，并以JSON格式返回：
        
        提取字段：
        1. target_position: 求职目标岗位
        2. work_experience: 职业经历（每个经历包含：公司名称、职位、工作时间段、工作职责、主要成就）
        3. project_experience: 项目经历（项目名称、职责、技术栈）
        4. skills: 个人技能和能力
        5. education: 教育背景
        6. personal_info: 其他关键个人信息

        要求：
        1. 提取的职业经历、项目经历、个人技能和能力、教育背景、其他关键个人信息要全面，可以包括和求职目标岗位不匹配的经历
        2. 工作经历要详细提取每一段工作经历，包括公司名称、职位、工作时间段、具体工作职责和主要成就
        3. 每段工作经历都要单独列出，不要合并成一段文本
        4. 工作职责要具体描述，包括使用的技术、承担的责任、取得的成果等
        5. 时间段要准确提取，格式如：2020.01-2023.12 或 2020年1月-2023年12月
        
        
        简历内容：
        {content}
        
        请严格按照以下JSON格式返回，不要包含其他内容：
        {{
            "target_position": "字符串",
            "work_experience": [
                {{
                    "company": "公司名称",
                    "position": "职位名称",
                    "period": "工作时间段",
                    "responsibilities": ["工作职责列表"],
                    "achievements": ["主要成就列表"]
                }}
            ],
            "project_experience": ["字符串数组"],
            "skills": ["字符串数组"],
            "education": ["字符串数组"],
            "personal_info": {{}}
        }}
        """
        
        # 实现重试机制
        for attempt in range(self.max_retries):
            try:
                logging.debug(f"通义千问解析第{attempt + 1}次尝试")
                
                # 使用新的OpenAI兼容API格式
                response = self.qwen_client.chat.completions.create(
                    model="qwen3.5-plus",
                    messages=[
                        {"role": "system", "content": "你是一位专业的简历分析师，请严格按照JSON格式返回解析结果。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    max_tokens=1000
                )
                                
                # 获取响应内容
                result = response.choices[0].message.content.strip()
                                
                # 清理JSON格式
                if result.startswith("```json"):
                    result = result[7:]
                if result.endswith("```"):
                    result = result[:-3]
                                
                return json.loads(result)
                
            except Exception as e:
                logging.warning(f"通义千问解析第{attempt + 1}次尝试失败: {str(e)}")
                if attempt < self.max_retries - 1:
                    # 指数退避
                    wait_time = (2 ** attempt) + 1
                    logging.info(f"等待{wait_time}秒后重试...")
                    time.sleep(wait_time)
                else:
                    logging.error(f"通义千问解析最终失败，使用正则表达式备选方案: {str(e)}")
                    return self._extract_with_regex(content)
        
        # 如果所有重试都失败，使用备选方案
        logging.error("所有重试均失败，使用正则表达式备选方案")
        return self._extract_with_regex(content)
    

    
    def _extract_with_regex(self, content):
        """
        使用正则表达式作为备选方案提取简历信息
        """
        # 基础信息提取规则
        patterns = {
            'target_position': r'(?:应聘|求职|目标).*?(?:职位|岗位)[:：]?\s*(.+?)(?:\n|$)',
            'education': r'(?:学历|教育背景).*?[:：]?\s*(.+?)(?:\n\n|$)',
            'skills': r'(?:技能|专业技能|技术栈).*?[:：]?\s*((?:.|\n)*?)(?:\n\n|$)'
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
        for key, pattern in patterns.items():
            match = re.search(pattern, content, re.IGNORECASE | re.DOTALL)
            if match:
                extracted[key] = match.group(1).strip()
        
        # 提取工作经验（增强版本）
        # 首先找到工作经历的整体段落
        exp_section_pattern = r'(?:工作经历|工作经验|职业经历).*?((?:.|\n)*?)(?:项目经历|项目经验|技能|教育背景|自我评价|\Z)'
        exp_section_match = re.search(exp_section_pattern, content, re.IGNORECASE | re.DOTALL)
                
        if exp_section_match:
            exp_content = exp_section_match.group(1).strip()
                    
            # 解析具体的工作经历条目
            # 匹配格式：时间段 公司 职位 或 公司 职位 时间段
            work_exp_pattern = r'(?:(?P<period1>\d{4}[\.年]\d{1,2}[\.月]?[-~至]?\d{4}[\.年]\d{1,2}[\.月]?)\s+)?(?P<company>[^\n]+?)[\s\n]+(?P<position>[^\n]+?)(?:\s+(?P<period2>\d{4}[\.年]\d{1,2}[\.月]?[-~至]?\d{4}[\.年]\d{1,2}[\.月]?))?'
                    
            work_experiences = []
            lines = exp_content.split('\n')
            i = 0
                    
            while i < len(lines):
                line = lines[i].strip()
                if not line:
                    i += 1
                    continue
                        
                # 尝试匹配工作经历模式
                # 支持多种格式：2020.01-2023.12 公司 职位 或 2020年1月-2023年12月 公司 职位
                match = re.match(r'(\d{4}[\.年]\d{1,2}[\.月]?[-~至]?\d{4}[\.年]\d{1,2}[\.月]?)\s+(.+?)\s+(.+)', line)
                if not match:
                    # 尝试另一种格式：公司 职位 时间段
                    match = re.match(r'(.+?)\s+(.+?)\s+(\d{4}[\.年]\d{1,2}[\.月]?[-~至]?\d{4}[\.年]\d{1,2}[\.月]?)', line)
                if match:
                    # 根据匹配组的位置确定字段
                    if re.match(r'\d{4}', match.group(1)):  # 第一组是时间
                        period = match.group(1)
                        company = match.group(2)
                        position = match.group(3)
                    else:  # 第一组是公司
                        company = match.group(1)
                        position = match.group(2)
                        period = match.group(3)
                            
                    # 收集职责描述
                    responsibilities = []
                    i += 1
                    while i < len(lines):
                        if i >= len(lines):
                            break
                        next_line = lines[i].strip()
                        # 如果下一行是新的工作经历（以时间开头）或者空行，则停止
                        if not next_line or re.match(r'\d{4}[\.年]\d{1,2}', next_line) or '经历' in next_line or '经验' in next_line:
                            break
                        if next_line and not next_line.startswith('-') and not next_line.startswith('•'):
                            responsibilities.append(next_line)
                        i += 1
                            
                    work_experiences.append({
                        'company': company,
                        'position': position,
                        'period': period,
                        'responsibilities': responsibilities,
                        'achievements': []
                    })
                else:
                    i += 1
                    
            # 如果没有找到结构化的工作经历，使用原始内容
            if not work_experiences:
                work_experiences = [{'company': '', 'position': '', 'period': '', 'responsibilities': [exp_content], 'achievements': []}]
                    
            extracted['work_experience'] = work_experiences
        
        # 提取项目经验
        proj_pattern = r'(?:项目经历|项目经验).*?((?:.|\n)*?)(?:技能|自我评价|\Z)'
        proj_match = re.search(proj_pattern, content, re.IGNORECASE | re.DOTALL)
        if proj_match:
            extracted['project_experience'] = [proj_match.group(1).strip()]
        
        return extracted

# 测试代码
if __name__ == "__main__":
    parser = ResumeParser()
    # 测试用例
    test_content = """
    张三
    求职意向：高级软件工程师
    
    工作经历：
    2020-2023 ABC科技有限公司 软件工程师
    负责后端开发，使用Python和Django框架
    
    项目经验：
    电商平台开发项目
    使用技术：Python, Django, MySQL, Redis
    
    技能：
    Python, Java, MySQL, Redis, Docker
    """
    
    result = parser._extract_with_regex(test_content)
    print("解析结果:", result)