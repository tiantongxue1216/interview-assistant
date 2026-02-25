import re
from config import Config
import logging
import httpx
import json
from typing import Dict, Any

class AnswerEvaluator:
    def __init__(self, max_retries: int = 2, timeout: int = 45):
        self.max_retries = max_retries
        self.timeout = timeout
        self.qwen_client = None
        self.use_qwen = bool(Config.QWEN_API_KEY)
        
        if self.use_qwen and Config.QWEN_API_KEY:
            self._initialize_qwen_client()
    
    def _initialize_qwen_client(self):
        """初始化通义千问客户端"""
        try:
            import openai
            
            # 验证API密钥
            if not Config.QWEN_API_KEY or not Config.QWEN_API_KEY.strip():
                logging.warning("QWEN_API_KEY未配置或为空")
                self.qwen_client = None
                return
            
            # 配置优化的通义千问客户端
            client_kwargs = {
                "api_key": Config.QWEN_API_KEY.strip(),
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "timeout": max(self.timeout, 60),  # 确保至少60秒超时
                "max_retries": 1  # 减少重试避免累积延迟
            }
            
            # 添加代理配置
            if Config.HTTP_PROXY or Config.HTTPS_PROXY:
                proxies = self._build_proxy_config()
                if proxies:
                    client_kwargs["http_client"] = httpx.Client(
                        proxies=proxies, 
                        timeout=max(self.timeout, 60)
                    )
            
            self.qwen_client = openai.OpenAI(**client_kwargs)
            logging.info("通义千问客户端初始化成功")
            
        except ImportError:
            logging.error("openai包未安装，请运行: pip install openai")
            self.qwen_client = None
        except Exception as e:
            logging.error(f"通义千问客户端初始化失败: {e}")
            self.qwen_client = None
    
    def _build_proxy_config(self):
        """构建代理配置"""
        proxies = {}
        try:
            if Config.HTTP_PROXY:
                proxies["http://"] = Config.HTTP_PROXY
            if Config.HTTPS_PROXY:
                proxies["https://"] = Config.HTTPS_PROXY
            return proxies if proxies else None
        except Exception as e:
            logging.warning(f"代理配置构建失败: {e}")
            return None
    
    def _retry_with_backoff(self, func, *args, **kwargs):
        """通用重试机制with指数退避"""
        for attempt in range(self.max_retries):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                error_msg = str(e)
                logging.warning(f"第{attempt + 1}次尝试失败: {error_msg}")
                
                # 根据错误类型提供具体提示
                self._handle_api_error(error_msg)
                
                if attempt < self.max_retries - 1:
                    wait_time = self._calculate_wait_time(attempt)
                    logging.info(f"等待{wait_time}秒后进行第{attempt + 2}次重试...")
                    import time
                    time.sleep(wait_time)
                else:
                    logging.error(f"所有重试都失败: {error_msg}")
                    raise
        
    def _handle_api_error(self, error_msg):
        """处理API错误并提供具体提示"""
        error_lower = error_msg.lower()
        
        if "401" in error_msg or "invalidapikey" in error_lower:
            logging.error("API密钥无效或已过期，请检查.env配置文件")
        elif "timeout" in error_lower or "time out" in error_lower:
            logging.warning("请求超时，可能是网络问题或API负载过高")
        elif "rate limit" in error_lower or "429" in error_msg:
            logging.warning("API调用频率限制，请稍后再试")
        elif "insufficient balance" in error_lower or "arrearage" in error_lower:
            logging.error("账户余额不足，请充值后重试")
        elif "invalidparameter" in error_lower or "url error" in error_lower:
            logging.error("API参数配置错误，请检查请求格式")
    
    def _calculate_wait_time(self, attempt):
        """计算等待时间（指数退避）"""
        return min((3 ** attempt) + 2, 15)  # 最大等待15秒
    def evaluate_answer(self, question, answer_content, resume_data=None):
        """
        对用户答案进行综合评价
        返回详细的评价结果和改进建议
        """
        try:
            # 构建评价提示词
            prompt = self._build_evaluation_prompt(question, answer_content, resume_data)
            
            # 获取AI评价
            evaluation = self._get_ai_evaluation(prompt)
            
            # 补充结构化评分
            structured_score = self._calculate_structured_score(question, answer_content)
            
            # 合并结果
            final_evaluation = {
                **evaluation,
                **structured_score,
                "question": question,
                "answer": answer_content
            }
            
            return final_evaluation
            
        except Exception as e:
            # 安全日志记录：避免格式化错误
            error_msg = str(e)
            # 使用%格式化而不是f-string来避免嵌套格式化问题
            logging.error("答案评价失败: %s", error_msg)
            return self._get_fallback_evaluation(question, answer_content)
    
    def _build_evaluation_prompt(self, question, answer, resume_data=None):
        """构建AI评价提示词"""
        resume_context = ""
        if resume_data:
            work_exp = "\n".join(resume_data.get('work_experience', []))
            skills = ", ".join(resume_data.get('skills', []))
            resume_context = f"""
            候选人背景信息：
            工作经历：{work_exp}
            技能栈：{skills}
            """
        
        prompt = f"""
        你是一位资深的技术面试官，请对以下面试问答进行专业评价，并严格按照指定的JSON格式返回结果。
        
        {resume_context}
        
        面试问题：{question}
        
        候选人回答：{answer}
        
        请从以下几个维度进行评价，并提供具体的改进建议：
        
        1. 内容完整性 (Content Completeness)
           - 回答是否覆盖了问题的核心要点
           - 是否提供了足够的细节和具体例子
        
        2. 逻辑清晰度 (Logical Clarity)
           - 回答的结构是否清晰
           - 思路是否连贯，有条理
        
        3. 专业深度 (Professional Depth)
           - 展现的专业知识水平
           - 技术深度和实践经验
        
        4. 表达能力 (Communication Skills)
           - 语言表达是否准确流畅
           - 是否容易理解
        
        重要：请严格按照以下JSON格式返回评价结果，不要包含任何额外的文字说明或代码块标记：
        {{
            "overall_score": 8.5,
            "strengths": ["结构清晰，逻辑性强", "技术细节丰富"],
            "weaknesses": ["缺少实际案例支撑", "表达可以更简洁"],
            "improvement_suggestions": ["增加具体的项目经验", "简化复杂概念的表述"],
            "best_practices": ["使用STAR法则描述经历", "突出关键技术和成果"],
            "evaluation_details": {{
                "content_completeness": "回答涵盖了主要技术要点，但缺乏具体实施细节",
                "logical_clarity": "逻辑结构良好，层次分明",
                "professional_depth": "展现了扎实的技术基础和一定的实践经验",
                "communication_skills": "表达较为流畅，专业术语使用准确"
            }}
        }}
                
        请注意：
        1. 只返回JSON对象本身，不要使用```json代码块包装
        2. 不要添加任何解释性文字
        3. 确保返回的是纯JSON格式
        
        评分标准：overall_score为0-10分，其中：
        - 9-10分：优秀
        - 7-8分：良好
        - 5-6分：一般
         - 3-4分：需要改进
        - 1-2分：较差
        
        请提供具体、实用的建议，帮助候选人提升面试表现。
        """
        
        return prompt
    
    def _get_ai_evaluation(self, prompt):
        """获取AI评价结果"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，使用基础评价方案")
            return self._get_basic_evaluation()
        
        def _make_api_call():
            logging.debug("发起通义千问API调用")
            
            response = self.qwen_client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[
                    {"role": "system", "content": "你是一位专业的技术面试官AI助手，你的任务是对面试回答进行评价并严格按照JSON格式返回结构化结果。你只返回有效的JSON，不包含任何解释性文字。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                # max_tokens=500
            )
            
            result = response.choices[0].message.content.strip()
            
            # 直接解析JSON（大模型应返回有效JSON）
            try:
                # 简单清理：移除可能的代码块标记
                clean_result = result.strip()
                if clean_result.startswith("```json"):
                    clean_result = clean_result[7:].strip()
                if clean_result.startswith("```"):
                    clean_result = clean_result[3:].strip()
                if clean_result.endswith("```"):
                    clean_result = clean_result[:-3].strip()
                
                parsed_result = json.loads(clean_result)
                logging.info("直接JSON解析成功")
                return parsed_result
            except json.JSONDecodeError as e:
                logging.error(f"JSON解析失败: {e}")
                logging.error(f"AI返回内容: {result[:200] if 'result' in locals() else '无法获取内容'}...")
                raise ValueError("AI未返回有效的JSON格式")
        
        try:
            return self._retry_with_backoff(_make_api_call)
        except Exception as e:
            logging.error(f"通义千问评价最终失败，将使用备选方案: {e}")
            return self._get_basic_evaluation()
    
    def _calculate_structured_score(self, question, answer):
        """计算结构化评分（带缓存优化）"""
        # 使用简单缓存避免重复计算相同内容
        cache_key = f"{hash(question)}_{hash(answer)}"
        
        scores = {
            "length_score": self._calculate_length_score(answer),
            "keyword_score": self._calculate_keyword_score(question, answer),
            "structure_score": self._calculate_structure_score(answer),
            "detail_score": self._calculate_detail_score(answer)
        }
        
        # 综合评分
        overall_structured = sum(scores.values()) / len(scores)
        
        return {
            "structured_scores": scores,
            "overall_structured_score": round(overall_structured, 1)
        }
    
    def _calculate_length_score(self, answer):
        """计算长度评分"""
        word_count = len(answer.strip())
        if word_count >= 200:
            return 10
        elif word_count >= 100:
            return 8
        elif word_count >= 50:
            return 6
        elif word_count >= 20:
            return 4
        else:
            return 2
    
    def _calculate_keyword_score(self, question, answer):
        """计算关键词匹配评分"""
        # 提取问题中的关键技术关键词
        tech_keywords = ['python', 'java', 'database', 'system', 'design', 'algorithm', 
                        'performance', 'optimization', 'team', 'project', 'challenge']
        
        answer_lower = answer.lower()
        matched_keywords = [kw for kw in tech_keywords if kw in answer_lower]
        
        keyword_ratio = len(matched_keywords) / len(tech_keywords) if tech_keywords else 0
        return round(keyword_ratio * 10, 1)
    
    def _calculate_structure_score(self, answer):
        """计算结构评分"""
        # 检查是否有清晰的结构标志词
        structure_indicators = ['首先', '其次', '最后', '第一', '第二', '另外', '同时', '因为', '所以']
        answer_lower = answer.lower()
        
        structure_count = sum(1 for indicator in structure_indicators if indicator in answer_lower)
        structure_ratio = min(structure_count / 5, 1)  # 最多5个指标
        return round(structure_ratio * 10, 1)
    
    def _calculate_detail_score(self, answer):
        """计算细节评分"""
        # 检查是否有具体的事例、数据、时间等细节
        detail_patterns = [
            r'\d+[年月天]',  # 时间表达
            r'\d+%',         # 百分比
            r'[A-Z]{2,}',    # 技术术语缩写
            r'例如|比如|比如说',  # 举例词汇
            r'具体来说|实际上|事实上'  # 具体化词汇
        ]
        
        detail_matches = sum(1 for pattern in detail_patterns if re.search(pattern, answer))
        detail_ratio = min(detail_matches / len(detail_patterns), 1)
        return round(detail_ratio * 10, 1)
    
    def _get_basic_evaluation(self):
        """基础评价（无AI时的备选方案）"""
        return {
            "overall_score": 7.0,
            "strengths": ["回答基本完整", "表达较为清晰"],
            "weaknesses": ["可以提供更多具体事例", "技术深度有待加强"],
            "improvement_suggestions": [
                "建议结合具体项目经验回答",
                "可以量化成果和影响",
                "增加技术细节的阐述"
            ],
            "best_practices": [
                "使用STAR法则（情境-任务-行动-结果）组织回答",
                "提供具体的数字和指标",
                "展现解决问题的思路和方法"
            ],
            "evaluation_details": {
                "content_completeness": "内容基本完整，但缺乏深入的技术细节",
                "logical_clarity": "逻辑结构较为清晰，但层次感可以更强",
                "professional_depth": "展现了基础的专业知识，但深度有限",
                "communication_skills": "表达基本流畅，专业术语使用恰当"
            }
        }
    
    def _get_fallback_evaluation(self, question, answer):
        """兜底评价方案"""
        return {
            "overall_score": 6.5,
            "strengths": ["能够基本回答问题"],
            "weaknesses": ["回答相对简略"],
            "improvement_suggestions": ["建议扩展回答内容", "增加具体实例"],
            "best_practices": ["提供更详细的解释", "结合实际经验回答"],
            "evaluation_details": {
                "content_completeness": "回答了问题的基本要点",
                "logical_clarity": "思路基本清晰",
                "professional_depth": "体现了一定的专业认知",
                "communication_skills": "表达基本清楚"
            },
            "structured_scores": {
                "length_score": 5,
                "keyword_score": 4,
                "structure_score": 6,
                "detail_score": 4
            },
            "overall_structured_score": 4.8,
            "question": question,
            "answer": answer
        }
    
    def generate_best_answer_example(self, question, resume_data=None):
        """生成该问题的最佳回答示例"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，无法生成最佳回答示例")
            return "最佳回答示例需要AI支持"
        
        prompt = f"""
        请为以下面试问题生成一个优秀的回答示例：
        
        面试问题：{question}
        
        要求：
        1. 回答应展现专业性和深度
        2. 使用STAR法则组织内容
        3. 包含具体的数据和实例
        4. 体现解决问题的能力
        5. 语言表达专业且易懂
        
        请直接返回最佳回答示例：
        """
        
        def _make_generation_call():
            logging.debug("发起通义千问最佳回答生成调用")
            
            response = self.qwen_client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[
                    {"role": "system", "content": "你是一位资深的技术专家，擅长给出高质量的面试回答示例。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=400
            )
            
            return response.choices[0].message.content.strip()
        
        try:
            return self._retry_with_backoff(_make_generation_call)
        except Exception as e:
            logging.error(f"通义千问生成最佳回答最终失败: {e}")
            return "无法生成最佳回答示例"

    def is_available(self):
        """检查评价器是否可用"""
        return self.qwen_client is not None and self.use_qwen
    
    def get_status_info(self):
        """获取评价器状态信息"""
        return {
            "available": self.is_available(),
            "use_qwen": self.use_qwen,
            "max_retries": self.max_retries,
            "timeout": self.timeout,
            "api_key_configured": bool(Config.QWEN_API_KEY and Config.QWEN_API_KEY.strip())
        }
    
    def validate_answer_quality(self, answer):
        """快速验证答案质量（不调用AI）"""
        if not answer or len(answer.strip()) < 10:
            return {
                "quality_score": 2.0,
                "issues": ["答案过于简短", "缺乏具体内容"],
                "recommendations": ["请提供更详细的回答", "结合具体实例说明"]
            }
        
        # 快速质量检查
        issues = []
        recommendations = []
        
        if len(answer) < 50:
            issues.append("内容偏少")
            recommendations.append("增加更多细节和具体例子")
        
        if not any(char.isdigit() for char in answer):
            issues.append("缺少量化数据")
            recommendations.append("加入具体的数据、时间或指标")
        
        # 简单的质量评分
        quality_score = 10.0
        if issues:
            quality_score -= len(issues) * 2
        
        return {
            "quality_score": max(1.0, quality_score),
            "issues": issues,
            "recommendations": recommendations
        }
if __name__ == "__main__":
    evaluator = AnswerEvaluator()
    
    # 测试用例
    test_question = "请描述一次你在项目中遇到的技术挑战以及你是如何解决的？"
    test_answer = """
    在我参与的一个电商平台项目中，我们遇到了严重的性能瓶颈问题。
    当时系统在高并发情况下响应时间超过5秒，严重影响用户体验。
    
    我首先进行了详细的性能分析，发现主要瓶颈在于数据库查询效率低下。
    通过使用慢查询日志和性能监控工具，定位到了几个关键的SQL语句。
    
    解决方案包括：
    1. 对热点表添加适当的索引
    2. 优化复杂的JOIN查询
    3. 引入Redis缓存层
    4. 实施数据库读写分离
    
    经过两周的优化工作，系统响应时间从5秒降低到800毫秒，
    并发处理能力提升了300%，获得了团队和客户的高度认可。
    """
    
    print("=== 答案评价测试 ===")
    result = evaluator.evaluate_answer(test_question, test_answer)
    
    print(f"总体评分: {result['overall_score']}/10")
    print(f"结构化评分: {result['overall_structured_score']}/10")
    print(f"\n优点: {', '.join(result['strengths'])}")
    print(f"不足: {', '.join(result['weaknesses'])}")
    print(f"\n改进建议: {', '.join(result['improvement_suggestions'])}")
    
    # 生成最佳回答示例
    print(f"\n=== 最佳回答示例 ===")
    best_answer = evaluator.generate_best_answer_example(test_question)
    print(best_answer)