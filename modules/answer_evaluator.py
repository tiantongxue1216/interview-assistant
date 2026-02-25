import re
from config import Config
import logging
import httpx
import json
from typing import Dict, Any
import hashlib
from functools import lru_cache
import time
import asyncio
import aiohttp

class AnswerEvaluator:
    def __init__(self, max_retries: int = 2, timeout: int = 90):
        self.max_retries = max_retries
        self.timeout = timeout
        self.qwen_client = None
        self.use_qwen = bool(Config.QWEN_API_KEY)
        
        # 初始化缓存
        self._evaluation_cache = {}
        self._cache_max_size = 100
        self._cache_ttl = 3600  # 1小时缓存时间
        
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
                "timeout": max(self.timeout, 90),  # 提高到90秒超时
                "max_retries": 1,  # 减少重试避免累积延迟
                "http_client": httpx.Client(
                    timeout=max(self.timeout, 60),
                    # 禁用详细的HTTP调试日志
                    limits=httpx.Limits(max_keepalive_connections=5, max_connections=10)
                )
            }
            
            # 添加代理配置（如果需要）
            if Config.HTTP_PROXY or Config.HTTPS_PROXY:
                proxies = self._build_proxy_config()
                if proxies:
                    client_kwargs["http_client"].proxies = proxies
                    # 配置代理超时
                    client_kwargs["http_client"].timeout = httpx.Timeout(connect=30.0, read=90.0, write=90.0, pool=5.0)
            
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
        
    def _clean_expired_cache(self):
        """清理过期缓存"""
        current_time = time.time()
        expired_keys = [
            key for key, (_, timestamp) in self._evaluation_cache.items()
            if current_time - timestamp > self._cache_ttl
        ]
        for key in expired_keys:
            del self._evaluation_cache[key]
        
        # 如果缓存过大，删除最旧的条目
        if len(self._evaluation_cache) > self._cache_max_size:
            sorted_items = sorted(
                self._evaluation_cache.items(),
                key=lambda x: x[1][1]  # 按时间戳排序
            )
            keys_to_remove = [key for key, _ in sorted_items[:len(self._evaluation_cache) - self._cache_max_size]]
            for key in keys_to_remove:
                del self._evaluation_cache[key]
    
    def _get_cache_key(self, question: str, answer: str, resume_data: Dict = None) -> str:
        """生成缓存键"""
        content = f"{question}|{answer}"
        if resume_data:
            # 将简历数据转换为字符串用于哈希
            resume_str = json.dumps(resume_data, sort_keys=True, ensure_ascii=False)
            content += f"|{resume_str}"
        
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    def _handle_api_error(self, error_msg):
        """处理API错误并提供具体提示"""
        error_lower = error_msg.lower()
        
        # 分类错误类型并提供针对性建议
        error_categories = {
            "认证错误": ["401", "invalidapikey", "unauthorized", "认证失败"],
            "超时错误": ["timeout", "time out", "deadline exceeded", "request timed out"],
            "网络错误": ["connection", "network", "connect", "dns", "resolve"],
            "配额错误": ["quota", "limit", "exceeded", "rate limit", "429"],
            "服务器错误": ["500", "502", "503", "internal server", "service unavailable"]
        }
        
        for category, keywords in error_categories.items():
            if any(keyword in error_lower for keyword in keywords):
                self._log_specific_error(category, error_msg)
                return
        
        # 默认错误处理
        logging.warning(f"未知错误类型: {error_msg}")
    
    def _log_specific_error(self, category: str, error_msg: str):
        """记录特定类型的错误及建议"""
        suggestions = {
            "认证错误": "请检查.env文件中的QWEN_API_KEY配置是否正确",
            "超时错误": "网络较慢，建议稍后重试或检查网络连接",
            "网络错误": "网络连接不稳定，请检查网络设置或稍后重试",
            "配额错误": "API调用次数已达上限，请稍后再试",
            "服务器错误": "服务暂时不可用，请稍后重试"
        }
        
        suggestion = suggestions.get(category, "请稍后重试")
        logging.error(f"{category}: {error_msg}")
        logging.info(f"建议: {suggestion}")
    
    def _calculate_wait_time(self, attempt):
        """计算等待时间（指数退避）"""
        return min((3 ** attempt) + 2, 15)  # 最大等待15秒
    
    async def evaluate_answer_async(self, question, answer_content, resume_data=None):
        """
        异步版本的答案评价功能
        """
        try:
            # 清理过期缓存
            self._clean_expired_cache()
            
            # 检查缓存
            cache_key = self._get_cache_key(question, answer_content, resume_data)
            if cache_key in self._evaluation_cache:
                cached_result, timestamp = self._evaluation_cache[cache_key]
                if time.time() - timestamp <= self._cache_ttl:
                    logging.info("🎯 使用缓存的评价结果（异步）")
                    return cached_result.copy()
                else:
                    del self._evaluation_cache[cache_key]
            
            # 异步构建提示词
            prompt = self._build_evaluation_prompt(question, answer_content, resume_data)
            
            # 异步获取AI评价
            evaluation = await self._get_ai_evaluation_async(prompt)
            
            # 补充结构化评分
            structured_score = self._calculate_structured_score(question, answer_content)
            
            # 合并结果
            final_evaluation = {
                **evaluation,
                **structured_score,
                "question": question,
                "answer": answer_content,
                "cached": False,
                "evaluated_at": time.time(),
                "async_evaluated": True
            }
            
            # 存入缓存
            self._evaluation_cache[cache_key] = (final_evaluation.copy(), time.time())
            logging.info(f"💾 异步评价结果已缓存，当前缓存大小: {len(self._evaluation_cache)}")
            
            return final_evaluation
            
        except Exception as e:
            error_msg = str(e)
            logging.error("异步答案评价失败: %s", error_msg)
            return self._get_fallback_evaluation(question, answer_content)
    
    async def _get_ai_evaluation_async(self, prompt):
        """异步获取AI评价结果"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，使用基础评价方案（异步）")
            return self._get_basic_evaluation()
        
        start_time = time.time()
        
        try:
            logging.info("🚀 正在异步调用通义千问大模型进行智能评价...")
            logging.info(f"   提示词长度: {len(prompt)} 字符")
            
            # 配置日志级别（仅首次）
            if not hasattr(self, '_logging_configured'):
                import logging as openai_logging
                openai_logging.getLogger("openai").setLevel(openai_logging.WARNING)
                openai_logging.getLogger("httpx").setLevel(openai_logging.WARNING)
                openai_logging.getLogger("httpcore").setLevel(openai_logging.WARNING)
                self._logging_configured = True
            
            # 异步API调用
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.qwen_client.chat.completions.create(
                    model="qwen3.5-plus",
                    messages=[
                        {"role": "system", "content": "你是一位专业的技术面试官AI助手，你的任务是对面试回答进行评价并严格按照JSON格式返回结构化结果。你只返回有效的JSON，不包含任何解释性文字。"},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    max_tokens=800
                )
            )
            
            result = response.choices[0].message.content.strip()
            
            # 记录成功信息
            elapsed_time = time.time() - start_time
            logging.info(f"✅ 通义千问大模型异步调用成功，耗时: {elapsed_time:.2f}秒")
            logging.info(f"   响应长度: {len(result)} 字符")
            logging.info(f"API调用耗时: {elapsed_time:.2f}秒")
            
            # 解析JSON结果
            parsed_result = self._parse_json_response(result)
            return parsed_result
            
        except Exception as e:
            logging.error(f"异步AI评价调用失败: {e}")
            return self._get_basic_evaluation()
        try:
            # 构建评价提示词
            prompt = self._build_evaluation_prompt(question, answer_content, resume_data)
            
            # 异步获取AI评价
            evaluation = await self._get_ai_evaluation_async(prompt)
            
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
            error_msg = str(e)
            logging.error("异步答案评价失败: %s", error_msg)
            return self._get_fallback_evaluation(question, answer_content)
    
    def evaluate_answer(self, question, answer_content, resume_data=None):
        """
        对用户答案进行综合评价 - 带缓存优化
        返回详细的评价结果和改进建议
        """
        try:
            logging.info("=" * 60)
            logging.info("📝 开始答案评价流程")
            logging.info(f"问题: {question}")
            logging.info(f"答案长度: {len(answer_content)} 字符")
            if resume_data:
                logging.info(f"简历数据: 包含 {len(resume_data.get('work_experience', []))} 段工作经历")
            
            # 清理过期缓存
            self._clean_expired_cache()
            
            # 检查缓存
            cache_key = self._get_cache_key(question, answer_content, resume_data)
            if cache_key in self._evaluation_cache:
                cached_result, timestamp = self._evaluation_cache[cache_key]
                if time.time() - timestamp <= self._cache_ttl:
                    logging.info("🎯 使用缓存的评价结果")
                    logging.info("=" * 60)
                    return cached_result.copy()  # 返回副本避免修改缓存
                else:
                    # 删除过期缓存
                    del self._evaluation_cache[cache_key]
                    logging.info("🗑️ 清理过期缓存")
            
            # 构建评价提示词
            logging.info("🔨 正在构建评价提示词...")
            prompt = self._build_evaluation_prompt(question, answer_content, resume_data)
            logging.info(f"   提示词构建完成，长度: {len(prompt)} 字符")
            
            # 获取AI评价
            logging.info("🤖 正在获取AI评价...")
            evaluation = self._get_ai_evaluation(prompt)
            logging.info("   AI评价获取完成")
            
            # 补充结构化评分
            logging.info("📊 正在计算结构化评分...")
            structured_score = self._calculate_structured_score(question, answer_content)
            logging.info(f"   结构化评分完成: {structured_score.get('overall_structured_score', 'N/A')}/10")
            
            # 合并结果
            final_evaluation = {
                **evaluation,
                **structured_score,
                "question": question,
                "answer": answer_content,
                "cached": False,
                "evaluated_at": time.time()
            }
            
            # 存入缓存
            self._evaluation_cache[cache_key] = (final_evaluation.copy(), time.time())
            logging.info(f"💾 评价结果已缓存，当前缓存大小: {len(self._evaluation_cache)}")
            
            # 打印评价摘要
            logging.info("📋 评价结果摘要:")
            logging.info(f"   总体评分: {final_evaluation.get('overall_score', 'N/A')}/10")
            logging.info(f"   优点数量: {len(final_evaluation.get('strengths', []))}")
            logging.info(f"   不足数量: {len(final_evaluation.get('weaknesses', []))}")
            logging.info(f"   改进建议数量: {len(final_evaluation.get('improvement_suggestions', []))}")
            logging.info("=" * 60)
            
            return final_evaluation
            
        except Exception as e:
            # 安全日志记录：避免格式化错误
            error_msg = str(e)
            # 使用%格式化而不是f-string来避免嵌套格式化问题
            logging.error("答案评价失败: %s", error_msg)
            return self._get_fallback_evaluation(question, answer_content)
    
    def _build_evaluation_prompt(self, question, answer, resume_data=None):
        """构建AI评价提示词 - 优化版本"""
        resume_context = ""
        if resume_data:
            # 安全处理工作经历 - 支持字符串和字典格式
            work_exp_list = resume_data.get('work_experience', [])
            if work_exp_list:
                processed_work_exp = []
                for item in work_exp_list:
                    if isinstance(item, str):
                        processed_work_exp.append(item)
                    elif isinstance(item, dict):
                        # 处理字典格式的工作经历
                        company = item.get('company', '')
                        position = item.get('position', '')
                        period = item.get('period', '')
                        exp_str = f"{company} {position} {period}".strip()
                        if exp_str:
                            processed_work_exp.append(exp_str)
                    else:
                        processed_work_exp.append(str(item))
                work_exp = "\n".join(processed_work_exp)
            else:
                work_exp = ""
            
            # 安全处理技能
            skills_list = resume_data.get('skills', [])
            if skills_list:
                # 确保都是字符串
                processed_skills = [str(skill) for skill in skills_list if skill]
                skills = ", ".join(processed_skills)
            else:
                skills = ""
                
            resume_context = f"""
            候选人背景信息：
            工作经历：{work_exp}
            技能栈：{skills}
            """
        
        # 优化的提示词模板
        prompt = f"""
