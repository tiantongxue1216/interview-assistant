import random
from config import Config
import logging
import httpx
from typing import Dict, Any

class QuestionGenerator:
    def __init__(self, max_retries: int = 2, timeout: int = 45):
        self.max_retries = max_retries
        self.timeout = timeout
        self.qwen_client = None
        self.use_qwen = bool(Config.QWEN_API_KEY)
        self.question_cache = {}  # 缓存已生成的问题避免重复
        self.used_questions = set()  # 记录已使用的题目
        
        if self.use_qwen and Config.QWEN_API_KEY:
            self._initialize_qwen_client()
    
    def _initialize_qwen_client(self):
        """初始化通义千问客户端"""
        try:
            import openai
            # 配置通义千问客户端，包含代理设置
            client_kwargs = {
                "api_key": Config.QWEN_API_KEY,
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "timeout": self.timeout
            }
            
            # 添加代理配置
            if Config.HTTP_PROXY or Config.HTTPS_PROXY:
                proxies = {}
                if Config.HTTP_PROXY:
                    proxies["http://"] = Config.HTTP_PROXY
                if Config.HTTPS_PROXY:
                    proxies["https://"] = Config.HTTPS_PROXY
                
                client_kwargs["http_client"] = httpx.Client(proxies=proxies, timeout=self.timeout)
            
            self.qwen_client = openai.OpenAI(**client_kwargs)
            logging.info("通义千问客户端初始化成功")
            
        except Exception as e:
            logging.error(f"通义千问客户端初始化失败: {e}")
            self.qwen_client = None
    
    def generate_interview_question(self, resume_data, position=None):
        """
        根据简历数据生成个性化的面试问题
        每次调用生成一道不同的题目
        """
        try:
            # 获取目标职位
            target_position = position or resume_data.get('target_position', '软件工程师')
            
            # 构建提示词
            prompt = self._build_prompt(resume_data, target_position)
            
            # 生成问题
            question = self._generate_single_question(prompt, target_position)
            
            return question
            
        except Exception as e:
            logging.error(f"问题生成失败: {str(e)}")
            return self._get_fallback_question(target_position)
    
    def _build_prompt(self, resume_data, position):
        """构建AI提示词"""
        # 提取简历关键信息
        # 处理工作经历 - 从字典列表转换为字符串
        work_exp_list = []
        for exp in resume_data.get('work_experience', []):
            if isinstance(exp, dict):
                # 如果是字典格式，提取关键信息
                company = exp.get('company', '')
                position = exp.get('position', '')
                period = exp.get('period', '')
                work_exp_list.append(f"{company} {position} {period}".strip())
            else:
                # 如果是字符串格式，直接使用
                work_exp_list.append(str(exp))
        work_exp = "\n".join(work_exp_list)
        
        # 处理项目经历
        projects = "\n".join(resume_data.get('project_experience', []))
        
        # 处理技能
        skills = ", ".join(resume_data.get('skills', []))
        
        prompt = f"""
        你是一位资深的技术面试官，正在为以下候选人准备面试问题。
        
        候选人信息：
        目标职位：{position}
        工作经历：{work_exp}
        项目经验：{projects}
        技能栈：{skills}
        
        请根据候选人的背景，生成一道有针对性的面试问题。
        要求：
        1. 问题必须与候选人的经验和目标职位相关
        2. 问题应该具有开放性，能够考察候选人的深度思考
        3. 可以涉及技术原理、项目经验、解决问题的能力等方面
        4. 避免过于基础或过于偏门的问题
        5. 只返回问题本身，不要包含其他说明
        
        请生成一道高质量的面试问题：
        """
        
        return prompt
    
    def _generate_single_question(self, prompt, position):
        """使用AI生成单个问题"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，使用基础问题生成方案")
            return self._generate_question_without_ai(position)
        
        # 实现重试机制
        for attempt in range(self.max_retries):
            try:
                logging.debug(f"通义千问生成问题第{attempt + 1}次尝试")
                
                response = self.qwen_client.chat.completions.create(
                    model="qwen3.5-plus",
                    messages=[
                        {"role": "system", "content": "你是一位专业的技术面试官，擅长根据候选人背景生成高质量的面试问题。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,  # 适当增加随机性
                    max_tokens=200
                )
                
                question = response.choices[0].message.content.strip()
                
                # 检查是否重复使用
                if question in self.used_questions:
                    # 如果重复，尝试重新生成
                    logging.debug("生成了重复问题，重新尝试生成")
                    continue
                
                # 记录已使用的问题
                self.used_questions.add(question)
                
                logging.info(f"通义千问生成问题成功，第{attempt + 1}次尝试")
                return question
                
            except Exception as e:
                error_msg = str(e)
                logging.warning(f"通义千问生成问题第{attempt + 1}次尝试失败: {error_msg}")
                
                # 根据错误类型提供更具体的提示
                if "401" in error_msg or "InvalidApiKey" in error_msg:
                    logging.error("API密钥无效或已过期，请检查配置")
                elif "timeout" in error_msg.lower() or "time out" in error_msg.lower():
                    logging.warning("请求超时，可能是网络问题或API负载过高")
                elif "rate limit" in error_msg.lower():
                    logging.warning("API调用频率限制，请稍后再试")
                
                if attempt < self.max_retries - 1:
                    import time
                    # 优化的指数退避策略
                    wait_time = min((3 ** attempt) + 2, 15)  # 最大等待15秒
                    logging.info(f"等待{wait_time}秒后进行第{attempt + 2}次重试...")
                    time.sleep(wait_time)
                else:
                    logging.error(f"通义千问生成问题最终失败，将使用备选方案: {error_msg}")
        
        # 如果所有重试都失败，使用备选方案
        logging.warning("使用基础问题生成方案")
        return self._generate_question_without_ai(position)
    
    def _generate_question_without_ai(self, position):
        """无AI情况下的备选问题生成"""
        # 预设的问题模板
        question_templates = {
            "软件工程师": [
                "请描述你在{}项目中遇到的最大技术挑战是什么？你是如何解决的？",
                "你能分享一个你优化系统性能的具体案例吗？",
                "在团队协作开发中，你如何确保代码质量和项目进度？"
            ],
            "数据分析师": [
                "请描述一次你通过数据分析发现重要业务洞察的经历。",
                "你如何选择合适的数据分析方法来解决具体的业务问题？",
                "遇到数据质量问题时，你会采取什么措施来处理？"
            ],
            "产品经理": [
                "请分享一个你主导的产品从0到1的完整过程。",
                "当产品需求和技术实现产生冲突时，你如何平衡？",
                "你如何衡量产品的成功与否？"
            ]
        }
        
        # 默认模板
        default_templates = [
            "请介绍一下你的主要工作职责和成就。",
            "描述一次你在工作中遇到困难并成功解决的经历。",
            "你认为自己最大的优势是什么？如何体现在工作中？"
        ]
        
        # 选择合适的模板
        templates = question_templates.get(position, default_templates)
        
        # 随机选择一个未使用过的模板
        available_templates = [t for t in templates if t not in self.used_questions]
        if not available_templates:
            available_templates = default_templates
            
        question_template = random.choice(available_templates)
        
        # 如果是格式化模板，填充默认内容
        if '{}' in question_template:
            question = question_template.format("最近的")
        else:
            question = question_template
            
        self.used_questions.add(question)
        return question
    
    def _get_fallback_question(self, position):
        """兜底问题"""
        fallback_questions = [
            f"请简单介绍一下你自己和为什么对{position}这个职位感兴趣？",
            "你认为自己最适合这个职位的原因是什么？",
            "你对未来的职业发展有什么规划？"
        ]
        
        available_questions = [q for q in fallback_questions if q not in self.used_questions]
        if not available_questions:
            return f"请谈谈你对{position}职位的理解和期待。"
            
        question = random.choice(available_questions)
        self.used_questions.add(question)
        return question
    
    def reset_question_pool(self):
        """重置问题池，清空使用记录"""
        self.used_questions.clear()
        logging.info("面试问题池已重置")
    
    def get_question_statistics(self):
        """获取问题生成统计信息"""
        return {
            "total_used": len(self.used_questions),
            "cache_size": len(self.question_cache)
        }

# 测试代码
if __name__ == "__main__":
    generator = QuestionGenerator()
    
    # 模拟简历数据
    sample_resume = {
        "target_position": "高级软件工程师",
        "work_experience": [
            "2020-2023 ABC科技有限公司 软件工程师",
            "负责后端服务开发，使用Python/Django框架"
        ],
        "project_experience": [
            "电商平台后端系统开发",
            "用户管理系统重构项目"
        ],
        "skills": ["Python", "Django", "MySQL", "Redis", "Docker"]
    }
    
    # 生成多个问题测试
    print("=== 面试问题生成测试 ===")
    for i in range(5):
        question = generator.generate_interview_question(sample_resume)
        print(f"{i+1}. {question}")
    
    print(f"\n统计信息: {generator.get_question_statistics()}")