你是一位经验丰富的技术面试官，请对以下面试问答进行专业、客观的评价。

评价标准：
1. 准确性（30%）：回答内容是否准确、符合技术原理
2. 完整性（25%）：是否覆盖了问题的核心要点
3. 深度（20%）：是否有深入的技术见解或实践经验
4. 表达清晰度（15%）：语言组织是否清晰易懂
5. 实用性（10%）：是否提供了有价值的实践建议

{resume_context}

面试问题：{question}
候选人回答：{answer}

请严格按照以下JSON格式返回评价结果，评分范围1-10分：
{{
    "overall_score": 7,
    "accuracy_score": 8,
    "completeness_score": 7,
    "depth_score": 6,
    "clarity_score": 8,
    "practicality_score": 7,
    "strengths": ["回答要点完整", "技术术语使用准确"],
    "weaknesses": ["可增加具体实例", "深度有待加强"],
    "improvement_suggestions": ["提供更多技术细节", "结合实际工作经验说明"],
    "best_practices": ["结构化回答要点", "使用STAR法则描述经验"]
}}

注意事项：
- 各项分数必须是1-10之间的整数
- strengths、weaknesses、improvement_suggestions、best_practices数组至少包含1个项目
- 直接返回JSON，不要包含任何解释性文字
- 保持评价客观公正，既要指出优点也要提出改进建议
        """
        
        return prompt.strip()
    
    def _format_json_with_llm(self, malformed_json):
        """使用大模型修复格式错误的JSON"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，无法使用大模型修复JSON")
            return None
        
        try:
            format_prompt = f"""
            请修复以下JSON格式错误，只返回修复后的有效JSON，不要添加任何解释说明：
            
            {malformed_json}
            
            要求：
            1. 修复语法错误（如缺少逗号、括号不匹配等）
            2. 保持原有数据结构和内容不变
            3. 只返回有效的JSON对象
            4. 不要使用代码块标记
            """
            
            response = self.qwen_client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[
                    {"role": "system", "content": "你是一个专业的JSON格式修复助手，擅长修复各种JSON语法错误。"},
                    {"role": "user", "content": format_prompt}
                ],
                temperature=0.1,  # 使用较低温度确保准确性
                max_tokens=1000
            )
            
            formatted_result = response.choices[0].message.content.strip()
            
            # 清理可能的代码块标记
            if formatted_result.startswith("```json"):
                formatted_result = formatted_result[7:].strip()
            if formatted_result.startswith("```"):
                formatted_result = formatted_result[3:].strip()
            if formatted_result.endswith("```"):
                formatted_result = formatted_result[:-3].strip()
            
            # 验证修复后的JSON是否有效
            json.loads(formatted_result)
            logging.info("大模型JSON格式化验证通过")
            
            return formatted_result
            
        except Exception as e:
            logging.error(f"大模型JSON格式化失败: {e}")
            return None
    
    async def _get_ai_evaluation_async(self, prompt):
        """异步获取AI评价结果"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，使用基础评价方案")
            return self._get_basic_evaluation()
        
        import asyncio
        import time
        start_time = time.time()
        
        async def _make_async_api_call():
            logging.info("发起异步通义千问API调用")
            
            # 禁用详细的HTTP调试日志
            import logging as openai_logging
            openai_logging.getLogger("openai").setLevel(openai_logging.WARNING)
            openai_logging.getLogger("httpx").setLevel(openai_logging.WARNING)
            openai_logging.getLogger("httpcore").setLevel(openai_logging.WARNING)
            
            # 使用asyncio.to_thread来运行同步的API调用
            response = await asyncio.to_thread(
                self.qwen_client.chat.completions.create,
                model="qwen3.5-plus",
                messages=[
                    {"role": "system", "content": "你是一位专业的技术面试官AI助手，你的任务是对面试回答进行评价并严格按照JSON格式返回结构化结果。你只返回有效的JSON，不包含任何解释性文字。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=800
            )
            
            result = response.choices[0].message.content.strip()
            return await self._process_ai_response(result, start_time)
        
        try:
            return await self._retry_with_backoff_async(_make_async_api_call)
        except Exception as e:
            logging.error(f"异步通义千问评价最终失败，将使用备选方案: {e}")
            return self._get_basic_evaluation()
    
    async def _retry_with_backoff_async(self, func, *args, **kwargs):
        """异步重试机制"""
        for attempt in range(self.max_retries):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                error_msg = str(e)
                logging.warning(f"第{attempt + 1}次异步尝试失败: {error_msg}")
                
                self._handle_api_error(error_msg)
                
                if attempt < self.max_retries - 1:
                    wait_time = self._calculate_wait_time(attempt)
                    logging.info(f"等待{wait_time}秒后进行第{attempt + 2}次重试...")
                    await asyncio.sleep(wait_time)
                else:
                    logging.error(f"所有异步重试都失败: {error_msg}")
                    raise
    
    async def _process_ai_response(self, result, start_time):
        """异步处理AI响应"""
        # 增强的JSON解析和清理
        try:
            # 多重清理策略
            clean_result = result.strip()
            
            # 移除各种代码块标记
            if clean_result.startswith("```json"):
                clean_result = clean_result[7:].strip()
            if clean_result.startswith("```"):
                clean_result = clean_result[3:].strip()
            if clean_result.endswith("```"):
                clean_result = clean_result[:-3].strip()
            
            # 处理可能的前缀说明文字
            lines = clean_result.split('\n')
            json_lines = []
            in_json = False
            brace_count = 0
            
            for line in lines:
                stripped_line = line.strip()
                if not in_json and (stripped_line.startswith('{') or stripped_line.startswith('[')):
                    in_json = True
                    json_lines.append(line)
                    brace_count += stripped_line.count('{') + stripped_line.count('[')
                    brace_count -= stripped_line.count('}') + stripped_line.count(']')
                elif in_json:
                    json_lines.append(line)
                    brace_count += line.count('{') + line.count('[')
                    brace_count -= line.count('}') + line.count(']')
                    if brace_count == 0 and (stripped_line.endswith('}') or stripped_line.endswith(']')):
                        break
            
            if json_lines:
                clean_result = '\n'.join(json_lines)
            
            # 直接使用大模型进行JSON格式化
            formatted_json = await asyncio.to_thread(self._format_json_with_llm, clean_result)
            if formatted_json:
                parsed_result = json.loads(formatted_json)
                logging.info("大模型JSON格式化成功")
            else:
                raise ValueError("大模型JSON格式化失败")
            
            logging.info("增强JSON解析成功")
            
            # 记录API调用耗时
            elapsed_time = time.time() - start_time
            logging.info(f"API调用耗时: {elapsed_time:.2f}秒")
            
            return parsed_result
        except json.JSONDecodeError as e:
            logging.error(f"JSON解析失败: {e}")
            logging.error(f"AI返回内容: {result[:200] if 'result' in locals() else '无法获取内容'}...")
            raise ValueError("AI未返回有效的JSON格式")
    
    def _get_ai_evaluation(self, prompt):
        """获取AI评价结果 - 增强版"""
        if not self.qwen_client:
            logging.warning("无通义千问客户端，使用基础评价方案")
            return self._get_basic_evaluation()
        
        # 添加超时监控
        import time
        start_time = time.time()
        
        def _make_api_call():
            logging.info("🚀 正在调用通义千问大模型进行智能评价...")
            logging.info(f"   使用模型: qwen3.5-plus")
            logging.info(f"   提示词长度: {len(prompt)} 字符")
            logging.info(f"   温度参数: 0.3")
            logging.info(f"   最大token: 800")
            
            # 禁用openai库的详细调试日志（仅在首次调用时设置）
            if not hasattr(self, '_logging_configured'):
                import logging as openai_logging
                openai_logging.getLogger("openai").setLevel(openai_logging.WARNING)
                openai_logging.getLogger("httpx").setLevel(openai_logging.WARNING)
                openai_logging.getLogger("httpcore").setLevel(openai_logging.WARNING)
                self._logging_configured = True
            
            response = self.qwen_client.chat.completions.create(
                model="qwen3.5-plus",
                messages=[
                    {"role": "system", "content": "你是一位专业的技术面试官AI助手，你的任务是对面试回答进行评价并严格按照JSON格式返回结构化结果。你只返回有效的JSON，不包含任何解释性文字。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=800  # 增加token限制以获得更多详细评价
            )
            
            result = response.choices[0].message.content.strip()
            
            # 记录大模型调用成功
            elapsed_time = time.time() - start_time
            logging.info(f"✅ 通义千问大模型调用成功，耗时: {elapsed_time:.2f}秒")
            logging.info(f"   响应长度: {len(result)} 字符")
            logging.info(f"   响应预览: {result[:100]}..." if len(result) > 100 else f"   完整响应: {result}")
            
            # 增强的JSON解析和清理
            try:
                # 多重清理策略
                clean_result = result.strip()
                
                # 移除各种代码块标记
                if clean_result.startswith("```json"):
                    clean_result = clean_result[7:].strip()
                if clean_result.startswith("```"):
                    clean_result = clean_result[3:].strip()
                if clean_result.endswith("```"):
                    clean_result = clean_result[:-3].strip()
                
                # 处理可能的前缀说明文字
                lines = clean_result.split('\n')
                json_lines = []
                in_json = False
                brace_count = 0
                
                for line in lines:
                    stripped_line = line.strip()
                    if not in_json and (stripped_line.startswith('{') or stripped_line.startswith('[')):
                        in_json = True
                        json_lines.append(line)
                        # 计算初始括号数
                        brace_count += stripped_line.count('{') + stripped_line.count('[')
                        brace_count -= stripped_line.count('}') + stripped_line.count(']')
                    elif in_json:
                        json_lines.append(line)
                        # 更新括号计数
                        brace_count += line.count('{') + line.count('[')
                        brace_count -= line.count('}') + line.count(']')
                        # 如果括号平衡且遇到结尾符号，则结束
                        if brace_count == 0 and (stripped_line.endswith('}') or stripped_line.endswith(']')):
                            break
                
                if json_lines:
                    clean_result = '\n'.join(json_lines)
                
                # 直接使用大模型进行JSON格式化
                formatted_json = self._format_json_with_llm(clean_result)
                if formatted_json:
                    parsed_result = json.loads(formatted_json)
                    logging.info("大模型JSON格式化成功")
                else:
                    raise ValueError("大模型JSON格式化失败")
                
                logging.info("增强JSON解析成功")
                
                # 记录API调用耗时
                elapsed_time = time.time() - start_time
                logging.info(f"API调用耗时: {elapsed_time:.2f}秒")
                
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
        """计算结构化评分（优化版）"""
        # 使用简单缓存避免重复计算相同内容
        cache_key = f"{hash(question)}_{hash(answer)}"
        
        scores = {
            "length_score": self._calculate_length_score(answer),
            "keyword_score": self._calculate_keyword_score(question, answer),
            "structure_score": self._calculate_structure_score(answer),
            "detail_score": self._calculate_detail_score(answer)
        }
        
        # 综合评分 - 调整权重分配
        weighted_sum = (
            scores["length_score"] * 0.25 +      # 长度权重25%
            scores["keyword_score"] * 0.25 +     # 关键词权重25%
            scores["structure_score"] * 0.30 +   # 结构权重30%
            scores["detail_score"] * 0.20        # 细节权重20%
        )
        
        return {
            "structured_scores": scores,
            "overall_structured_score": round(weighted_sum, 1)
        }
    
    def _calculate_length_score(self, answer):
        """计算长度评分 - 优化版"""
        word_count = len(answer.strip())
        # 更合理的长度评分标准
        if word_count >= 300:
            return 10
        elif word_count >= 200:
            return 9
        elif word_count >= 150:
            return 8
        elif word_count >= 100:
            return 7
        elif word_count >= 50:
            return 6
        elif word_count >= 30:
            return 5
        elif word_count >= 20:
            return 4
        else:
            return 3
    
    def _calculate_keyword_score(self, question, answer):
        """计算关键词匹配评分 - 扩展版"""
        # 更全面的技术关键词库
        tech_keywords = [
            'python', 'java', 'javascript', 'go', 'rust', 'c++', 'c#',
            'database', 'mysql', 'postgresql', 'mongodb', 'redis',
            'system', 'architecture', 'design', 'pattern',
            'algorithm', 'data structure', 'complexity',
            'performance', 'optimization', 'scaling', 'efficiency',
            'team', 'collaboration', 'leadership', 'management',
            'project', 'agile', 'scrum', 'waterfall',
            'challenge', 'problem', 'solution', 'debug',
            'api', 'rest', 'graphql', 'microservice',
            'cloud', 'aws', 'azure', 'docker', 'kubernetes'
        ]
        
        answer_lower = answer.lower()
        matched_keywords = [kw for kw in tech_keywords if kw in answer_lower]
        
        # 调整评分逻辑，避免过低分数
        keyword_ratio = len(matched_keywords) / max(len(tech_keywords) * 0.3, 1)  # 降低基准要求
        score = min(keyword_ratio * 10, 10)  # 封顶10分
        return round(score, 1)
    
    def _calculate_structure_score(self, answer):
        """计算结构评分 - 增强版"""
        # 扩展结构标志词库
        structure_indicators = [
            '首先', '其次', '最后', '第一', '第二', '第三',
            '另外', '同时', '此外', '而且', '然而', '但是',
            '因为', '所以', '因此', '由于', '通过', '采用',
            '具体来说', '总的来说', '总而言之', '综上所述',
            '在...方面', '对于...而言', '基于...', '考虑到...'
        ]
        
        # 检查段落结构
        paragraphs = [p.strip() for p in answer.split('\n') if p.strip()]
        paragraph_bonus = min(len(paragraphs) * 0.5, 3)  # 段落加分，最多3分
        
        answer_lower = answer.lower()
        structure_count = sum(1 for indicator in structure_indicators if indicator in answer_lower)
        structure_ratio = min(structure_count / 8, 1)  # 调整基准，最多8个指标
        base_score = structure_ratio * 7  # 基础分7分封顶
        
        return round(min(base_score + paragraph_bonus, 10), 1)
    
    def _calculate_detail_score(self, answer):
        """计算细节评分 - 丰富版"""
        # 扩展细节检查模式
        detail_patterns = [
            r'\d+[年月天]',      # 时间表达
            r'\d+%',            # 百分比
            r'\d+(?:倍|个|次|人)',  # 数量词
            r'[A-Z]{2,}',       # 技术术语缩写
            r'例如|比如|比如说',    # 举例词汇
            r'具体来说|实际上|事实上|确切地说',  # 具体化词汇
            r'通过...实现|采用...方式|利用...技术',  # 方法描述
            r'提升了|降低了|增加了|减少了',      # 结果描述
            r'\d+\.\d+[万千万亿]?',  # 数值表达
            r'版本|v\d+\.\d+',    # 版本号
            r'团队规模|人员配置|项目周期'        # 项目细节
        ]
        
        detail_matches = sum(1 for pattern in detail_patterns if re.search(pattern, answer))
        # 调整评分标准，更容易获得高分
        detail_ratio = min(detail_matches / max(len(detail_patterns) * 0.5, 1), 1)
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